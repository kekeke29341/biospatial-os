"""Planner backend selection for the motion injection seam.

Default remains ``motion.planner`` (closed-loop IK waypoints). The E3'
SamplingCollisionPlanner is selectable by name or env without changing call
sites that omit an override.

    BIOSPATIAL_PLANNER=sampling
    --planner sampling   (E1 harness)

Aliases: default|ik|pybullet → planner; sampling|sampling_collision|e3|e3prime → E3'.
"""
from __future__ import annotations

import importlib
import os
from types import ModuleType

ENV_VAR = "BIOSPATIAL_PLANNER"

_ALIASES: dict[str, str] = {
    "default": "biospatial_os.motion.planner",
    "ik": "biospatial_os.motion.planner",
    "pybullet": "biospatial_os.motion.planner",
    "planner": "biospatial_os.motion.planner",
    "sampling": "biospatial_os.motion.sampling_collision_planner",
    "sampling_collision": "biospatial_os.motion.sampling_collision_planner",
    "sampling_collision_planner": "biospatial_os.motion.sampling_collision_planner",
    "e3": "biospatial_os.motion.sampling_collision_planner",
    "e3prime": "biospatial_os.motion.sampling_collision_planner",
    "e3'": "biospatial_os.motion.sampling_collision_planner",
}


def normalize_planner_name(name: str | None) -> str:
    raw = name if name is not None else os.environ.get(ENV_VAR)
    key = str(raw if raw is not None else "default").strip().lower()
    return key or "default"


def resolve_planner_module_path(name: str | None = None) -> str:
    key = normalize_planner_name(name)
    if key not in _ALIASES:
        known = ", ".join(sorted(k for k in _ALIASES if k != "e3'"))
        raise ValueError(f"unknown planner {key!r}; expected one of: {known}")
    return _ALIASES[key]


def resolve_planner(name: str | None = None) -> ModuleType:
    """Import and return a planner module with the shared public surface."""
    return importlib.import_module(resolve_planner_module_path(name))


def is_sampling_planner(mod: ModuleType | None = None, name: str | None = None) -> bool:
    if mod is not None:
        return getattr(mod, "PLANNER_ID", "") == "sampling_collision"
    return resolve_planner_module_path(name).endswith("sampling_collision_planner")
