#!/usr/bin/env bash
set -euo pipefail

if [[ $EUID -ne 0 ]]; then
  echo "Correr con sudo: sudo ./uninstall.sh"
  exit 1
fi

systemctl disable --now key-ping.service 2>/dev/null || true
rm -f /etc/systemd/system/key-ping.service
systemctl daemon-reload
rm -rf /opt/pingUP

echo "pingUP desinstalado."
