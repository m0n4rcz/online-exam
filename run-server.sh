#!/usr/bin/env bash
set -e
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
echo "==================================================="
echo "  STARTING HUST ONLINE EXAM SERVER"
echo "==================================================="

cd "$SCRIPT_DIR/server_c"
make

PORT="${1:-8888}"
DB_PATH="${2:-../exam_system.db}"
echo "Starting C Server on Port $PORT..."
exec ./server "$PORT" "$DB_PATH"
