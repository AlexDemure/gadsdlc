#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$(realpath "$0")")/../../../.."
umask 077
ctl=(systemctl)
container=gitlab
units=/etc/systemd/system
unit=workspace-sources
base=http://127.0.0.1:51080
if [[ ${1:-} == --local ]];then
  container=$(docker compose --env-file .site/local.env -f docker-compose.yaml ps -q gitlab)
  [[ $container =~ ^[0-9a-f]{12,64}$ ]]
  base=$2
  [[ $base =~ ^http://127[.]0[.]0[.]1:[0-9]+$ ]]
  ctl+=(--user)
  units=$HOME/.config/systemd/user
  unit=${COMPOSE_PROJECT_NAME:-workspace}-sources
  touch .site/source-local
elif [[ -f .site/source-local ]];then
  exit 1
fi
printf '%s\n' "$base" >.site/source-url
data=$(docker inspect "$container" |jq -er '.[0].Mounts[]|select(.Destination=="/var/opt/gitlab")|.Source')
queue=$data/workspace-events
docker exec "$container" install -d -o "$(id -u)" -g git -m770 /var/opt/gitlab/workspace-events
printf '%s\n' "$queue" >.site/source-queue
hook=/opt/gitlab/embedded/service/gitlab-rails/file_hooks/workspace-sources
scripts=services/development/gitlab/scripts
if ! docker exec "$container" cat "$hook" 2>/dev/null | cmp -s - "$scripts/source-hook.sh";then
  docker cp "$scripts/source-hook.sh" "$container:$hook"
  docker exec "$container" chmod 755 "$hook"
fi
mkdir -p "$units"
cat >"$units/$unit.path" <<EOF
[Unit]
Description=Watch GitLab source updates

[Path]
DirectoryNotEmpty=$queue

[Install]
WantedBy=default.target
EOF
cat >"$units/$unit.service" <<EOF
[Unit]
Description=Update the shared source tree from GitLab

[Service]
Type=oneshot
WorkingDirectory=$PWD
ExecStart="$PWD/$scripts/sources.sh" events
TimeoutStartSec=30min
EOF
"${ctl[@]}" daemon-reload
"${ctl[@]}" enable "$unit.path"
"${ctl[@]}" restart "$unit.path"
"$scripts/sources.sh"
