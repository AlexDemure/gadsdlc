#!/usr/bin/env bash
set -euo pipefail
umask 077
cd "$(dirname "$(realpath "$0")")/../../../.."
source .site/local.env
export DOMAIN=gad.localhost NO_PROXY=127.0.0.1,localhost
export GITLAB_TOKEN_FILE="$PWD/.site/local-gitlab-token"
trap 'if [[ -f "$GITLAB_TOKEN_FILE" ]];then unlink "$GITLAB_TOKEN_FILE";fi' EXIT
base=http://127.0.0.1:59080
for i in {1..120}; do
  if curl -fsS --max-time 10 "$base/users/sign_in" >/dev/null 2>&1 &&
    curl -fsS --max-time 20 "$base/oauth/token" -d 'grant_type=password&username=root' --data-urlencode password@<(printf %s "$GITLAB_ROOT_PASSWORD") |
    jq -er '.access_token | strings | select(length>0)' >"$GITLAB_TOKEN_FILE"; then break; fi
  if [[ $i == 120 ]]; then echo "GitLab did not become ready" >&2; exit 1; fi
  sleep 3
done
api(){
  local path=$1
  shift
  curl -fsS --config <(printf 'header = "Authorization: Bearer %s"\n' "$(<"$GITLAB_TOKEN_FILE")") "$base/api/v4/$path" "$@"
}
api user |jq -e '.is_admin' >/dev/null
api application/settings -X PUT -d 'signup_enabled=false&send_user_confirmation_email=false' >/dev/null
while read -r name;do
  path=
  parent=()
  IFS=/ read -ra segments <<<"$name"
  for segment in "${segments[@]}";do
    path=${path:+$path/}$segment
    if ! record=$(api "groups/${path//\//%2F}" 2>/dev/null);then
      record=$(api groups -d "name=$segment&path=$segment&visibility=private" "${parent[@]}")
    fi
    id=$(jq -er --arg path "$path" 'select(.full_path==$path)|.id' <<<"$record")
    parent=(-d "parent_id=$id")
  done
done < <(jq -nr --slurpfile access services/development/gitlab/configuration/access.json --slurpfile projects configuration/projects.json '
  ($access[0].groups + ($projects[0] | map(split("/")[:-1] | join("/")))) | unique[]')
./services/development/gitlab/scripts/access.sh --local
while read -r path;do
  if ! api "projects/${path//\//%2F}" >/dev/null 2>&1;then
    parent=${path%/*}
    group=$(api "groups/${parent//\//%2F}" |jq -er .id)
    api projects -X POST -d "namespace_id=$group&path=${path##*/}&name=${path##*/}&visibility=private&initialize_with_readme=true&default_branch=main" >/dev/null
  fi
done < <(jq -r '.[]' configuration/projects.json)

# Seed only a pristine demo. Never overwrite the team's work.
if jq -e 'index("small-team/fieldnotes") != null' configuration/projects.json >/dev/null; then
  project=projects/small-team%2Ffieldnotes
  head=$(api "$project/repository/branches/main" | jq -er .commit.id)
  tree=$(api "$project/repository/tree?ref=$head")
  if jq -e 'map(.path)==["README.md"]' <<<"$tree" >/dev/null &&
     api "$project/repository/commits/$head" | jq -e '.parent_ids==[] and .title=="Initial commit"' >/dev/null; then
    factory=factories/small/team/development
    jq -n --rawfile scenario "$factory/README.md" --rawfile release "$factory/templates/release.md" \
      '{branch:"main",commit_message:"Add Fieldnotes exercise and release template",actions:[
        {action:"create",file_path:"docs/story.md",content:($scenario|split("## Пример FN-1")[1]|"# FN-1"+.)},
        {action:"create",file_path:"docs/release.md",content:$release}]}' |
      api "$project/repository/commits" -H 'Content-Type: application/json' --data-binary @- >/dev/null
  fi
fi
