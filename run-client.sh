#!/usr/bin/env bash
set -e
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
echo "==================================================="
echo "  STARTING ONLINE EXAM PYTHON GUI CLIENT"
echo "==================================================="

cd "$SCRIPT_DIR"
if [ -x "$SCRIPT_DIR/.venv/bin/python" ]; then
    exec "$SCRIPT_DIR/.venv/bin/python" run_client.py
elif command -v python3 >/dev/null 2>&1; then
    exec python3 run_client.py
elif command -v python >/dev/null 2>&1; then
    exec python run_client.py
else
    echo "[ERROR] Python 3 not found."
    exit 1
fi
