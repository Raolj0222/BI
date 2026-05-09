#!/usr/bin/env bash
set -euo pipefail

SERVICE_NAME="visual-dashboard"

if [[ "${EUID}" -ne 0 ]]; then
  echo "[ERROR] Please run this script with sudo."
  exit 1
fi

systemctl stop "${SERVICE_NAME}"
systemctl --no-pager --full status "${SERVICE_NAME}" || true
