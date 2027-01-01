#!/usr/bin/env bash
set -euo pipefail
shopt -s globstar nullglob
umask 077
cd "$(dirname "$(realpath "$0")")/../../../.."
private=.site/notify
mkdir -p "$private"
service=services/communication/apprise
dest=$private/agents
compose=(docker compose --project-directory . -p "${COMPOSE_PROJECT_NAME:-gadsdlc}-notify" -f "$service/delivery.yaml")
"${compose[@]}" config --quiet
declare -A routes=() chats=()
source installation/factories.sh
for file in .site/modes/*/configuration/routes/*/notifications.json;do
  route=$(jq -er '.route|select(test("^[a-z][a-z0-9-]*$"))' "$file")
  [[ ! -v routes[$route] ]]
  if jq -e 'has("recipient") and .recipient==null' "$file" >/dev/null;then
    routes[$route]=''
    continue
  fi
  recipient=$(jq -er '.recipient|select(test("^[a-z][a-z0-9-]*$"))' "$file")
  [[ $recipient != agents && $recipient != mcp ]]
  chat=$(jq -er '.chatId|select(test("^-100[0-9]+$"))' "$file")
  [[ $(<"$private/$recipient") =~ ^[0-9]+:[A-Za-z0-9_-]+$ ]]
  routes[$route]=$recipient
  chats[$route]=$chat
done
[[ ${1:-} != --check ]] || exit 0
if [[ -z ${chats[*]:-} && ! -d $dest/auth ]]; then exit 0; fi
install -d -m700 "$dest/config" "$dest/auth" "$dest/auth/notify"
: >"$dest/topics.next"
for route in "${!routes[@]}";do
  cred=$dest/$route.netrc
  if [[ ! -s $cred ]];then
    printf 'machine agent-delivery login %s password %s\n' "$route" "$(openssl rand -hex 32)" >"$cred"
  fi
  chmod 400 "$cred"
  [[ -n ${routes[$route]} ]] || continue
  bot=$(<"$private/${routes[$route]}")
  chat=${chats[$route]}
  for kind in tasks open close;do
    key=$route-$kind
    if [[ $kind == tasks ]];then
      config=$(<"$service/configuration/tasks.yml.example")
      config=${config%tag:*}tag:\ $key
    else
      config=$(<"$service/configuration/topic.conf.example")
      config=${config//ROUTE/$route}
      config=${config//ACTION/$kind}
      if [[ $kind == open ]];then
        config=${config//METHOD/createForumTopic}
        config=${config//ARGUMENT/name=[a-zA-Z0-9._~%+,:-]+}
      else
        config=${config//METHOD/closeForumTopic}
        config=${config//ARGUMENT/message_thread_id=[1-9][0-9]*}
      fi
    fi
    config=${config//BOT_TOKEN/$bot}
    config=${config//CHAT_ID/$chat}
    if [[ $kind == tasks ]];then
      printf '%s\n' "$config" > "$dest/$key.tmp"
      mv "$dest/$key.tmp" "$dest/config/$key.yml"
    else
      printf '%s\n' "$config" >>"$dest/topics.next"
    fi
    auth=$dest/auth/notify/$key
    salt=
    if [[ -s $auth ]]; then salt=$(cut -d'$' -f3 "$auth"); fi
    if [[ ! $salt =~ ^[./A-Za-z0-9]{8}$ ]]; then salt=$(openssl rand -hex 4); fi
    printf '%s:%s\n' "$route" "$(awk '{print $6}' "$cred"|openssl passwd -apr1 -salt "$salt" -stdin)" > "$dest/$key.auth"
    mv "$dest/$key.auth" "$dest/auth/notify/$key"
  done
done
for file in "$dest/auth/notify/"*;do
  key=${file##*/}
  if [[ -z ${routes[${key%-*}]:-} || $key == *-bulletin ]];then
    unlink "$file"
    if [[ -f $dest/config/$key.yml ]];then unlink "$dest/config/$key.yml";fi
  fi
done
mv "$dest/topics.next" "$dest/auth/topics.conf"
if [[ -z ${chats[*]:-} ]];then "${compose[@]}" stop;exit 0;fi
./services/communication/apprise/scripts/mcp.sh
export DELIVERY_REVISION
DELIVERY_REVISION=$(sha256sum "$service/configuration/"{agent.conf,delivery.conf,card.json} \
  "$dest/auth/topics.conf" "$dest/auth/notify/"* "$dest/config/"*.yml | sha256sum | cut -d' ' -f1)
"${compose[@]}" up -d --wait --wait-timeout 75
