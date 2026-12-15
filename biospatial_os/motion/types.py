"""Motion-layer result types shared by every planner backend (simulator-free)."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any


@dataclass
class GraspResult:
    attached: bool
    constraint_id: Any | None   # backend-specific handle (int id / prim path)
    target_xy_error: float
    ee_xy_error: float = 0.0
