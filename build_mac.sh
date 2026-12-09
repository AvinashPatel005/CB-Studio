#!/bin/bash
# Builds dist/CB Studio.app.
# Usage: ./build_mac.sh            (uses python3 from PATH)
#        PYTHON=/usr/local/bin/python3.13 ./build_mac.sh
set -euo pipefail
cd "$(dirname "$0")"

PYTHON="${PYTHON:-python3}"
if ! "$PYTHON" -c "import sys; sys.exit(sys.version_info < (3, 10))" 2>/dev/null; then
    echo "error: $PYTHON is missing or older than 3.10" >&2
    exit 1
fi

[ -d .venv ] || "$PYTHON" -m venv .venv
.venv/bin/pip install -q -r requirements.txt pyinstaller
mkdir -p build
clang -O2 -o build/gk16-remap-agent app/remap_agent.c
.venv/bin/pyinstaller --noconfirm --clean --windowed \
    --name "CB Studio" \
    --icon docs/icon.icns \
    --osx-bundle-identifier io.github.cbstudio \
    --paths app --hidden-import hid \
    --add-binary build/gk16-remap-agent:. \
    --add-data app/ui:ui \
    app/app.py

echo
echo "Built: dist/CB Studio.app  (drag it into /Applications)"
