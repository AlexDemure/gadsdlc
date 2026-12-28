#!/usr/bin/env bash
set -euo pipefail
umask 077
cfg=configuration/corporate.json
jq -e --slurpfile people configuration/users.json '
  (.enabled|type=="boolean") and (if .enabled then
  (.gateway|test("^[A-Za-z0-9][A-Za-z0-9.-]*(:[0-9]+)?$")) and
  (.domain|test("^[A-Za-z0-9][A-Za-z0-9.-]+$")) and
  (.authGroup|type=="string") and (.name|type=="string" and length>0) and
  all(.exchangeUrl,.mailUrl,.calendarUrl;test("^https://[a-zA-Z0-9.-]+(:[0-9]+)?/[^[:space:]]*$")) and
  (.users|type=="array" and length>0 and length==(unique|length) and .-($people[0]|map(.login))==[])
  else true end)' "$cfg" >/dev/null
[[ $1 != check ]] || exit 0
project=$COMPOSE_PROJECT_NAME
mkdir -p .site/vpn .site/routes
routes=.site/routes/corporate
declare -A wanted=()
if [[ $1 == prepare ]];then
  : >"$routes.tmp"
elif [[ $1 == start ]] && jq -e .enabled "$cfg" >/dev/null;then
  docker build -qt "$project-vpn:local" services/identity/vpn
fi
while read -r user;do
  name=$project-vpn-$user
  wanted[$name]=1
  dir=$PWD/.site/vpn/$user
  if [[ $1 == prepare ]];then
    mkdir -p "$dir"
    for key in proxy control;do
      [[ -s $dir/$key ]] || openssl rand -hex 24 >"$dir/$key"
    done
    jq 'del(.users)' "$cfg" >"$dir/profile.json"
    printf 'proxy = "socks5h://%s:1080"\nproxy-user = "tunnel:%s"\n' "$name" "$(<"$dir/proxy")" >"$dir/vpn.curl"
    cat >>"$routes.tmp" <<ROUTE
@vpn_$user {
  path /api/corporate
  header X-Authentik-Username $user
}
reverse_proxy @vpn_$user $name:8088 {
  header_up -Cookie
  header_up -Authorization
  header_up X-Portal $(<"$dir/control")
}
ROUTE
    continue
  fi
  stamp=$( { sha256sum "$dir"/{control,proxy,profile.json} webserver/vpn.py; docker image inspect "$project-vpn:local" -f '{{.Id}}'; } | sha256sum | cut -d' ' -f1)
  if docker inspect "$name" >/dev/null 2>&1;then
    [[ $(docker inspect "$name" -f '{{index .Config.Labels "gad.vpn"}}') == "$project" ]]
    if [[ $(docker inspect "$name" -f '{{index .Config.Labels "gad.revision"}}') == "$stamp" ]];then
      docker start "$name" >/dev/null
      continue
    fi
    docker rm -f "$name" >/dev/null
  fi
  docker run -d --name "$name" --label "gad.vpn=$project" --label "gad.revision=$stamp" \
    --network "${project}_entry" --cap-add NET_ADMIN --device /dev/net/tun --security-opt no-new-privileges \
    -v "$dir:/config:ro" -v "$PWD/webserver/vpn.py:/vpn/portal.py:ro" -v "$name-state:/state" "$project-vpn:local" >/dev/null
done < <(jq -r --slurpfile people configuration/users.json 'select(.enabled)|.users[] as $id|$people[0][]|select(.active and .login==$id)|.login' "$cfg")
if [[ $1 == prepare ]];then
  echo 'respond /api/corporate 404' >>"$routes.tmp"
  mv "$routes.tmp" "$routes"
else
  while read -r name;do
    if [[ -n $name && ! -v wanted[$name] ]];then docker rm -f "$name" >/dev/null;fi
  done < <(docker ps -a --filter "label=gad.vpn=$project" --format '{{.Names}}')
fi
