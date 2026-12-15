"""MuJoCo 4 backend: instrument twins + Franka wet-lab arm scene.

Native `.venv` now imports MuJoCo 4.0 on this machine; WSL scripts remain as
fallback (`scripts/run_mujoco_wsl.sh`).

Scientist-loop entry: ``biospatial_os.sim_mujoco.lab_arm``.
Station cell (WP6): ``biospatial_os.sim_mujoco.station_cell``.
Photo-referenced room: ``biospatial_os.sim_mujoco.reference_wetlab``.
"""
from __future__ import annotations

__all__ = [
    "rotor_rig",
    "press_rig",
    "lab_arm",
    "station_cell",
    "volumes",
    "reference_wetlab",
]
