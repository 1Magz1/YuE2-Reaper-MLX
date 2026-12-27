#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")"
status=0
/usr/bin/python3 maintenance.py clean "$@" || status=$?
if [[ $# -eq 0 ]]; then read -r -p "Press Enter to close... " _ || true; fi
exit "$status"
