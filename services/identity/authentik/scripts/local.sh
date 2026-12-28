#!/usr/bin/env bash
set -euo pipefail
umask 077
cd "$(dirname "$(realpath "$0")")/../../../.."
source .site/local.env
export DOMAIN=gad.localhost NO_PROXY=127.0.0.1,localhost
ak(){
  local path=$1
  shift
  curl -fsS --max-time 30 --config <(printf 'header = "Authorization: Bearer %s"\n' "$AUTHENTIK_BOOTSTRAP_TOKEN") "http://127.0.0.1:59000/api/v3/$path" "$@"
}
for i in {1..120};do
  if ak "flows/instances/?page_size=100" >.site/flows.json 2>/dev/null \
    && auth=$(jq -er '.results[]|select(.slug=="default-provider-authorization-implicit-consent")|.pk' .site/flows.json) \
    && inv=$(jq -er '.results[]|select(.slug=="default-provider-invalidation-flow")|.pk' .site/flows.json) \
    && cert=$(ak crypto/certificatekeypairs/ |jq -er '.results[]|select(.name=="authentik Self-signed Certificate")|.pk') \
    && scopes=$(ak "propertymappings/provider/scope/?page_size=100"|jq -ec '[.results[]|select(.scope_name=="openid" or .scope_name=="profile" or .scope_name=="email")|.pk]|select(length==3)') \
    && admin=$(ak "core/users/?username=akadmin" |jq -er '.results[]|select(.username=="akadmin")|.pk');then break;fi
  if [[ $i == 120 ]];then echo "Authentik не подготовил настройки OIDC" >&2;exit 1;fi
  sleep 3
done
provider(){
  local name=$1 secret=$2 callback=$3 id
  id=$(ak "providers/oauth2/?name=$name"|jq -r --arg n "$name" '.results[]|select(.name==$n)|.pk')
  if [[ -z $id ]];then
    id=$(jq -nc --arg name "$name" --arg s "$secret" --arg url "$callback" --arg c "$cert" --arg a "$auth" --arg i "$inv" --argjson scopes "$scopes" '{name:$name,client_id:$name,client_secret:$s,client_type:"confidential",authorization_flow:$a,invalidation_flow:$i,signing_key:$c,property_mappings:$scopes,redirect_uris:[{matching_mode:"strict",url:$url}]}' | ak providers/oauth2/ -H 'Content-Type: application/json' -d @- |jq -er .pk)
  fi
  if ! ak "core/applications/$name/" >/dev/null 2>&1;then
    jq -nc --arg n "$name" --argjson id "$id" '{name:$n,slug:$n,provider:$id,policy_engine_mode:"any"}' |ak core/applications/ -H "Content-Type: application/json" -d @- >/dev/null
  fi
}
provider gitlab "$GITLAB_OMNIAUTH_CLIENT_SECRET" "$GITLAB_URL/users/auth/openid_connect/callback"
provider coder "$CODER_OIDC_SECRET" "$CODER_ACCESS_URL/api/v2/users/oidc/callback"
provider happier "$HAPPIER_OIDC_SECRET" "http://happier.gad.localhost:59082/v1/oauth/authentik/callback"
provider kaneo "$KANEO_OIDC_CLIENT_SECRET" "$KANEO_URL/api/auth/oauth2/callback/custom"
provider seafile "$SEAFILE_OIDC_CLIENT_SECRET" "$SEAFILE_URL/oauth/callback/"
if [[ -s .site/wiki-oidc ]];then provider wiki "$WIKI_OIDC_SECRET" "http://wiki.gad.localhost:59083/_api/auth/$(<.site/wiki-oidc)/callback";fi
provider termix "$TERMIX_OIDC_SECRET" "http://termix.gad.localhost:59090/plugin-api/sso/callback"
provider draw "$DRAW_OIDC_SECRET" "http://draw.gad.localhost:59091/api/auth/callback/oidc"
provider hub "$HUB_OIDC_SECRET" "http://hub.gad.localhost:59086/api/auth/better/callback/oidc"
source services/identity/authentik/scripts/gateway.sh
./services/identity/authentik/scripts/apply.sh --local
