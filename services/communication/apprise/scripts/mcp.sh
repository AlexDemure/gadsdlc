#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$(realpath "$0")")/../../../.."
src=services/communication/apprise/mcp
cache=.site/notify/mcp
if [[ -f $cache/node_modules/@ivotoby/openapi-mcp-server/dist/cli.js ]] &&
   cmp -s "$src/package-lock.json" "$cache/package-lock.json" && cmp -s "$src/package.json" "$cache/package.json";then exit 0;fi
mkdir -p .site/notify
stage=$(mktemp -d .site/notify/mcp.XXXXXXXX)
cp "$src"/package*.json "$stage/"
docker run --rm --user "$(id -u):$(id -g)" -e HOME=/tmp --cap-drop ALL --security-opt no-new-privileges -v "$PWD/$stage:/app" -w /app \
  node@sha256:33e98153370617144233984251c9a2cb01784ecedc8dad02f5f79c68ad6c247c \
  npm ci --omit=dev --ignore-scripts --no-audit --no-fund
test -f "$stage/node_modules/@ivotoby/openapi-mcp-server/dist/cli.js"
if [[ -d $cache ]];then mv "$cache" "$stage.previous";fi
mv "$stage" "$cache"
if [[ -d $stage.previous ]];then rm -r -- "$stage.previous";fi
