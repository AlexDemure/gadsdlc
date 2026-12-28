#!/usr/bin/env bash
set -euo pipefail
umask 077
cd "$(dirname "$(realpath "$0")")/../../../.."
cfg=services/development/gitlab/configuration/access.json
base="https://gitlab.${DOMAIN:?}/api/v4"
if [[ ${1:-} == --local ]];then base=http://127.0.0.1:59080/api/v4;fi
token=$(<"${GITLAB_TOKEN_FILE:?}")
header="PRIVATE-TOKEN: $token"
if [[ ${1:-} == --local ]];then header="Authorization: Bearer $token";fi
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
api() {
  local url=$1
  shift
  curl -fsS --max-time 60 --config <(printf 'header = "%s"\n' "$header") "$base/$url" "$@"
}
api user | jq -e '.is_admin==true' >/dev/null
provider=$(jq -er .provider "$cfg")
default_role=$(jq -er .access "$cfg")
owner=$(jq -er .owner "$cfg")
dashboard=$(jq -er '.dashboard | select(.=="groups")' "$cfg")
jq -e --arg owner "$owner" 'any(.[]; .active and .login==$owner)' configuration/users.json >/dev/null
while read -r user; do
  login=$(jq -r .login <<<"$user")
  username=$(jq -r --arg u "$login" '.usernames[$u]//$u' "$cfg")
  email=$(jq -r .email <<<"$user")
  active=$(jq -r .active <<<"$user")
  record=$(api "users?username=$username" | jq -c '.[0]')
  if [[ $record == null ]]; then
    [[ $active == true ]] || continue
    echo "GitLab + $username"
    record=$(api users -X POST -d "username=$username&provider=$provider&extern_uid=$login&skip_confirmation=true&force_random_password=true" --data-urlencode "email=$email" --data-urlencode "name=$(jq -r .name <<<"$user")")
  fi
  jq -e --arg email "$email" --arg login "$login" --arg p "$provider" '
    .email==$email and (.admin!=true) and any(.identities[]; .provider==$p and .extern_uid==$login)
  ' <<<"$record" >/dev/null || { echo "Проверьте SSO $login" >&2; exit 1; }
  id=$(jq -r .id <<<"$record")
  if [[ $active == false ]]; then
    if [[ $(jq -r .state <<<"$record") == active ]]; then api "users/$id/block" -X POST >/dev/null; fi
    echo "$id" >>"$tmp/inactive"
  else
    jq -e '.state=="active"' <<<"$record" >/dev/null || { echo "GitLab blocked $login" >&2; exit 1; }
    echo "$id" >>"$tmp/active"
    if [[ $login == "$owner" ]]; then echo "$id" >"$tmp/owner"; fi
  fi
done < <(jq -c '.[]' configuration/users.json)
owner_id=$(<"$tmp/owner")
members() {
  local page=1 batch
  while :; do
    batch=$(api "groups/$gid/members?per_page=100&page=$page")
    jq -c '.[]' <<<"$batch"
    if (( $(jq length <<<"$batch") < 100 )); then break; fi
    ((page+=1))
  done
}
while read -r group; do
  gid=$(api "groups/${group//\//%2F}"|jq -er --arg path "$group" 'select(.full_path==$path and .marked_for_deletion_on==null)|.id')
  members >"$tmp/group"
  echo "GitLab $group"
  while read -r id; do
    role=$default_role
    if [[ $id == "$owner_id" ]]; then role=50; fi
    level=$(jq -s --argjson id "$id" 'map(select(.id==$id))[0].access_level//0' "$tmp/group")
    if (( level == 0 )); then
      api "groups/$gid/members" -X POST -d "user_id=$id&access_level=$role" >/dev/null
    elif (( level < role )); then
      api "groups/$gid/members/$id" -X PUT -d "access_level=$role" >/dev/null
    fi
  done <"$tmp/active"
  if [[ -f $tmp/inactive ]]; then
    while read -r id; do
      if jq -se --argjson id "$id" 'any(.[];.id==$id and .access_level<50)' "$tmp/group" >/dev/null; then
        api "groups/$gid/members/$id" -X DELETE >/dev/null
      fi
    done <"$tmp/inactive"
  fi
  members >"$tmp/check"
  jq -se --slurpfile ids "$tmp/active" --argjson r "$default_role" --argjson owner "$owner_id" 'map(select(.access_level>=$r)|.id) as $ok | ($ids-$ok)==[] and any(.[]; .id==$owner and .access_level==50)' "$tmp/check" >/dev/null
done < <(jq -r '.groups[]' "$cfg")

# Стартовая страница для сотрудников из реестра SSO.
container=gitlab
if [[ ${1:-} == --local ]]; then
  container=$(docker compose --env-file .site/local.env -f docker-compose.yaml ps -q gitlab)
  [[ $container =~ ^[0-9a-f]{12,64}$ ]] || { echo "GitLab container unavailable" >&2; exit 1; }
fi
docker exec -e TEAM_IDS="$(paste -sd, "$tmp/active")" -e TEAM_DASHBOARD="$dashboard" "$container" gitlab-rails runner '
  ids = ENV.fetch("TEAM_IDS").split(",").map { |id| Integer(id) }
  dashboard = ENV.fetch("TEAM_DASHBOARD")
  users = User.where(id: ids)
  User.transaction do
    users.where.not(dashboard: dashboard).each { |user| user.update!(dashboard: dashboard) }
    raise "GitLab dashboard" unless users.count == ids.size && users.all? { |user| user.effective_dashboard_for_routing == dashboard }
  end
  puts "GitLab /dashboard/#{dashboard} #{ids.size}"
'
