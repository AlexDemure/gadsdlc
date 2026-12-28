#!/usr/bin/env bash
set -euo pipefail
login=$1
profile=$2
[[ -d $profile && -f $profile/instructions.md ]]
if ! jq -e --arg login "$login" '.users|index($login)!=null' services/tools/rtk/users.json >/dev/null;then
  rm -f "$profile/rtk" "$profile/rtk-oss"
  exit 0
fi
cache=$PWD/.site/rtk
mkdir -p "$cache"
binary=$cache/rtk-1.4.0
checksum=faf20ef02acf73d62a9201936423a556f02ca4735277d87bea4523dcbc76daf2
if [[ ! -s $binary ]] || ! echo "$checksum  $binary" | sha256sum --status -c - 2>/dev/null;then
  tmp=$(mktemp -d "$cache/download.XXXXXXXX")
  trap 'rm -r "$tmp"' EXIT
  (
    cd "$tmp"
    curl -fsSL --retry 2 -o rtk.tgz https://github.com/rtk-ai/rtk/releases/download/v1.4.0/rtk-oss-x86_64-unknown-linux-musl.tar.gz
    echo '73a40ba6c7a1c4d2dc92f59976dfb043203e52d714d20efc906297a254a7a838  rtk.tgz' | sha256sum -c -
    tar xzf rtk.tgz rtk
    echo "$checksum  rtk" | sha256sum -c -
    mv rtk "$binary"
  )
fi
install -m755 "$binary" "$profile/rtk-oss.next"
mv -f "$profile/rtk-oss.next" "$profile/rtk-oss"
# RTK 1.4 touches a literal :memory: file in the current repository.
cat >"$profile/rtk.next" <<'LAUNCH'
#!/bin/sh
set -eu
umask 077
state=$(mktemp -d /tmp/workspace-rtk.XXXXXXXX)
trap 'rm -rf -- "$state"' EXIT
export RTK_DB_PATH="$state/history.db" RTK_RECALL_DB="$state/recall.db" RTK_TELEMETRY_DISABLED=1
"$(dirname "$0")/rtk-oss" "$@"
LAUNCH
chmod 755 "$profile/rtk.next"
mv -f "$profile/rtk.next" "$profile/rtk"
cat >>"$profile/instructions.md" <<'GUIDE'

## Обзор крупных изменений

Для первичной ориентации в большом diff используй `/home/node/.agents/rtk git diff BASE HEAD`. Подставь проверенные ревизии. Если RTK недоступен, используй Git. Для коротких списков достаточно `git log --oneline` и `git diff --stat`.

RTK сокращает вывод и может пропустить важные строки. Перед правкой прочитай исходники. При ревью и приёмке сверь полный diff без RTK по всем файлам проверяемого SHA. Для проверок, подсчётов, машинного разбора и любых записей используй штатные команды без RTK.
GUIDE
