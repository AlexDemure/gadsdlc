#!/usr/bin/env bash
set -euo pipefail
umask 077
file=configuration/models.json
config=.site/cliproxy/config.yaml
jq -e '(.models|type=="array" and all(.[];test("^[A-Za-z0-9._:/-]+$"))) and
 ((.baseUrl==null and .models==[]) or ((.baseUrl|test("^https?://[^@[:space:]]+$")) and (.models|length>0))) and
 (.keyFile==null or (.keyFile|test("^[a-z][a-z0-9-]*$")))' "$file" >/dev/null
if jq -e '.baseUrl!=null' "$file" >/dev/null;then
  key=$(jq -r '.keyFile // empty' "$file")
  if [[ -n $key ]];then
    [[ -s .site/providers/$key ]] || { echo "Missing .site/providers/$key" >&2;exit 1; }
    secret=.site/providers/$key
  else
    secret=/dev/null
  fi
  jq -c --rawfile key "$secret" '{"openai-compatibility":[{name:"workspace","base-url":.baseUrl,keys:[{"api-key":(if $key=="" then "local" else ($key|rtrimstr("\n")) end)}],models:[.models[]|{name:.}]}]}' "$file" >.site/provider-settings
else
  echo '{}' >.site/provider-settings
fi
if [[ -f .site/provider-managed || $(<.site/provider-settings) != '{}' ]]; then
  if grep -q '^api-keys:' "$config" && [[ ! -f .site/provider-managed ]];then
    echo 'Existing API providers in CLIProxyAPI. Preserve them before switching to configuration/models.json.' >&2
    exit 1
  fi
  touch .site/provider-managed
  awk '/^api-keys:/{skip=1;next} /^[^[:space:]#]/{skip=0} !skip' "$config" >"$config.next"
  if [[ $(<.site/provider-settings) != '{}' ]];then
    printf '\napi-keys: %s\n' "$(<.site/provider-settings)" >>"$config.next"
  fi
  if ! cmp -s "$config" "$config.next";then mv "$config.next" "$config";else unlink "$config.next";fi
fi
