#!/usr/bin/env bash
# Sourced by local.sh while the bootstrap session is active.
project=${COMPOSE_PROJECT_NAME:-gadsdlc}
server=$project-coder-1
root=services/workspace/coder
state=.site/agents
mkdir -p "$state"
docker compose --env-file .site/local.env -f docker-compose.yaml up -d coder
for i in {1..90};do
  if docker exec "$server" curl -fsS http://127.0.0.1:7080/healthz >/dev/null 2>&1;then break;fi
  sleep 2
done
cli(){ docker exec -e CODER_SESSION_TOKEN="$session" -e CODER_URL=http://127.0.0.1:7080 "$server" coder "$@"; }
digest=c7886eb5d29ac5206f529d42a8127699775d4751bee5bcd0c2bc0ce053583958
if ! echo "$digest  .site/provider.zip" |sha256sum --status -c 2>/dev/null;then
  curl -fsSL --retry 3 https://github.com/coder/terraform-provider-coder/releases/download/v2.20.0/terraform-provider-coder_2.20.0_linux_amd64.zip -o .site/provider.zip
  echo "$digest  .site/provider.zip" |sha256sum --status -c
fi
docker exec -i "$server" sh -ec '
  d=$HOME/.terraform.d/plugins/registry.terraform.io/coder/coder/2.20.0/linux_amd64
  mkdir -p "$d" /tmp/gad
  cat >/tmp/provider.zip
  unzip -o /tmp/provider.zip -d "$d" >/dev/null
' <.site/provider.zip
template=$root/configuration/template.json
revision=$(sha256sum "$template"|cut -d' ' -f1)
if [[ ! -s $state/version || $(<"$state/version") != "$revision" ]] || ! coder_api templates </dev/null |jq -e 'any(.[];.name=="workspace")' >/dev/null;then
  docker exec -i "$server" sh -c 'cat >/tmp/gad/main.tf.json' <"$template"
  cli templates push workspace -d /tmp/gad -y
  printf '%s\n' "$revision" >"$state/version"
fi
build=$(sha256sum "$root/Dockerfile" |cut -d" " -f1)
if [[ $(docker image inspect "$project-agent" -f '{{index .Config.Labels "gad.build"}}' 2>/dev/null || true) != "$build" ]];then
  docker build -q --label "gad.build=$build" -t "$project-agent" "$root"
fi
accounts=$(coder_api "users?limit=500" </dev/null)
inventory=$(coder_api 'workspaces?limit=500' </dev/null)
declare -A enabled=() checked=()
for profile in .site/profiles/*/*; do
  [[ -f $profile/AGENTS.md ]] || continue
  login=$(basename "$(dirname "$profile")")
  mode=$(basename "$profile")
  name=$project-agent-$login-$mode
  enabled[$name]=1
  if [[ ! -v checked[$login] ]];then
    account=$(jq -ce --arg login "$login" '.users[]|select(.username==$login and .login_type=="oidc" and .status!="suspended")' <<<"$accounts")
    if [[ $(jq -r .status <<<"$account") == dormant ]];then
      coder_api "users/$(jq -er .id <<<"$account")/status/activate" -X PUT </dev/null >/dev/null
    fi
    checked[$login]=1
  fi
  if ! jq -e --arg u "$login" --arg m "$mode" 'any(.workspaces[]?;.owner_name==$u and .name==$m)' <<<"$inventory" >/dev/null;then
    cli create "$login/$mode" --template workspace -y --no-wait
  fi
  for i in {1..60};do
    ws=$(coder_api "users/$login/workspace/$mode" </dev/null)
    jq -e '.template_name=="workspace"' <<<"$ws" >/dev/null
    status=$(jq -r .latest_build.status <<<"$ws")
    case $status in
      running) break ;;
      stopped) cli start "$login/$mode" -y --no-wait ;;
      failed|canceled) echo "Coder build failed for $login/$mode" >&2;exit 1 ;;
    esac
    sleep 2
  done
  [[ $status == running ]]
  id=$(jq -er .latest_build.id <<<"$ws")
  file=$state/$login-$mode
  mkdir -p "$file"
  coder_api "workspacebuilds/$id/state" </dev/null |jq -er '.resources[]|select(.type=="coder_agent")|.instances[0].attributes.token|select(length>0)' >"$file/token"
  args=(--mount "type=bind,src=$PWD/.site/checkout,dst=/workspace/gitlab,readonly")
  if jq -e .knowledge "$profile/profile.json" >/dev/null;then
    team=$PWD/.site/knowledge/$mode
    mkdir -p "$team"
    if [[ $(stat -c %u "$team") != 1000 ]];then
      docker run --rm --network none --user 0:0 --entrypoint chown -v "$team:/knowledge" "$project-agent" 1000:1000 /knowledge
    fi
    args+=(--mount "type=bind,src=$team,dst=/workspace/team/knowledge")
  fi
  if jq -e --arg login "$login" ".enabled and (.users | index(\$login)!=null)" configuration/corporate.json >/dev/null;then
    args+=(-v "$PWD/.site/vpn/$login/vpn.curl:/home/node/.config/workspace/vpn.curl:ro")
  fi
  args+=(-e OPENCODE_CONFIG=/home/node/.agents/opencode.json)
  if [[ -s $profile/codex.toml ]];then
    args+=(-v "$PWD/$profile/codex.toml:/home/node/.codex/config.toml:ro")
  fi
  if jq -e '.models |length>0' configuration/models.json >/dev/null;then
    printf 'WORKSPACE_MODEL_KEY=%s\n' "$(<.site/model.password)" >"$file/provider.env"
    args+=(--env-file "$file/provider.env" -v "$PWD/.site/model.password:/run/secrets/model:ro")
  fi
  if [[ -s $profile/delivery/openapi.yaml ]]; then
    route=$(jq -er .route "$profile/notifications.json")
    args+=(--network "${project}-notify_delivery" -v "$PWD/.site/notify/mcp/node_modules:/home/node/.agents/delivery/node_modules:ro" -v "$PWD/.site/notify/agents/$route.netrc:/run/secrets/notify.netrc:ro")
  fi
  stamp=$( { echo "$id";sha256sum "$root/scripts/environments.sh" .site/model.password;printf "%s\n" "${args[@]}";docker image inspect "$project-agent" -f '{{.Id}}';find "$profile" -type f -print0 |sort -z|xargs -0 sha256sum; } |sha256sum|cut -d' ' -f1)
  if docker inspect "$name" >/dev/null 2>&1;then
    [[ $(docker inspect "$name" -f '{{index .Config.Labels "gad.project"}}') == "$project" ]]
    if [[ $(docker inspect "$name" -f '{{index .Config.Labels "gad.revision"}}') == "$stamp" ]];then
      docker start "$name" >/dev/null
      continue
    fi
    docker stop "$name" >/dev/null
    docker rm "$name" >/dev/null
  fi
  docker run -d --name "$name" --label "gad.project=$project" --label "gad.revision=$stamp" \
    --network "${project}_entry" --cap-drop ALL --security-opt no-new-privileges \
    --tmpfs /tmp:size=1g,mode=1777,nosuid,nodev --init \
    -e CODER_AGENT_URL=http://gateway:59081 -e CODER_AGENT_TOKEN_FILE=/run/secrets/coder \
    -v "$name-home:/home/node" -v "$name-work:/workspace" \
    -v "$PWD/$file/token:/run/secrets/coder:ro" -v "$PWD/$profile:/home/node/.agents:ro" \
    -v "$PWD/$profile/instructions.md:/workspace/AGENTS.md:ro" \
    "${args[@]}" "$project-agent" >/dev/null
  if jq -e .worktrees "$profile/profile.json" >/dev/null;then
    docker exec -u node "$name" sh -ec 'git config --global --get-all include.path 2>/dev/null | grep -Fxq /workspace/gitlab/.gitconfig || git config --global --add include.path /workspace/gitlab/.gitconfig'
  fi
  docker exec -u node "$name" mkdir -p /workspace/personal/knowledge /workspace/personal/files /workspace/personal/documents
done
while read -r name;do
  if [[ -n $name && ! -v enabled[$name] ]];then docker stop "$name" >/dev/null;fi
done < <(docker ps --filter "label=gad.project=$project" --format '{{.Names}}')

# A running container can still receive HTTP 401 from Coder.
for profile in .site/profiles/*/*;do
  [[ -f $profile/AGENTS.md ]] || continue
  login=$(basename "$(dirname "$profile")")
  mode=$(basename "$profile")
  for attempt in {1..45};do
    if coder_api "users/$login/workspace/$mode" </dev/null |
      jq -e 'any(.latest_build.resources[]?.agents[]?; .status=="connected")' >/dev/null;then
      break
    fi
    if [[ $attempt == 45 ]];then echo "Coder не подтвердил подключение $login/$mode" >&2;exit 1;fi
    sleep 2
  done
done
