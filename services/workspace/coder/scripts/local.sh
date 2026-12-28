#!/usr/bin/env bash
set -euo pipefail
umask 077
trap 'echo "Coder error at $LINENO" >&2' ERR
cd "$(dirname "$(realpath "$0")")/../../../.."
source .site/local.env
users_file=configuration/users.json
if [[ ! -s .site/coder-init ]];then openssl rand -hex 24 >.site/coder-init;fi
image=$(docker inspect ${COMPOSE_PROJECT_NAME:-gadsdlc}-coder-1 --format '{{.Config.Image}}')
init=$(docker run --rm -d --network container:${COMPOSE_PROJECT_NAME:-gadsdlc}-database-1 \
  -e CODER_PROVISIONER_DAEMONS=0 \
  -e CODER_OIDC_CLIENT_ID=coder -e CODER_OIDC_CLIENT_SECRET="$CODER_OIDC_SECRET" \
  -e CODER_OIDC_ISSUER_URL="$AUTHENTIK_URL/application/o/coder/" -e CODER_OIDC_ALLOW_SIGNUPS=false \
  -e CODER_ACCESS_URL=http://127.0.0.1:7081 -e CODER_HTTP_ADDRESS=127.0.0.1:7081 -e CODER_TELEMETRY_ENABLE=false \
  -e CODER_PG_CONNECTION_URL="postgresql://coder:$CODER_DB_PASSWORD@127.0.0.1:5432/coder?sslmode=disable" "$image")
trap 'docker stop "$init" >/dev/null' EXIT
base=http://127.0.0.1:7081/api/v2
for i in {1..90};do
  docker inspect "$init" >/dev/null
  code=$(docker exec "$init" curl --max-time 5 -s -o /dev/null -w '%{http_code}' "$base/users/first" || true)
  if [[ $code == 200 || $code == 404 ]];then break;fi
  sleep 2
done
if [[ $code == 404 ]];then
  jq -nc --rawfile p .site/coder-init '{email:"bootstrap@example.invalid",username:"workspace-bootstrap",password:($p|rtrimstr("\n")),trial:false}' |
    docker exec -i "$init" curl -fsS -H 'Content-Type: application/json' -d @- "$base/users/first" >/dev/null
fi
session=$(jq -nc --rawfile p .site/coder-init '{email:"bootstrap@example.invalid",password:($p|rtrimstr("\n"))}' |
  docker exec -i "$init" curl -fsS -H 'Content-Type: application/json' -d @- "$base/users/login" |jq -er .session_token)
coder_api(){
  local path=$1
  shift
  docker exec -i "$init" curl -fsS -H "Coder-Session-Token: $session" -H 'Content-Type: application/json' "$base/$path" "$@"
}
org=$(coder_api organizations|jq -er '.[]|select(.is_default)|.id')
accounts=$(coder_api 'users?limit=100')
while read -r user;do
  login=$(jq -r .login <<<"$user")
  id=$(jq -r --arg u "$login" '.users[]|select(.username==$u)|.id' <<<"$accounts")
  if [[ $(jq -r .active <<<"$user") != true ]];then
    if [[ -n $id ]];then coder_api "users/$id/status/suspend" -X PUT </dev/null >/dev/null;fi
    continue
  fi
  if [[ -z $id ]];then
    jq -c --arg org "$org" '{username:.login,email,name,login_type:"oidc",organization_ids:[$org]}' <<<"$user" |
      coder_api users -d @- >/dev/null
  else
    jq -e --arg u "$login" --arg mail "$(jq -r .email <<<"$user")" 'any(.users[];.username==$u and .email==$mail and .login_type=="oidc" and .status!="suspended")' <<<"$accounts" >/dev/null
  fi
done < <(jq -c ".[]" "$users_file")
source services/workspace/coder/scripts/environments.sh
coder_api users/logout -X POST >/dev/null
