#!/usr/bin/env bash
set -euo pipefail
umask 077
cd "$(dirname "$(realpath "$0")")/../../../.."
server=${COMPOSE_PROJECT_NAME:-gadsdlc}-seafile-1
settings=/shared/seafile/conf/seahub_settings.py
for i in {1..120};do
  if docker exec "$server" test -s "$settings";then break;fi
  sleep 2
done
if ! docker exec "$server" grep -q '^ENABLE_OAUTH = True' "$settings";then
  docker exec -i "$server" sh -c 'cat >> "$1"' sh "$settings" <<'CONF'

import os
ENABLE_OAUTH = True
OAUTH_CREATE_UNKNOWN_USER = True
OAUTH_ACTIVATE_USER_AFTER_CREATION = True
OAUTH_CLIENT_ID = os.environ["SEAFILE_OIDC_CLIENT_ID"]
OAUTH_CLIENT_SECRET = os.environ["SEAFILE_OIDC_CLIENT_SECRET"]
OAUTH_REDIRECT_URL = os.environ["SEAFILE_URL"] + "/oauth/callback/"
OAUTH_PROVIDER_DOMAIN = "authentik"
OAUTH_PROVIDER = "authentik"
OAUTH_AUTHORIZATION_URL = os.environ["AUTHENTIK_URL"] + "/application/o/authorize/"
OAUTH_TOKEN_URL = os.environ["AUTHENTIK_URL"] + "/application/o/token/"
OAUTH_USER_INFO_URL = os.environ["AUTHENTIK_URL"] + "/application/o/userinfo/"
OAUTH_SCOPE = ["openid", "profile", "email"]
OAUTH_ATTRIBUTE_MAP = {
    "sub": (True, "uid"),
    "name": (False, "name"),
    "email": (False, "contact_email"),
}
CONF
  docker restart "$server" >/dev/null
fi
