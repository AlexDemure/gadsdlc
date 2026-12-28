#!/usr/bin/env bash
set -euo pipefail
profile=$1
toml=$profile/codex.toml
: >"$toml"
jq 'if .models==[] then {} else {
  provider:{workspace:{npm:"@ai-sdk/openai-compatible",name:"Workspace",
    options:{baseURL:"http://cliproxy:8317/v1",apiKey:"{file:/run/secrets/model}"},
    models:(.models|map({key:.,value:{name:.}})|from_entries)}},
  model:("workspace/"+.models[0])} end' configuration/models.json >"$profile/opencode.json"
if jq -e '.models|length>0' configuration/models.json >/dev/null;then
  cat >"$toml" <<CONFIG
model_provider = "workspace"
model = "$(jq -r '.models[0]' configuration/models.json)"
[model_providers.workspace]
name = "Workspace"
base_url = "http://cliproxy:8317/v1"
env_key = "WORKSPACE_MODEL_KEY"
wire_api = "responses"
CONFIG
fi
if [[ -s $profile/delivery/openapi.yaml ]]; then
  printf '\n[mcp_servers.apprise]\ncommand = "/home/node/.agents/delivery/start.sh"\n' >>"$toml"
  jq '.mcp.apprise={type:"local",command:["/home/node/.agents/delivery/start.sh"],enabled:true}' "$profile/opencode.json" >"$profile/tmp"
  mv "$profile/tmp" "$profile/opencode.json"
fi
