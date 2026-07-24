#!/usr/bin/env bash
set -euo pipefail

if [[ $EUID -ne 0 ]]; then
  echo "Correr con sudo: sudo ./install.sh [interfaz] [delay_ms] [jitter_ms]"
  echo "Si omitis la interfaz, se pregunta interactivamente."
  exit 1
fi

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
INSTALL_DIR="/opt/pingUP"
IFACE="${1:-}"
DELAY_MS="${2:-150ms}"
JITTER_MS="${3:-50ms}"

if [[ -z "$IFACE" ]]; then
  mapfile -t IFACES < <(ip -br link show | awk '{print $1}' | grep -v '^lo$')
  if [[ ${#IFACES[@]} -eq 0 ]]; then
    echo "No se encontraron interfaces de red."
    exit 1
  fi
  echo "Interfaces disponibles:"
  for i in "${!IFACES[@]}"; do
    printf "  %d) %s\n" "$((i + 1))" "${IFACES[$i]}"
  done
  read -rp "Elegi interfaz (numero): " choice
  idx=$((choice - 1))
  if [[ -z "${IFACES[$idx]:-}" ]]; then
    echo "Opcion invalida."
    exit 1
  fi
  IFACE="${IFACES[$idx]}"
fi

echo "Instalando pingUP en ${INSTALL_DIR} (interfaz=${IFACE}, delay=${DELAY_MS}, jitter=${JITTER_MS})"

mkdir -p "$INSTALL_DIR"
cp "$SCRIPT_DIR/key_ping.py" "$INSTALL_DIR/key_ping.py"

if [[ ! -d "$INSTALL_DIR/.venv" ]]; then
  python3 -m venv "$INSTALL_DIR/.venv"
fi
"$INSTALL_DIR/.venv/bin/pip" install -q evdev

sed \
  -e "s#__IFACE__#${IFACE}#g" \
  -e "s#__DELAY_MS__#${DELAY_MS}#g" \
  -e "s#__JITTER_MS__#${JITTER_MS}#g" \
  -e "s#__VENV__#${INSTALL_DIR}/.venv#g" \
  -e "s#__SCRIPT__#${INSTALL_DIR}/key_ping.py#g" \
  "$SCRIPT_DIR/key-ping.service.template" > /etc/systemd/system/key-ping.service

systemctl daemon-reload
systemctl enable --now key-ping.service

echo "Listo. Ver estado: systemctl status key-ping.service"
echo "Ver logs: journalctl -u key-ping.service -f"
