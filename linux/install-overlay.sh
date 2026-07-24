#!/usr/bin/env bash
set -euo pipefail

if [[ $EUID -eq 0 ]]; then
  echo "No usar sudo para esto: corre como tu usuario normal (./install-overlay.sh [target] [autohide_segundos])"
  exit 1
fi

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(dirname "$SCRIPT_DIR")"
INSTALL_DIR="$HOME/.local/share/pingUP"
TARGET="${1:-8.8.8.8}"
AUTOHIDE_S="${2:-10}"

mkdir -p "$INSTALL_DIR" "$HOME/.config/systemd/user"
cp "$REPO_ROOT/common/ping_overlay.py" "$INSTALL_DIR/ping_overlay.py"

if [[ ! -d "$INSTALL_DIR/.venv" ]]; then
  python3 -m venv "$INSTALL_DIR/.venv"
fi
"$INSTALL_DIR/.venv/bin/pip" install -q evdev

sed \
  -e "s#__TARGET__#${TARGET}#g" \
  -e "s#__AUTOHIDE_S__#${AUTOHIDE_S}#g" \
  -e "s#__SCRIPT__#${INSTALL_DIR}/ping_overlay.py#g" \
  -e "s#__PYTHON__#${INSTALL_DIR}/.venv/bin/python#g" \
  "$SCRIPT_DIR/pingup-overlay.service.template" > "$HOME/.config/systemd/user/pingup-overlay.service"

systemctl --user daemon-reload
systemctl --user enable --now pingup-overlay.service

echo "Overlay instalado (target=${TARGET}, autohide=${AUTOHIDE_S}s). Ctrl+Alt+O muestra/oculta."
echo "Ver estado: systemctl --user status pingup-overlay.service"
echo "Desinstalar: systemctl --user disable --now pingup-overlay.service && rm -rf $INSTALL_DIR $HOME/.config/systemd/user/pingup-overlay.service"
