#!/usr/bin/env bash
set -euo pipefail
umask 077
base=http://termix.gad.localhost:59090
cookie=$(mktemp .site/termix.XXXXXX)
trap 'unlink "$cookie"' EXIT
api(){
  curl -fsS --noproxy '*' --resolve termix.gad.localhost:59090:127.0.0.1 --max-time 12 \
    -b "$cookie" -c "$cookie" -H "Origin: $base" -H 'Content-Type: application/json' "$base/$1" "${@:2}"
}
for i in {1..90};do
  if status=$(api users/registration-allowed 2>/dev/null);then break;fi
  sleep 2
done
if api users/password-login-allowed | jq -e '.allowed==false' >/dev/null;then exit 0;fi
if [[ ! -s .site/termix-init ]];then
  jq -e '.allowed' <<<"$status" >/dev/null || { echo "Existing Termix installation needs SSO setup" >&2;exit 1; }
  openssl rand -hex 32 >.site/termix-init
fi
identity(){ jq -nc --rawfile p .site/termix-init '{username:"workspace-bootstrap",password:($p|rtrimstr("\n"))}'; }
if jq -e '.allowed' <<<"$status" >/dev/null; then
  identity | api users/create -d @- >/dev/null
fi
identity | api users/login -d @- >/dev/null
api plugins/sso/state -X PATCH -d '{"enabled":true}' >/dev/null
api users/registration-allowed -X PATCH -d '{"allowed":false}' >/dev/null
api users/external-auto-provision -X PATCH -d '{"enabled":true}' >/dev/null
api users/password-login-allowed -X PATCH -d '{"allowed":false}' >/dev/null
api users/logout -X POST >/dev/null
