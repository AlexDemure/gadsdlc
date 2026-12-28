#!/usr/bin/env bash
set -euo pipefail
umask 077
trap 'echo "error at $LINENO" >&2' ERR
cd "$(dirname "$(realpath "$0")")/../.."
source .site/local.env
cookie=$(mktemp)
trap 'unlink "$cookie"' EXIT
wiki(){
  local path=$1
  shift
  curl -fsS --noproxy '*' -H 'Content-Type: application/json' -H 'Origin: http://wiki.gad.localhost:59083' -H 'Host: wiki.gad.localhost:59083' -b "$cookie" -c "$cookie" "http://127.0.0.1:59083/_api/$path" "$@"
}
for i in {1..120};do
  if site=$(wiki bootstrap 2>/dev/null|jq -er .site.id);then break;fi
  sleep 2
done
id=$(wiki "sites/$site/auth/strategies" |jq -er '.[]|select(.activeStrategy.strategy.key=="local")|.id')
jq -nc --arg i "$id" --arg u "$WIKI_ADMIN_EMAIL" --arg p "$WIKI_ADMIN_PASSWORD" '{strategyId:$i,username:$u,password:$p}'|wiki "sites/$site/auth/login" -X PUT -d @-|jq -e .authenticated >/dev/null
oidc=$(wiki authentication/strategies|jq -r '.[]|select(.module=="oidc" and .displayName=="Authentik")|.id')
if [[ -z $oidc ]];then
  users=$(wiki groups|jq -er '.[]|select(.name=="Users")|.id')
  oidc=$(jq -nc --arg s "$WIKI_OIDC_SECRET" --arg u "$users" --arg origin "$AUTHENTIK_URL" '{module:"oidc",displayName:"Authentik",isEnabled:true,registration:true,autoEnrollGroups:[$u],config:{issuer:($origin+"/application/o/wiki/"),clientId:"wiki",clientSecret:$s,useDiscovery:true,allowInsecureHttp:true}}' |wiki authentication/strategies -d @-|jq -er .id)
fi
printf '%s\n' "$oidc" >.site/wiki-oidc
jq -nc --arg i "$id" --arg o "$oidc" '{authStrategies:[{id:$o,order:0,isVisible:true},{id:$i,order:1,isVisible:false}]}'|wiki "sites/$site" -X PUT -d @- |jq -e .ok >/dev/null
# Populate only a missing landing page. Keep existing project documentation intact.
status=$(wiki "sites/$site/pages/include?path=home" --no-fail -o /dev/null -w '%{http_code}')
case "$status" in
  200) ;;
  404)
    wiki "sites/$site/pages" -d '{"path":"home","title":"Workspace","editor":"markdown","content":"# Workspace\n\nДокументация проектов","render":"<h1>Workspace</h1><p>Документация проектов</p>","publishState":"published"}' >/dev/null ;;
  *) echo "Wiki home HTTP $status" >&2; exit 1 ;;
esac
