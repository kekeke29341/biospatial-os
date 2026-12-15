"""Robotiq 2F-140 proxy for MuJoCo cell (F0.4 selection-table recommended).

Source of truth: ``docs/benchmarks/2026-11-12/gripper_selection.md`` —
recommended gripper is Robotiq 2F-140 (stroke 140 mm). Menagerie ships only
2F-85 meshes; we model opening stroke + finger-pad shape as a parallel-jaw
proxy scaled from the 2F-85 pad geometry (140/85).

Stock Franka finger slide is 0–40 mm/side (~80 mm opening) which cannot outer-
grasp an SBS short edge (85.5 mm). 2F-140 gives 70 mm/side = 140 mm opening.
"""
from __future__ import annotations

from dataclasses import dataclass

# Selection-table recommendation
RECOMMENDED_GRIPPER = "Robotiq 2F-140"
STROKE_MM = 140.0
# Parallel jaws: each finger travels half the stroke from fully closed.
FINGER_TRAVEL_M = (STROKE_MM / 2.0) / 1000.0  # 0.070 m
# SBS microplate short edge (outer grasp target).
SBS_SHORT_EDGE_MM = 85.5
# Closing target: leave a small squeeze into the plate short edge.
GRASP_WIDTH_M = SBS_SHORT_EDGE_MM / 1000.0  # 0.0855 m between pads
# Each finger qpos when grasping short edge (half gap from center).
GRASP_FINGER_QPOS = GRASP_WIDTH_M / 2.0  # ~0.04275 m
OPEN_FINGER_QPOS = FINGER_TRAVEL_M  # fully open

# 2F-85 pad box defaults in menagerie (m); scale linearly by stroke ratio.
_SCALE = STROKE_MM / 85.0
# Enlarged fingertip pad half-sizes (x, y, z) for contact / aperture checks.
PAD_HALF_SIZE_M = (
    0.0085 * _SCALE,  # along approach
    0.004 * _SCALE,   # pad thickness
    0.012 * _SCALE,   # pad height
)


@dataclass(frozen=True)
class GripperSpec:
    name: str = RECOMMENDED_GRIPPER
    stroke_mm: float = STROKE_MM
    finger_travel_m: float = FINGER_TRAVEL_M
    open_qpos: float = OPEN_FINGER_QPOS
    grasp_qpos: float = GRASP_FINGER_QPOS
    pad_half_size_m: tuple[float, float, float] = PAD_HALF_SIZE_M

    @property
    def max_opening_m(self) -> float:
        return 2.0 * self.finger_travel_m

    def can_outer_grasp_width_m(self, width_m: float, margin_m: float = 0.005) -> bool:
        return self.max_opening_m >= width_m + margin_m


GRIPPER_2F140 = GripperSpec()
