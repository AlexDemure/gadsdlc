#!/bin/sh
# GitLab sends event JSON on stdin. Persist only the numeric project ID.
set -eu
id=$(/opt/gitlab/embedded/bin/ruby -rjson -e '
  event = JSON.parse(STDIN.read.force_encoding("UTF-8"))
  case event["event_name"]
  when "push", "project_create", "project_rename", "project_transfer", "project_destroy", "project_update", "project_archive", "project_unarchive"
    puts event["project_id"] || event.dig("project","id")
  end')
case "$id" in ''|*[!0-9]*) exit 0;; esac
touch "/var/opt/gitlab/workspace-events/$id"
