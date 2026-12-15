"""Ground-truth scoring shared by every benchmark backend (simulator-free).

Wraps a SpatialPerception so each estimate is scored against the world's
`get_pose(key)` ground truth — both the PyBullet and Isaac worlds provide it.
"""
from __future__ import annotations

import math
from typing import Any

import numpy as np

from ..perception.pipeline import SpatialPerception


class InstrumentedPerception(SpatialPerception):
    """SpatialPerception that scores every estimate against simulation truth."""

    def __init__(self, *args, world=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.world = world
        self.records: list[dict[str, Any]] = []

    def perceive(self, frame):
        poses = super().perceive(frame)
        for pose in poses:
            gt = self.world.get_pose(pose.key) if pose.key else None
            if gt is None:
                continue
            gt_pos, gt_yaw = gt
            est_yaw = pose.euler[2]
            dyaw = abs(((est_yaw - gt_yaw) + math.pi / 2) % math.pi - math.pi / 2)
            self.records.append({
                "key": pose.key,
                "xy_err_mm": 1e3 * float(np.linalg.norm(
                    np.asarray(pose.translation[:2]) - gt_pos[:2])),
                "z_err_mm": 1e3 * float(pose.translation[2] - gt_pos[2]),
                "yaw_err_deg": math.degrees(dyaw),
                "confidence": pose.confidence,
            })
        return poses
