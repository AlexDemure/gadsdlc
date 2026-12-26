#!/usr/bin/env bash
set -euo pipefail
umask 077
mkdir -p .site/portal
{
  sed '/<!--DIRECTORY-->/,$d' webserver/home.html
  echo '<h2>Сервисы команды</h2><section>'
  jq -er '.[] | select(.[3]|test("^[a-z]+$")) |
    "<article><div><b>\(.[0]|@html)</b><h3>\(.[1]|@html)</h3></div><p>\(.[2]|@html)</p><a href=\"http://\(.[3]).gad.localhost:\(.[4]|tonumber)/\" target=\"_blank\" rel=\"noopener\">Открыть \(.[0]|@html)<span>↗</span></a></article>"' webserver/configuration/links.json
  echo '</section>'
  sed '1,/<!--DIRECTORY-->/d' webserver/home.html
} > .site/portal/index.tmp
mv .site/portal/index.tmp .site/portal/index.html
