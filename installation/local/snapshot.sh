#!/usr/bin/env bash
# Cold copy of a local Compose installation. Restore is called by install.sh.
set -euo pipefail
umask 077
cd "$(dirname "$(realpath "$0")")/../.."
[[ $PWD != /srv/workspace && ! -e .site/existing && ! -e .site/env && ! -e .site/services.env ]]
project=${COMPOSE_PROJECT_NAME:-gadsdlc}
if [[ -f .site/project-name ]]; then project=$(<.site/project-name);fi
[[ $project =~ ^[a-z0-9][a-z0-9_-]*$ ]]
key=${XDG_CONFIG_HOME:-$HOME/.config}/workspace-recovery/$project.key
archive=.recovery/workspace.tar.gpg
image=node@sha256:33e98153370617144233984251c9a2cb01784ecedc8dad02f5f79c68ad6c247c
box=(docker run --rm --network none --read-only --security-opt no-new-privileges)
crypt=(gpg --batch --no-symkey-cache --pinentry-mode loopback --passphrase-file "$key")
if [[ ${1:-} == restore ]];then
  [[ ! -e .site/recovery.pending ]] || { echo "Незавершённое восстановление. Проверьте копию и целевой каталог." >&2;exit 1; }
  [[ -f $archive && ! -e .site/local.env ]] || exit 0
  [[ -s $key && ! -L $key && ! -e .volumes && ! -L .site && ! -L .recovery ]] ||
    { echo "Для восстановления нужен ключ $key и пустой каталог данных" >&2;exit 1; }
  [[ -z $(find .site -mindepth 1 ! -name installation.lock ! -name project-name -print -quit) ]]
  [[ -z $(docker ps -aq --filter "label=com.docker.compose.project=$project") ]]
  stage=$(mktemp -d .recovery/restore.XXXXXXXX)
  trap '"${box[@]}" -v "$PWD/$stage:/stage" "$image" find /stage -mindepth 1 -delete; rmdir "$stage"' EXIT
  "${crypt[@]}" --decrypt "$archive" | "${box[@]}" -i -v "$PWD/$stage:/stage" "$image" tar -C /stage -xpf -
  [[ -s $stage/.site/local.env && -d $stage/.volumes && ! -L $stage/.site && ! -L $stage/.volumes ]]
  [[ $(<"$stage/manifest") == "$project" ]]
  shopt -s nullglob
  volumes=("$stage"/volumes/*)
  (( ${#volumes[@]} > 0 ))
  for dir in "${volumes[@]}";do
    name=${dir##*/}
    [[ -d $dir && ! -L $dir && ( $name == "$project"_* || $name == "$project"-agent-* ) ]]
    if docker volume inspect "$name" >/dev/null 2>&1;then echo "Том $name уже существует" >&2;exit 1;fi
  done
  touch .site/recovery.pending
  for dir in "${volumes[@]}";do
    name=${dir##*/}
    labels=()
    if [[ $name == "$project"_* ]];then
      labels=(--label "com.docker.compose.project=$project" --label "com.docker.compose.volume=${name#"$project"_}")
    fi
    docker volume create "${labels[@]}" "$name" >/dev/null
    "${box[@]}" -v "$PWD/$dir:/source:ro" -v "$name:/target" "$image" sh -ec 'test -z "$(ls -A /target)"; cp -a /source/. /target/'
  done
  "${box[@]}" -v "$PWD/$stage:/stage" -v "$PWD/.site:/site" -v "$PWD/.volumes:/data" "$image" sh -ec '
    cp -a /stage/.site/. /site/
    cp -a /stage/.volumes/. /data/
    find /stage -mindepth 1 -delete'
  rmdir "$stage"
  trap - EXIT
  unlink .site/recovery.pending
  echo "Восстановлены данные $project"
  exit
fi
[[ $# == 0 && -s .site/local.env && -d .volumes && ! -e .site/recovery.pending && ! -L .recovery ]]
exec 9>.site/installation.lock
flock -n 9
mkdir -p .recovery
[[ ! -e $archive ]] || { echo "Сохраните предыдущую копию отдельно" >&2;exit 1; }
owners=$(docker ps -a --filter "label=com.docker.compose.project=$project" --format '{{.Label "com.docker.compose.project.working_dir"}}'|sort -u)
[[ $owners == "$PWD" ]]
command -v gpg >/dev/null
docker image inspect "$image" >/dev/null
export COMPOSE_PROJECT_NAME=$project
docker ps --filter "name=^/memmy-$project-agent-" -q |xargs -r docker stop >/dev/null
docker ps --filter "label=gad.project=$project" -q |xargs -r docker stop >/dev/null
docker compose --env-file .site/local.env -f docker-compose.yaml stop -t 90
[[ -z $(docker ps --filter "label=com.docker.compose.project=$project" -q) ]]
mkdir -p "$(dirname "$key")"
if [[ ! -e $key ]];then (set -C;openssl rand -hex 32 >"$key");fi
[[ -s $key && ! -L $key ]]
stage=$(mktemp -d .recovery/save.XXXXXXXX)
trap 'rm -r -- "$stage"' EXIT
printf '%s\n' "$project" >"$stage/manifest"
mounts=()
while read -r name;do
  [[ $name == "$project"_* || $name == "$project"-agent-* ]] || continue
  if [[ $name == "$project"_* ]];then
    [[ $(docker volume inspect "$name" -f '{{index .Labels "com.docker.compose.project"}}') == "$project" ]] || continue
  fi
  [[ -z $(docker ps -q --filter "volume=$name") ]]
  mounts+=(-v "$name:/copy/volumes/$name:ro")
done < <(docker volume ls -q)
(( ${#mounts[@]} > 0 ))
"${box[@]}" -v "$PWD/.site:/copy/.site:ro" -v "$PWD/.volumes:/copy/.volumes:ro" \
  -v "$PWD/$stage/manifest:/copy/manifest:ro" "${mounts[@]}" "$image" \
  tar -C /copy --exclude=.site/installation.lock -cpf - manifest .site .volumes volumes |
  "${crypt[@]}" --compress-algo none --symmetric --output "$stage/archive"
mv "$stage/archive" "$archive"
printf 'Копия %s\nКлюч храните отдельно %s\n' "$archive" "$key"
