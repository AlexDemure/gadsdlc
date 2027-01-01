#!/usr/bin/env bash
set -euo pipefail
umask 022
src=$1/configuration
dest=$2
python3 -B installation/modes/build.py "$src" "$dest" "$3"
cat services/workspace/storage/instructions.md >> "$dest/instructions.md"
install -m644 services/workspace/storage/retention.conf "$dest/retention.conf"
if jq -e '.routes|length>0' "$src/profile.json" >/dev/null;then
  route=$(jq -er '.routes|select(length==1)|.[0]' "$src/profile.json")
  jq '{route,enabled:true}' "$src/routes/$route/notifications.json" >"$dest/notifications.json"
  mkdir -p "$dest/delivery/node_modules"
  sed "s/ROUTE/$route/g" services/communication/apprise/mcp/openapi.yaml >"$dest/delivery/openapi.yaml"
  install -m755 services/communication/apprise/mcp/start.sh "$dest/delivery/start.sh"
fi
./services/workspace/coder/scripts/harnesses.sh "$dest"
if jq -e .rtk "$dest/profile.json" >/dev/null;then services/tools/rtk/install.sh "$3" "$dest";fi
