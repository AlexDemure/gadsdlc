#!/usr/bin/env bash
set -euo pipefail
shopt -s globstar
umask 077
cd "$(dirname "$(realpath "$0")")/../../../.."
source installation/factories.sh
mkdir -p .site
next=$(mktemp -d .site/profiles.XXXXXXXX)
trap 'rm -rf -- "$next"' EXIT
for file in factories/**/configuration/access.json; do
  mode=$(factory_name "$file")
  while read -r user; do
    [[ $user =~ ^[a-z][a-z0-9_]{0,30}$ ]]
    dest=$next/$user/$mode
    ./services/workspace/coder/scripts/profile.sh "${file%/configuration/access.json}" "$dest" "$user"
    ln -s instructions.md "$dest/AGENTS.md"
  done < <(jq -r --slurpfile users configuration/users.json '.[] as $login|$users[0][]|select(.active and .login==$login)|.login' "$file")
done
# This directory contains generated instructions only.
if [[ -d .site/profiles ]]; then mv .site/profiles "$next.previous"; fi
mv "$next" .site/profiles
if [[ -d $next.previous ]]; then rm -rf -- "$next.previous"; fi
