#!/usr/bin/env bash
# HealSense v7.3 - launcher for Linux / macOS / WSL2.
set -euo pipefail
cd "$(dirname "$0")"

for cand in python3 python; do
    if command -v "$cand" >/dev/null 2>&1; then
        if "$cand" -c 'import sys; sys.exit(0 if sys.version_info >= (3, 9) else 1)' 2>/dev/null; then
            exec "$cand" run_local.py "$@"
        fi
    fi
done

echo "No Python 3.9+ found. Install it first:"
echo "  Debian/Ubuntu: sudo apt install python3 python3-venv python3-pip"
echo "  macOS:         brew install python@3.12"
exit 1
