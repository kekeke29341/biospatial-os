#!/usr/bin/env bash
set -euo pipefail
VENV="$HOME/biospatial-mujoco/venv"
mkdir -p "$(dirname "$VENV")"
if [[ ! -x "$VENV/bin/python" ]]; then
  python3 -m venv "$VENV"
fi
"$VENV/bin/pip" install -U pip
"$VENV/bin/pip" install "mujoco>=4.0" numpy
"$VENV/bin/python" -c 'import mujoco; print("mujoco", mujoco.__version__)'
