#!/usr/bin/env bash
set -euo pipefail
unset GOVC_INSECURE
exec python3 "$(dirname "$0")/provision-windows.py"
