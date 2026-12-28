# Sourced after creating OIDC applications. Only browser-facing origins use the outpost.
outpost=$(ak outposts/instances/ | jq -ec '.results[]|select(.managed=="goauthentik.io/outposts/embedded")')
ids=$(jq -c .providers <<<"$outpost")
for pair in workspace:59089 apprise:59087 cliproxy:59088; do
  name=${pair%:*}
  url=http://$name.gad.localhost:${pair#*:}
  id=$(ak "providers/proxy/?name=$name" | jq -r --arg n "$name" '.results[]|select(.name==$n)|.pk')
  if [[ -z $id ]];then
    id=$(jq -nc --arg name "$name" --arg url "$url" --arg a "$auth" --arg i "$inv" \
      '{name:$name,mode:"forward_single",external_host:$url,authorization_flow:$a,invalidation_flow:$i}' |
      ak providers/proxy/ -H 'Content-Type: application/json' -d @- |jq -er .pk)
  fi
  ak "providers/proxy/$id/" | jq -e --arg url "$url" '.external_host==$url and .mode=="forward_single"' >/dev/null
  if ! ak "core/applications/$name/" >/dev/null 2>&1;then
    jq -nc --arg n "$name" --arg u "$url" --argjson id "$id" '{name:$n,slug:$n,provider:$id,policy_engine_mode:"any",meta_launch_url:$u}' |
      ak core/applications/ -H 'Content-Type: application/json' -d @- >/dev/null
  fi
  ids=$(jq -c --argjson id "$id" '.+[$id]|unique' <<<"$ids")
done
jq -c --arg issuer "$AUTHENTIK_URL" --argjson ids "$ids" \
  '{providers:$ids,config:(.config+{authentik_host:$issuer,authentik_host_browser:$issuer})}' <<<"$outpost" |
  ak "outposts/instances/$(jq -r .pk <<<"$outpost")/" -X PATCH -H 'Content-Type: application/json' -d @- >/dev/null
