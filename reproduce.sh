#!/usr/bin/env bash
set -e

# ==============================================================================
# ForgeAI Fresh Machine Reproduction Entrypoint
# ==============================================================================

PROJECT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$PROJECT_DIR"

echo "=============================================================================="
echo "  FORGEAI — COMPLETE REPRODUCTION & VERIFICATION SUITE"
echo "=============================================================================="

# Select Python binary
if [ -f ".venv/bin/python" ]; then
    PYTHON=".venv/bin/python"
elif [ -n "$VIRTUAL_ENV" ]; then
    PYTHON="python"
else
    echo "[*] Creating fresh virtualenv in .venv..."
    python3 -m venv .venv
    PYTHON=".venv/bin/python"
    $PYTHON -m pip install --upgrade pip
    $PYTHON -m pip install -r requirements.txt
fi

# Execute cross-platform reproduction verification script
$PYTHON scripts/verify_reproduction.py
