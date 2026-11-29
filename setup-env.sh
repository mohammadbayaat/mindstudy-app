#!/usr/bin/env bash
# ============================================================
#  MindStudy - create or update the .env file
#  Usage: ./setup-env.sh [--key AQ.Ab...] [--show]
# ============================================================
set -e
cd "$(dirname "$0")"

if ! command -v python3 >/dev/null 2>&1; then
    echo "[ERROR] python3 was not found."
    exit 1
fi

python3 setup_env.py "$@"
