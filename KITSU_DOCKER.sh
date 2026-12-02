#!/usr/bin/env bash
set -e
DOCK_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
exec python3 "$DOCK_DIR/main.py" "$@"
