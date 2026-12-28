#!/bin/sh
set -eu
/usr/share/vpnc-scripts/vpnc-script
case "$reason" in
    connect|reconnect) touch /tmp/connected ;;
    disconnect) rm -f /tmp/connected ;;
esac
