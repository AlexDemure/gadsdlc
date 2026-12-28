#!/bin/sh
set -eu
cd /home/node/.agents/delivery
read -r _ host _ login _ password < /run/secrets/notify.netrc
test "$host" = agent-delivery
API_HEADERS="Authorization:Basic $(printf '%s:%s' "$login" "$password" | base64 -w0)"
export API_HEADERS
unset password
exec node node_modules/@ivotoby/openapi-mcp-server/dist/cli.js \
  --transport stdio --api-base-url http://agent-delivery:8000 --openapi-spec openapi.yaml
