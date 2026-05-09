#!/usr/bin/env bash
set -euo pipefail

SERVICE_NAME="visual-dashboard"
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_DIR="$(cd "${SCRIPT_DIR}/../.." && pwd)"
SERVICE_TEMPLATE="${SCRIPT_DIR}/visual-dashboard.service"
TARGET_SERVICE_FILE="/etc/systemd/system/${SERVICE_NAME}.service"
ENV_FILE="${PROJECT_DIR}/.env"

if [[ "${EUID}" -ne 0 ]]; then
  echo "[ERROR] Please run this script with sudo."
  exit 1
fi

if ! command -v python3 >/dev/null 2>&1; then
  echo "[ERROR] python3 was not found in PATH."
  exit 1
fi

if [[ ! -f "${SERVICE_TEMPLATE}" ]]; then
  echo "[ERROR] Service template was not found: ${SERVICE_TEMPLATE}"
  exit 1
fi

if [[ ! -f "${ENV_FILE}" && -f "${SCRIPT_DIR}/visual-dashboard.env.example" ]]; then
  cp "${SCRIPT_DIR}/visual-dashboard.env.example" "${ENV_FILE}"
  echo "[INFO] Created default environment file: ${ENV_FILE}"
fi

sed \
  -e "s|__PROJECT_DIR__|${PROJECT_DIR}|g" \
  -e "s|__PYTHON_BIN__|$(command -v python3)|g" \
  -e "s|__ENV_FILE__|${ENV_FILE}|g" \
  "${SERVICE_TEMPLATE}" > "${TARGET_SERVICE_FILE}"

systemctl daemon-reload
systemctl enable "${SERVICE_NAME}"

echo "[OK] Service ${SERVICE_NAME} is installed."
echo "Project: ${PROJECT_DIR}"
echo "Python:  $(command -v python3)"
echo "Env:     ${ENV_FILE}"
echo
echo "Start it with:"
echo "  sudo systemctl start ${SERVICE_NAME}"
