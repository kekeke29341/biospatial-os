#!/usr/bin/env bash
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
VENV="${MUJOCO_WSL_VENV:-$HOME/biospatial-mujoco/venv}"
export MUJOCO_GL="${MUJOCO_GL:-egl}"
export PYTHONPATH="$ROOT${PYTHONPATH:+:$PYTHONPATH}"
"$VENV/bin/pip" install -q imageio imageio-ffmpeg
cd "$ROOT"
exec "$VENV/bin/python" experiments/record_mujoco_demos.py "$@"
