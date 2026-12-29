#!/usr/bin/env bash
# Only this process writes to the shared GitLab checkout.
set -euo pipefail
cd "$(dirname "$(realpath "$0")")/../../../.."
umask 077
cfg=services/development/gitlab/configuration/access.json
jq -e '.groups | length>0 and all(.[];test("^[a-zA-Z0-9_-]+(/[a-zA-Z0-9_-]+)*$"))' "$cfg" >/dev/null
root=$PWD/.site/checkout
state=$PWD/.site/source-index
mkdir -p "$state" "$root"
exec 9>.site/checkout.lock
flock 9
tmp=$(mktemp -d "$PWD/.site/checkout-stage.XXXXXXXX")
trap 'rm -r -- "$tmp"' EXIT
base=$(<.site/source-url)
if [[ -f .site/source-local ]];then
  source .site/local.env
  url=$base
  token=$(curl -fsS "$base/oauth/token" -d 'grant_type=password&username=root' --data-urlencode password@<(printf %s "$GITLAB_ROOT_PASSWORD") |jq -er .access_token)
else
  source installation/server/site.env
  source .site/env
  url="https://gitlab.$DOMAIN"
  token=$(<"${GITLAB_TOKEN_FILE:?}")
fi
api() {
  curl -fsS --max-time 120 --config <(printf 'header = "Authorization: Bearer %s"\n' "$token") "$base/api/v4/$1"
}
export root tmp url base state GIT_LFS_SKIP_SMUDGE=1 GIT_TERMINAL_PROMPT=0
export GIT_CONFIG_COUNT=1 GIT_CONFIG_KEY_0="http.$base/.extraHeader"
export GIT_CONFIG_VALUE_0="Authorization: Basic $(printf 'oauth2:%s' "$token"|base64 -w0)"
umask 022
checkout_source() {
  set -euo pipefail
  local id=$1 path=$2 dest=$root/$2 stage old
  [[ $id =~ ^[0-9]+$ && $path =~ ^[a-zA-Z0-9_-]+(/[a-zA-Z0-9_-][a-zA-Z0-9_.-]*)+$ ]] || return 1
  [[ $(realpath -m "$dest") == "$dest" ]] || return 1
  if [[ -d $dest/.git ]];then
    [[ $(git -C "$dest" remote get-url origin) == "$url/$path.git" ]] || return 1
    if [[ $3 == event ]];then
      git -C "$dest" fetch -q --depth=1 "$base/$path.git" HEAD
      git -C "$dest" checkout -q --detach FETCH_HEAD
    fi
  else
    [[ ! -e $dest ]] || return 1
    stage=$(mktemp -d "$tmp/repo.XXXXXXXX")
    git clone -q --depth=1 --no-tags "$base/$path.git" "$stage"
    git -C "$stage" remote set-url origin "$url/$path.git"
    chmod 755 "$stage"
    mkdir -p "${dest%/*}"
    mv -T "$stage" "$dest"
  fi
  if [[ -s $state/$id ]];then
    old=$(<"$state/$id")
    if [[ $old != "$path" && -d $root/$old/.git ]];then mv -T "$root/$old" "$state/retired-$id-$(date +%s%N)";fi
  fi
  echo "$path" >"$state/$id"
}
export -f checkout_source
# Trust only the root-owned checkout paths, never a global safe.directory wildcard.
git_directories() {
  {
    echo '[safe]'
    for f in "$state"/[0-9]*;do
      [[ -f $f ]] || continue
      printf '  directory = /workspace/gitlab/%s\n' "$(<"$f")"
      # file:// clones check the Git directory separately from the worktree.
      printf '  directory = /workspace/gitlab/%s/.git\n' "$(<"$f")"
    done
  } >"$tmp/gitconfig"
  mv -T "$tmp/gitconfig" "$root/.gitconfig"
}
if [[ ${1:-} == events ]];then
  # Batch bursts of pushes and stay below the systemd start limit.
  sleep 3
  pending=
  trap 'if [[ -n $pending ]];then touch "$pending";fi; rm -r -- "$tmp"' EXIT
  queue=$(<.site/source-queue)
  for marker in "$queue"/*;do
    [[ -f $marker ]] || continue
    id=${marker##*/}
    [[ $id =~ ^[0-9]+$ ]] || continue
    pending=$marker
    unlink "$marker"
    status=$(curl -sS --max-time 60 --config <(printf 'header = "Authorization: Bearer %s"\n' "$token") -o "$tmp/info" -w '%{http_code}' "$base/api/v4/projects/$id")
    case "$status" in
      200) path=$(jq -r --slurpfile cfg "$cfg" '.path_with_namespace as $p | select(.archived==false and .marked_for_deletion_at==null and .marked_for_deletion_on==null and .empty_repo!=true and .default_branch!=null and any($cfg[0].groups[]; . as $g | $p|startswith($g+"/"))) | $p' "$tmp/info") ;;
      404) path= ;;
      *) echo "GitLab $id HTTP $status" >&2;exit 1 ;;
    esac
    if [[ -n $path ]];then
      checkout_source "$id" "$path" event
    elif [[ -s $state/$id ]];then
      old=$(<"$state/$id")
      if [[ -d $root/$old/.git ]];then mv -T "$root/$old" "$state/retired-$id-$(date +%s%N)";fi
      unlink "$state/$id"
    fi
    pending=
  done
  git_directories
  exit
fi
while read -r group;do
  page=1
  while :; do
    api "groups/${group//\//%2F}/projects?include_subgroups=true&with_shared=false&archived=false&per_page=100&order_by=id&sort=asc&page=$page" >"$tmp/page"
    jq -r --arg group "$group/" '.[] | select(.marked_for_deletion_at==null and .marked_for_deletion_on==null and .empty_repo!=true and .default_branch!=null)
      | select(.path_with_namespace|startswith($group)) | [.id,.path_with_namespace] | @tsv' "$tmp/page" >>"$tmp/paths"
    if (( $(jq length "$tmp/page") < 100 ));then break;fi
    ((page+=1))
  done
done < <(jq -r '.groups[]' "$cfg")
sort -u "$tmp/paths" >"$tmp/list"
xargs -r -P 4 -n 2 bash -c 'checkout_source "$1" "$2" initial' _ <"$tmp/list"
git_directories
chmod 755 "$root"
echo "GitLab $(wc -l <"$tmp/list")"
