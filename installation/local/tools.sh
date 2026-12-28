#!/usr/bin/env bash
set -euo pipefail
umask 077
mkdir -p .site/{cliproxy,panel,access}
if ! grep -q '^DRAW_POSTGRES_PASSWORD=' .site/local.env; then
  printf 'DRAW_POSTGRES_PASSWORD=%s\nDRAW_BETTER_AUTH_SECRET=%s\n' "$(openssl rand -hex 32)" "$(openssl rand -hex 32)" >>.site/local.env
fi
for key in HUB_DB_PASSWORD TERMIX_OIDC_SECRET DRAW_OIDC_SECRET HUB_OIDC_SECRET;do
  if ! grep -q "^$key=" .site/local.env;then printf "%s=%s\n" "$key" "$(openssl rand -hex 32)" >>.site/local.env;fi
done
source .site/local.env
for key in cliproxy model; do
  if [[ ! -s .site/$key.password ]];then
    [[ ! -e .site/cliproxy/config.yaml ]] || { echo "Restore .site/$key.password" >&2; exit 1; }
    openssl rand -hex 32 >".site/$key.password"
  fi
done
if [[ ! -e .site/cliproxy/config.yaml ]];then
  cat > .site/cliproxy/config.yaml <<CONFIG
config-version: 8
server:
  host: ""
  port: 8317
management:
  allow-remote: true
  secret-key: "$(<.site/cliproxy.password)"
  disable-auto-update-panel: true
access:
  api-keys:
    - "$(<.site/model.password)"
oauth:
  auth-dir: /state/auth
CONFIG
fi
panel=.site/panel/management.html
digest=63930daf9177d0796772922d5192db6db75cada7b6415b529a4a21c0fb5e675a
if ! echo "$digest  $panel" | sha256sum -c --status 2>/dev/null;then
  curl -fsSL --retry 3 --max-time 120 'https://github.com/router-for-me/Cli-Proxy-API-Management-Center/releases/download/v1.29.9/management.html' -o "$panel.tmp"
  echo "$digest  $panel.tmp" | sha256sum -c --status
  mv "$panel.tmp" "$panel"
fi
cp .site/cliproxy.password .site/access/cliproxy
operator=$(jq -er '.operator|select(test("^[a-z][a-z0-9_]{0,30}$"))' configuration/access.json)
jq -e --arg login "$operator" 'any(.[];.active and .login==$login)' configuration/users.json >/dev/null
printf 'GAD_OPERATOR=%s\nAPPRISE_AUTH=%s\n' "$operator" "$(printf 'local:%s' "$(<.site/apprise.password)" | openssl base64 -A)" >.site/gateway.env
