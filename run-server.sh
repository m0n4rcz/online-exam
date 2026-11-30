#!/usr/bin/env bash
set -e
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
echo "==================================================="
echo "  STARTING HUST ONLINE EXAM SERVER"
echo "==================================================="

cd "$SCRIPT_DIR/server_c"
make

echo "Starting C Server on Port 8888..."
./server 8888 ../exam_system.db
