#!/usr/bin/env bash
set -euo pipefail
umask 077
mkdir -p .site/portal
mkdir -p .site/portal/videos
cp webserver/videos/* .site/portal/videos/
jq -e 'length>0 and all(.[]; (.[3]|test("^[a-z]+$")) and (.[4]|type=="number") and (.[5]|test("^/[^ ]*$")) and (.[6]==null or .[6]=="operator"))' webserver/configuration/links.json >/dev/null
wiki_id=$(cat .site/wiki-oidc 2>/dev/null || true)
jq --arg id "$wiki_id" 'map(if .[3]=="wiki" and ($id|length)>0 then .[5]="/_api/auth/"+$id+"/authorize" else . end)' webserver/configuration/links.json >.site/portal/services.tmp
mv .site/portal/services.tmp .site/portal/services.json
cp webserver/configuration/icons.json .site/portal/icons.json
cp webserver/configuration/lessons.json .site/portal/lessons.json
awk '/@CARDS_STYLE@/{while((getline line < "webserver/cards.css")>0)print line;next} /@CARDS_JS@/{while((getline line < "webserver/cards.js")>0)print line;next} {print}' webserver/home.html >.site/portal/index.tmp
mv .site/portal/index.tmp .site/portal/index.html
