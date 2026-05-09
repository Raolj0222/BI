#!/usr/bin/env bash
set -euo pipefail

SERVICE_NAME="visual-dashboard"
TARGET_SERVICE_FILE="/etc/systemd/system/${SERVICE_NAME}.service"

if [[ "${EUID}" -ne 0 ]]; then
  echo "[ERROR] Please run this script with sudo."
  exit 1
fi

systemctl stop "${SERVICE_NAME}" >/dev/null 2>&1 || true
systemctl disable "${SERVICE_NAME}" >/dev/null 2>&1 || true
rm -f "${TARGET_SERVICE_FILE}"
systemctl daemon-reload

echo "[OK] Service ${SERVICE_NAME} was removed."
