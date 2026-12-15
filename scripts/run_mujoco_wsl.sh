#!/usr/bin/env bash
# Run a BioSpatial experiment with the WSL MuJoCo 4 venv.
# Usage:
#   bash scripts/run_mujoco_wsl.sh experiments/mujoco_rotor_rig.py
#   bash scripts/run_mujoco_wsl.sh studio assets/mujoco/rotor_demo.xml
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
VENV="${MUJOCO_WSL_VENV:-$HOME/biospatial-mujoco/venv}"
if [[ ! -x "$VENV/bin/python" ]]; then
  echo "Missing $VENV — run scripts/install_mujoco_wsl_home.sh first" >&2
  exit 2
fi
export PYTHONPATH="$ROOT${PYTHONPATH:+:$PYTHONPATH}"
cd "$ROOT"

if [[ "${1:-}" == "studio" ]]; then
  shift
  MODEL="${1:-assets/mujoco/rotor_demo.xml}"
  exec "$VENV/bin/python" -m mujoco.studio.viewer --model="$MODEL"
fi

exec "$VENV/bin/python" "$@"
