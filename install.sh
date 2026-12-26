#!/usr/bin/env bash
set -euo pipefail
umask 077
cd "$(dirname "$(realpath "$0")")"
for cmd in docker jq openssl flock curl; do command -v "$cmd" >/dev/null || { echo "Missing $cmd" >&2; exit 1; };done
docker compose version >/dev/null
export COMPOSE_PROJECT_NAME=gadsdlc
jq -e 'type=="array" and length>0 and all(.[];(.login|test("^[a-z][a-z0-9_]{0,30}$")) and .login!="akadmin" and (.active|type=="boolean")) and (map(.login)|unique|length)==length' configuration/users.json >/dev/null
jq -e 'all(.[];test("^[a-z0-9-]+/[a-z0-9-]+$"))' configuration/projects.json >/dev/null
shopt -s globstar
for file in factories/**/configuration/access.json; do
  jq -e --slurpfile users configuration/users.json 'type=="array" and (.-($users[0]|map(.login))==[])' "$file" >/dev/null
done
case ${1:---local} in
  --local|--demo) exec installation/local/install.sh "${1:---local}" ;;
  --stop|--status|--check)
    export HAPPIER_USERS
    HAPPIER_USERS=$(jq -c '[.[]|select(.active)|.login]' configuration/users.json)
    compose=(docker compose --env-file .site/local.env -f docker-compose.yaml)
    case "$1" in
      --stop) "${compose[@]}" stop ;;
      --status) "${compose[@]}" ps ;;
      --check) "${compose[@]}" config -q ;;
    esac ;;
  *) echo 'Usage: ./install.sh [--demo|--local|--check|--status|--stop]' >&2;exit 2 ;;
esac
