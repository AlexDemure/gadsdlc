#!/usr/bin/env bash
set -euo pipefail
shopt -s globstar
umask 077
cd "$(dirname "$(realpath "$0")")/../../../.."
source installation/factories.sh
mkdir -p .site
next=$(mktemp -d .site/profiles.XXXXXXXX)
trap 'rm -rf -- "$next"' EXIT
for file in .site/modes/*/configuration/team.json; do
  mode=$(factory_name "$file")
  while read -r user; do
    [[ $user =~ ^[a-z][a-z0-9_]{0,30}$ ]]
    dest=$next/$user/$mode
    ./services/workspace/coder/scripts/profile.sh "${file%/configuration/team.json}" "$dest" "$user"
    chmod -R a+rX "$dest"
    ln -s instructions.md "$dest/AGENTS.md"
  done < <(jq -r --slurpfile users configuration/users.json '.[].login as $login|$users[0][]|select(.active and .login==$login)|.login' "$file")
done
# Keep the mounted directories of unchanged agents, including their inodes.
shopt -s nullglob
mkdir -p .site/profiles "$next/.previous"
for current in .site/profiles/*/*; do
  relative=${current#.site/profiles/}
  if [[ -d $next/$relative ]] && diff -qr --no-dereference "$current" "$next/$relative" >/dev/null; then
    continue
  fi
  mkdir -p "$next/.previous/${relative%/*}"
  mv "$current" "$next/.previous/$relative"
done
for generated in "$next"/*/*; do
  relative=${generated#"$next"/}
  [[ ! -d .site/profiles/$relative ]] || continue
  mkdir -p ".site/profiles/${relative%/*}"
  mv "$generated" ".site/profiles/$relative"
done
