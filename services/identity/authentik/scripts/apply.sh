#!/usr/bin/env bash
set -euo pipefail
shopt -s globstar
umask 077
cd "$(dirname "$(realpath "$0")")/../../../.."
source installation/factories.sh
users_file=configuration/users.json
source .site/local.env
origin=http://127.0.0.1:59000
secret=$AUTHENTIK_BOOTSTRAP_TOKEN
ak() {
  local path=$1
  shift
  curl -fsS --max-time 40 --config <(printf 'header = "Authorization: Bearer %s"\n' "$secret") "$origin/api/v3/$path" "$@"
}
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
mkdir -p .site/passwords
ak 'core/users/?page_size=100' >"$tmp/users"
jq -e '.pagination.total_pages<=1' "$tmp/users" >/dev/null
while read -r user; do
  login=$(jq -r .login <<<"$user")
  record=$(jq -c --argjson u "$user" '[.results[]|select(.username==$u.login or .email==$u.email)]' "$tmp/users")
  if [[ $record == '[]' ]]; then
    [[ $(jq -r .active <<<"$user") == true ]] || continue
    jq '{username:.login,email,name,type:"internal",is_active:true}' <<<"$user"|ak core/users/ -H "Content-Type: application/json" -d @- |jq -c '[.]' >"$tmp/new"
    record=$(cat "$tmp/new")
    pk=$(jq -er '.[0].pk' "$tmp/new")
    if [[ ${1:-} == --local ]] && jq -e '.email == (.login + "@example.invalid") and (.login | IN("manager","developer","tester","designer"))' <<<"$user" >/dev/null; then
      printf "%s\n" "$login" >".site/passwords/$login"
    else
      openssl rand -hex 18 >".site/passwords/$login"
    fi
    jq -nc --rawfile p ".site/passwords/$login" '{password:($p|rtrimstr("\n"))}' |
      ak "core/users/$pk/set_password/" -X POST -H 'Content-Type: application/json' --data-binary @- >/dev/null
  fi
  jq -e --argjson u "$user" 'length==1 and .[0].username==$u.login and .[0].email==$u.email and .[0].type=="internal"' <<<"$record" >/dev/null || { echo "Несовпадение SSO $login" >&2; exit 1; }
  pk=$(jq -r '.[0].pk' <<<"$record")
  if [[ $(jq -r .active <<<"$user") == false ]]; then
    [[ "$login" != akadmin ]]
    if [[ $(jq -r '.[0].is_active' <<<"$record") == true ]]; then
      ak "core/users/$pk/" -X PATCH -H 'Content-Type: application/json' -d '{"is_active":false}' >/dev/null
    fi
    continue
  fi
  jq -e '.[0].is_active' <<<"$record" >/dev/null || { echo "SSO disabled $login" >&2; exit 1; }
  jq -c '.[0]|{pk,username,uid,email}' <<<"$record" >>"$tmp/active"
done < <(jq -c ".[]" "$users_file")
group() {
  local group_name=$1 members=$2 match payload
  match=$(ak "core/groups/?name=$group_name"|jq -r --arg n "$group_name" '.results[]|select(.name==$n)|.pk')
  payload=$(jq -nc --arg name "$group_name" --argjson users "$members" '{name:$name,users:$users}')
  if [[ -z $match ]]; then
    ak core/groups/ -H 'Content-Type: application/json' -d "$payload" >"$tmp/group"
  else
    ak "core/groups/$match/" |jq -e '.is_superuser==false and (.parents|length)==0' >/dev/null
    ak "core/groups/$match/" -X PATCH -H 'Content-Type: application/json' -d "$payload" >"$tmp/group"
  fi
  jq -e --argjson ids "$members" '(.users|sort)==($ids|sort)' "$tmp/group" >/dev/null
  jq -r '.name+" "+(.users|length|tostring)' "$tmp/group"
}
group workspace-employees "$(jq -s 'map(.pk)' "$tmp/active")"
everyone=$(jq -r .pk "$tmp/group")
for file in .site/modes/*/configuration/access.json; do
  group "factory-$(factory_name "$file")" "$(jq -s --slurpfile list "$file" 'map(select(.username as $u|$list[0]|index($u))|.pk)' "$tmp/active")"
done
jq -s . "$tmp/active" >.site/identities.tmp
mv .site/identities.tmp .site/identities.json
scope=server
if [[ ${1:-} == --local ]];then scope=local;fi
apps=$(jq -er --arg scope "$scope" '.[$scope][]' configuration/access.json)
mapfile -t apps <<<"$apps"
for app in "${apps[@]}"; do
  target=$(ak "core/applications/$app/"|jq -er 'select(.policy_engine_mode=="any")|.pk')
  ak "policies/bindings/?target=$target&page_size=100" >"$tmp/bindings"
  if ! jq -e --arg g "$everyone" --arg t "$target" 'any(.results[];.group==$g and .target==$t and .enabled and (.negate|not))' "$tmp/bindings" >/dev/null; then
    jq -nc --arg g "$everyone" --arg t "$target" '{group:$g,target:$t,order:100,enabled:true,negate:false}' |
      ak policies/bindings/ -H 'Content-Type: application/json' -d @- |jq -e '.enabled' >/dev/null
  fi
done
