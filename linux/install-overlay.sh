#!/usr/bin/env bash
set -euo pipefail

if [[ $EUID -eq 0 ]]; then
  echo "No usar sudo para esto: corre como tu usuario normal (./install-overlay.sh [target])"
  exit 1
fi

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(dirname "$SCRIPT_DIR")"
INSTALL_DIR="$HOME/.local/share/pingUP"
TARGET="${1:-8.8.8.8}"

mkdir -p "$INSTALL_DIR" "$HOME/.config/systemd/user"
cp "$REPO_ROOT/common/ping_overlay.py" "$INSTALL_DIR/ping_overlay.py"

sed \
  -e "s#__TARGET__#${TARGET}#g" \
  -e "s#__SCRIPT__#${INSTALL_DIR}/ping_overlay.py#g" \
  "$SCRIPT_DIR/pingup-overlay.service.template" > "$HOME/.config/systemd/user/pingup-overlay.service"

systemctl --user daemon-reload
systemctl --user enable --now pingup-overlay.service

echo "Overlay instalado (target=${TARGET})."
echo "Ver estado: systemctl --user status pingup-overlay.service"
echo "Desinstalar: systemctl --user disable --now pingup-overlay.service && rm -rf $INSTALL_DIR $HOME/.config/systemd/user/pingup-overlay.service"
