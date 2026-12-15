"""Labware model clouds (numpy-only; no simulator imports).

Lives in perception so the pose-refinement path can sample model surfaces
without dragging in a physics backend — the Isaac process has no PyBullet and
vice versa.
"""
from __future__ import annotations

import numpy as np

from ..config import LabwareSpec


def sample_model_points(spec: LabwareSpec, n: int = 400,
                        rng: np.random.Generator | None = None) -> np.ndarray:
    """Sample surface points of the labware model (object frame, centred).

    Boxes sample their six faces, cylinders their side wall and end caps, each
    proportionally to area. Used as the model cloud for ICP refinement
    (BioPose-6D).
    """
    rng = rng or np.random.default_rng(0)
    sx, sy, sz = spec.size

    if spec.shape == "cylinder":
        r, hz = sx / 2.0, sz / 2.0
        side_area = 2.0 * np.pi * r * sz
        cap_area = np.pi * r * r
        n_side = max(1, int(n * side_area / (side_area + 2.0 * cap_area)))
        n_cap = max(1, (n - n_side) // 2)
        theta = rng.uniform(0.0, 2.0 * np.pi, size=n_side)
        z = rng.uniform(-hz, hz, size=n_side)
        side = np.stack([r * np.cos(theta), r * np.sin(theta), z], axis=1)
        caps = []
        for sign in (-1.0, 1.0):
            theta = rng.uniform(0.0, 2.0 * np.pi, size=n_cap)
            rad = r * np.sqrt(rng.uniform(0.0, 1.0, size=n_cap))  # uniform on disc
            caps.append(np.stack([rad * np.cos(theta), rad * np.sin(theta),
                                  np.full(n_cap, sign * hz)], axis=1))
        return np.concatenate([side, *caps], axis=0)

    hx, hy, hz = sx / 2.0, sy / 2.0, sz / 2.0
    # Areas of the three face pairs to distribute samples proportionally.
    areas = np.array([sy * sz, sx * sz, sx * sy])  # x-faces, y-faces, z-faces
    counts = np.maximum(1, (n * areas / areas.sum()).astype(int))
    pts = []
    for axis, c in enumerate(counts):
        for sign in (-1.0, 1.0):
            u = rng.uniform(-1.0, 1.0, size=(c, 3))
            u[:, axis] = sign
            u *= np.array([hx, hy, hz])
            pts.append(u)
    return np.concatenate(pts, axis=0)
