#!/usr/bin/env bash
# BioSpatial OS — environment setup.
#
# BioSpatial OS - environment setup (Linux / macOS / WSL).
# Uses Python 3.12 (the version verified in README; supported range is 3.10+).
# Installs requirements-sim.txt, which includes PyBullet.
#
# Run this yourself (it needs network access to PyPI):
#     bash scripts/setup.sh
#     source .venv/bin/activate
set -euo pipefail

cd "$(dirname "$0")/.."

PY=python3.12
if ! command -v "$PY" >/dev/null 2>&1; then
  echo "python3.12 not found. Install it or edit PY in this script." >&2
  exit 1
fi

echo "Creating venv with $($PY --version) ..."
"$PY" -m venv .venv
# shellcheck disable=SC1091
source .venv/bin/activate

python -m pip install --upgrade pip
python -m pip install -r requirements-sim.txt

echo
echo "Done. Activate with:  source .venv/bin/activate"
echo "Run tests with:       pytest -q"
echo "Run the demo with:    python -m biospatial_os.app.run_demo --headless --record demo.mp4"
