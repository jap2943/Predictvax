#!/usr/bin/env bash
# macOS/Linux one-click launcher for PredictVax
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$HERE"

if ! command -v python3 >/dev/null 2>&1; then
  echo "Python3 not found. Please install Python 3.9+ and try again."
  exit 1
fi

exec python3 "$HERE/launch_predictvax.py"
