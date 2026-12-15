#!/usr/bin/env bash
# BioSpatial OS — environment setup.
#
# IMPORTANT: On this machine the default `python3` is 3.14, which does not yet
# have reliable wheels for pybullet/numpy on arm64 macOS. We pin to python3.13.
#
# Run this yourself (it needs network access to PyPI):
#     bash scripts/setup.sh
#     source .venv/bin/activate
set -euo pipefail

cd "$(dirname "$0")/.."

PY=python3.13
if ! command -v "$PY" >/dev/null 2>&1; then
  echo "python3.13 not found. Install it (e.g. 'brew install python@3.13') or edit PY in this script." >&2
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
