#!/usr/bin/env bash
set -euo pipefail

SERVICE_NAME="visual-dashboard"
systemctl --no-pager --full status "${SERVICE_NAME}"
