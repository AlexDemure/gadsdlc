#!/usr/bin/env bash
set -euo pipefail
umask 077
cd "$(dirname "$(realpath "$0")")/../.."
[[ ! -e .site/existing && ! -e .site/env && "$PWD" != /srv/workspace ]] || exit 1
mkdir -p .site
exec 9>.site/installation.lock
flock -n 9 || { echo "Установка уже выполняется" >&2; exit 1; }
project=${COMPOSE_PROJECT_NAME:-gadsdlc}
owners=$(docker ps -a --filter "label=com.docker.compose.project=$project" --format '{{.Label "com.docker.compose.project.working_dir"}}')
while read -r owner; do
  [[ -z $owner || $owner == "$PWD" ]] ||
    { echo "Проект $project уже принадлежит каталогу $owner" >&2; exit 1; }
done <<<"$owners"
./installation/local/snapshot.sh restore
if [[ ! -e .site/local.env ]];then
  [[ ! -e .volumes ]] || exit 1
  {
    echo AUTHENTIK_POSTGRES_USER=authentik
    echo AUTHENTIK_POSTGRES_DB=authentik
    echo AUTHENTIK_URL=http://authentik.gad.localhost:59000
    echo GITLAB_DOMAIN=gitlab.gad.localhost
    echo GITLAB_URL=http://gitlab.gad.localhost:59080
    echo GITLAB_OMNIAUTH_CLIENT_ID=gitlab
    echo TEAM_CODER_PORT=59081
    echo TEAM_RELAY_PORT=59082
    echo CODER_ACCESS_URL=http://coder.gad.localhost:59081
    for k in AUTHENTIK_POSTGRES_PASSWORD AUTHENTIK_SECRET_KEY AUTHENTIK_BOOTSTRAP_PASSWORD AUTHENTIK_BOOTSTRAP_TOKEN GITLAB_ROOT_PASSWORD GITLAB_OMNIAUTH_CLIENT_SECRET CODER_DB_PASSWORD;do
      printf '%s=%s\n' "$k" "$(openssl rand -hex 32)"
    done
  } >.site/local.env
fi
if ! grep -q "^KANEO_URL=" .site/local.env;then
  {
    echo KANEO_URL=http://kaneo.gad.localhost:59085
    echo KANEO_API_URL=http://kaneo.gad.localhost:59085
    echo SEAFILE_DOMAIN=seafile.gad.localhost:59084
    echo SEAFILE_URL=http://seafile.gad.localhost:59084
    echo SEAFILE_ADMIN_EMAIL=admin@example.invalid
    echo WIKI_ADMIN_EMAIL=admin@example.invalid
    echo KANEO_POSTGRES_DB=kaneo
    echo KANEO_POSTGRES_USER=kaneo
    echo KANEO_OIDC_CLIENT_ID=kaneo
    echo SEAFILE_OIDC_CLIENT_ID=seafile
    for k in KANEO_AUTH_SECRET KANEO_POSTGRES_PASSWORD KANEO_OIDC_CLIENT_SECRET SEAFILE_OIDC_CLIENT_SECRET SEAFILE_ADMIN_PASSWORD SEAFILE_MYSQL_ROOT_PASSWORD WIKI_ADMIN_PASSWORD WIKI_DB_PASSWORD CODER_OIDC_SECRET;do
      printf "%s=%s\n" "$k" "$(openssl rand -hex 32)"
    done
  } >>.site/local.env
fi
if ! grep -q "^WIKI_OIDC_SECRET=" .site/local.env;then printf "WIKI_OIDC_SECRET=%s\n" "$(openssl rand -hex 32)" >>.site/local.env;fi
if ! grep -q "^HAPPIER_OIDC_SECRET=" .site/local.env;then printf "HAPPIER_OIDC_SECRET=%s\n" "$(openssl rand -hex 32)" >>.site/local.env;fi
if ! grep -q "^MCPHUB_URL=" .site/local.env;then
  echo MCPHUB_URL=http://hub.gad.localhost:59086 >>.site/local.env
  for k in MCPHUB_ADMIN_PASSWORD MCPHUB_JWT_SECRET MCPHUB_CREDENTIAL_ENCRYPTION_KEY; do printf "%s=%s\n" "$k" "$(openssl rand -hex 32)" >>.site/local.env;done
fi
mkdir -p .site/mcphub
touch .site/proxy.env
if [[ ! -s .site/apprise.htpasswd ]];then
  openssl rand -hex 32 >.site/apprise.password
  printf "local:%s\n" "$(openssl passwd -apr1 -stdin <.site/apprise.password)" >.site/apprise.htpasswd
fi
shopt -s globstar
export HAPPIER_USERS
source installation/factories.sh
HAPPIER_USERS=$(jq -cs --slurpfile people configuration/users.json 'add|unique|map(select(. as $id |any($people[0][];.active and .login==$id)))|select(length>0)' .site/modes/*/configuration/access.json)
./installation/local/tools.sh
./services/ai/cliproxyapi/models.sh
./webserver/render.sh
./services/communication/apprise/scripts/delivery.sh
./services/identity/vpn/install.sh prepare
export GAD_GATEWAY_VERSION
GAD_GATEWAY_VERSION=$(cat installation/local/override.yaml .site/routes/corporate | sha256sum | cut -d" " -f1)
compose=(docker compose --env-file .site/local.env -f docker-compose.yaml)
"${compose[@]}" up -d gateway authentik-server authentik-worker gitlab
./services/identity/vpn/install.sh start
"${compose[@]}" up -d wiki
./integrations/documentation/local.sh
./webserver/render.sh
./services/identity/authentik/scripts/local.sh
"${compose[@]}" up -d kaneo-api
./services/development/kaneo/install.sh
./services/development/gitlab/scripts/local.sh
./services/development/gitlab/scripts/source-install.sh --local http://127.0.0.1:59080
./services/workspace/coder/scripts/profiles.sh
"${compose[@]}" up -d --wait database
"${compose[@]}" create --no-recreate coder
./services/workspace/coder/scripts/local.sh
"${compose[@]}" up -d
./services/administration/termix/setup.sh
./services/storage/seafile/scripts/local.sh
echo 'GAD SDLC → http://localhost:59089'
if [[ -t 1 ]]; then
  printf '\n%s\n%s\n\n' 'GitLab  http://gitlab.gad.localhost:59080/users/sign_in → authentik' 'Coder   http://coder.gad.localhost:59081/ → OpenID Connect'
  printf '%-12s %s\n' 'LOGIN' 'PASSWORD'
  while IFS= read -r login; do
    file=".site/passwords/$login"
    if [[ -f $file && ! -L $file ]]; then
      printf '%-12s %s\n' "$login" "$(<"$file")"
    fi
  done < <(jq -r '.[] | select(.active and .email == (.login + "@example.invalid")) | .login | select(IN("manager","developer","tester","designer"))' configuration/users.json)
else
  echo 'Local credentials → .site/passwords/<login>'
fi
