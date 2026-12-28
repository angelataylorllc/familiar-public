#!/bin/bash
cd "$(dirname "$0")"
if ! command -v python3 >/dev/null 2>&1; then
  echo "Familiar needs Python 3. Install it from https://www.python.org/downloads/ and then open start again."
  read -r _
  exit 1
fi
python3 start.py
status=$?
if [ "$status" -ne 0 ]; then
  read -r _
fi
exit "$status"
