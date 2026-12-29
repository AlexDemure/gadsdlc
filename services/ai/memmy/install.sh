#!/usr/bin/env bash
set -euo pipefail
umask 077
agent=$1
login=$2
[[ $agent =~ ^[a-zA-Z0-9_.-]+$ && $login =~ ^[a-zA-Z0-9_-]+$ ]]
dir=$PWD/services/ai/memmy
name=memmy-$agent
if ! jq -e --arg user "$login" '.users|index($user)!=null' "$dir/users.json" >/dev/null;then
  if [[ -d $PWD/.site/memmy/$agent ]];then
    if docker exec -u node "$agent" test -e /home/node/.codex/hooks.json;then
      docker exec -u node "$agent" cat /home/node/.codex/hooks.json | cmp - "$PWD/.site/memmy/$agent/.codex/hooks.json"
    fi
    docker exec -u node "$agent" sh -ec '
      cd "$HOME"
      if test -f .codex/hooks/.workspace-memmy;then
        rm -f .codex/hooks/memmy-memory-config.json .codex/hooks/memmy-resume-hook.mjs .codex/hooks/memmy-workspace-bridge.mjs .codex/hooks/.workspace-memmy
        rm -f .config/opencode/plugins/memmy-memory-config.json .config/opencode/plugins/memmy-memory.js .config/opencode/plugins/memmy-workspace-bridge.mjs .config/opencode/commands/memmy-resume.md
        if grep -qs memmy-resume-hook .codex/hooks.json;then rm -f .codex/hooks.json;fi
      fi'
  fi
  if docker inspect "$name" >/dev/null 2>&1;then docker rm -f "$name" >/dev/null;fi
  exit 0
fi
root=$PWD/.site/memmy
mkdir -p "$root"
exec 9>"$root/install.lock"
flock 9
cd "$root"
if [[ ! -f app/.ready ]];then
  curl -fsSL --retry 2 -o cli.tgz https://github.com/MemTensor/memmy-agent/releases/download/v1.3.1/memmy-agent-linux-cli.tar.gz
  echo '243af8042059acc5736156e3d58d0f548635865e942806effd865109112cfb5c  cli.tgz' | sha256sum -c -
  mkdir -p app
  chmod 755 app
  (umask 022; tar --no-same-owner -xzf cli.tgz -C app)
  docker run --rm --user "$(id -u):$(id -g)" -e HOME=/tmp -v "$PWD/app:/app" -w /app node@sha256:33e98153370617144233984251c9a2cb01784ecedc8dad02f5f79c68ad6c247c npm ci --ignore-scripts --omit=dev --workspace @memmy/memory --no-audit --no-fund >install.log 2>&1 || { tail -4 install.log;exit 1; }
  chmod -R a+rX app
  touch app/.ready
fi
home=$root/$agent
mkdir -p "$home"/{.codex/sessions,.config/opencode,.local/share/opencode,.memmy}
if [[ ! -e $home/.memmy/config.yaml ]];then cp "$dir/memory.yaml" "$home/.memmy/config.yaml";fi
touch "$home/.codex/config.toml" "$home/.local/share/opencode/opencode.db"
echo '{}' >"$home/.config/opencode/opencode.json"
if [[ $EUID == 0 ]];then chown -R 1000:1000 "$home";fi
image=$(docker inspect -f '{{.Image}}' "$agent")
id=$(docker inspect -f '{{.Id}}' "$agent")
if [[ $(docker inspect -f '{{index .Config.Labels "workspace.agent"}}/{{index .Config.Labels "workspace.lock"}}' "$name" 2>/dev/null || :) != "$id/flock" ]];then
  if docker inspect "$name" >/dev/null 2>&1;then docker rm -f "$name" >/dev/null;fi
  docker run -d --name "$name" --label "workspace.agent=$id" --label workspace.lock=flock --init --restart unless-stopped \
    --network "container:$agent" --user 1000:1000 --read-only --tmpfs /tmp:rw,size=128m \
    --memory 1g --cpus 1 --cap-drop ALL --security-opt no-new-privileges \
    -v "$root/app:/app:ro" -v "$home:/home/node" -w /app \
    -e MEMMY_EMBEDDING_MODEL_ROOT=/app/resources/embedding-models \
    --entrypoint /usr/bin/flock "$image" -n -F /home/node/.memmy/workspace.lock sh -ec '
      # The container can reuse a previous PID. Only the exclusive database owner
      # may clear stale Memmy PID markers after an interrupted shutdown.
      rm -f /home/node/.memmy/memory-service/service.lock /home/node/.memmy/memory.sqlite.server.lock
      exec node Memory/dist/src/server/index.js
    ' >/dev/null
else
  [[ $(docker inspect -f '{{.State.Running}}' "$name") == true ]] || docker start "$name" >/dev/null
fi
url=http://127.0.0.1:18960/api/v1
for attempt in {1..30};do
  if docker exec "$name" curl --max-time 3 -fs "$url/health" | jq -e '.status=="ready"' >/dev/null;then break;fi
  if [[ $attempt == 30 ]];then echo "Memmy unavailable for $agent" >&2;exit 1;fi
  sleep 1
done
if [[ ! -s $home/.config/opencode/plugins/memmy-memory.js || ! -s $home/.codex/hooks.json ]];then
  for source in codex opencode;do
    docker exec "$name" curl --max-time 90 -fsS -H 'x-memmy-viewer: 1' -H 'Content-Type: application/json' -d '{}' "$url/agent-sources/$source/plugin" >/dev/null
  done
fi
# Copy only native adapters. The service never mounts the agent home.
cfg=$(docker inspect -f '{{range .Mounts}}{{if eq .Destination "/home/node/.codex/config.toml"}}{{.Source}}{{end}}{{end}}' "$agent")
if docker exec -u node "$agent" test -e /home/node/.codex/hooks.json;then
  docker exec -u node "$agent" cat /home/node/.codex/hooks.json | cmp - "$home/.codex/hooks.json"
fi
docker exec -u node "$agent" sh -ec '
  cd "$HOME"
  umask 077
  mkdir -p .codex/hooks .config/opencode/plugins .config/opencode/commands
  if test -e .codex/hooks.json && ! test -f .codex/hooks/.workspace-memmy;then
    echo "Existing Codex hooks require a manual merge" >&2
    exit 1
  fi
  touch .codex/hooks/.workspace-memmy
'
cd "$home"
tar cf - .codex/hooks.json .codex/hooks/memmy-{memory-config.json,resume-hook.mjs,workspace-bridge.mjs} \
  .config/opencode/plugins/memmy-{memory-config.json,memory.js,workspace-bridge.mjs} \
  .config/opencode/commands/memmy-resume.md |
  docker exec -i -u node "$agent" sh -ec 'cd "$HOME";umask 077;tar xmf -;chmod 600 .codex/hooks/memmy-memory-config.json .config/opencode/plugins/memmy-memory-config.json'
grep -q '^trusted_hash' .codex/config.toml
if [[ -n $cfg ]];then
  if ! grep -q '^\[hooks.state' "$cfg";then { echo; cat .codex/config.toml; } >>"$cfg";fi
else
  docker exec -i -u node "$agent" sh -ec '
    umask 077
    file=$HOME/.codex/config.toml
    if ! grep -qs "^\[hooks.state" "$file";then { echo;cat; } >>"$file";fi
  ' <.codex/config.toml
fi
docker exec -u node "$agent" sh -ec 'grep -q "hooks.json:user_prompt_submit" ~/.codex/config.toml && curl -fsS http://127.0.0.1:18960/api/v1/health >/dev/null'
