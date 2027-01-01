#!/usr/bin/env bash
set -euo pipefail
umask 077
cd "$(dirname "$(realpath "$0")")"
for cmd in docker git systemctl jq openssl flock curl sha256sum; do command -v "$cmd" >/dev/null || { echo "Missing $cmd" >&2; exit 1; };done
docker compose version >/dev/null
export COMPOSE_PROJECT_NAME=gadsdlc
if [[ -s .site/project-name ]]; then
  COMPOSE_PROJECT_NAME=$(<.site/project-name)
  [[ $COMPOSE_PROJECT_NAME =~ ^gadsdlc-[a-z0-9][a-z0-9-]*$ ]] || exit 2
fi
jq -e 'type=="array" and length>0 and all(.[];(.login|test("^[a-z][a-z0-9_]{0,30}$")) and .login!="akadmin" and (.active|type=="boolean")) and (map(.login)|unique|length)==length' configuration/users.json >/dev/null
jq -e 'all(.[];test("^[a-z0-9_-]+(/[a-z0-9_-]+)+$"))' configuration/projects.json >/dev/null
shopt -s globstar nullglob
source installation/factories.sh
for file in .site/modes/*/configuration/access.json; do
  jq -e --slurpfile users configuration/users.json 'type=="array" and (.-($users[0]|map(.login))==[])' "$file" >/dev/null
done
for team in .site/modes/*/configuration/team.json; do
  jq -e --slurpfile members "${team%/*}/access.json" '
    type=="array" and (map(.login)|unique|length)==length and
    all(.[]; (.login as $id | $members[0]|index($id)!=null) and
      (.tags|type=="array" and all(.[];type=="string" and length>0)) and
      (.telegram==null or (.telegram|test("^[A-Za-z0-9_]{5,32}$"))))' "$team" >/dev/null ||
    { echo "Invalid team configuration in $team" >&2; exit 1; }
done
if [[ ${1:-} == --check ]];then ./services/identity/vpn/install.sh check;fi
case ${1:-} in
  "") exec installation/local/install.sh ;;
  --stop|--status|--check)
    export HAPPIER_USERS
    HAPPIER_USERS=$(jq -c '[.[]|select(.active)|.login]' configuration/users.json)
    compose=(docker compose --env-file .site/local.env -f docker-compose.yaml)
    case "$1" in
      --stop) docker ps -q --filter "label=gad.vpn=$COMPOSE_PROJECT_NAME" | xargs -r docker stop; docker ps -q --filter "label=gad.project=$COMPOSE_PROJECT_NAME" | xargs -r docker stop; "${compose[@]}" stop; if [[ -d .site/notify/agents/auth ]]; then docker compose --project-directory . -p "$COMPOSE_PROJECT_NAME-notify" -f services/communication/apprise/delivery.yaml stop; fi ;;
      --status) "${compose[@]}" ps; docker ps -a --filter "label=gad.project=$COMPOSE_PROJECT_NAME" --format "table {{.Names}}\t{{.Status}}" ;;
      --check) "${compose[@]}" config -q ;;
    esac ;;
  *) echo 'Usage: ./install.sh [--check|--status|--stop]' >&2;exit 2 ;;
esac
