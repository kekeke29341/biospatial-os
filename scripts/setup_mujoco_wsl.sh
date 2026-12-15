#!/usr/bin/env bash
# Deprecated entrypoint — MuJoCo venv lives in the WSL home (NTFS venvs are slow).
exec "$(cd "$(dirname "$0")" && pwd)/install_mujoco_wsl_home.sh"
