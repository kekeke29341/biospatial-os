"""Labware spawning (analogue of the OSS `biospatial-labware-mesh` repo).

Spawns each labware item as a primitive proxy sized from its `LabwareSpec`, so the
MVP runs with zero external assets. If a spec carries a `mesh` path, the STL/OBJ
is loaded instead — the same code path the standardised OSS mesh pack would use.
"""
from __future__ import annotations

import numpy as np
import pybullet as p

from ..config import LabwareSpec


def spawn_labware(spec: LabwareSpec, position, yaw: float = 0.0,
                  *, visual: bool = False) -> int:
    """Create a labware body at `position` with a rotation of `yaw` about z.

    Canonical bench (WP0 / 7534b34) uses ``visual=False`` so collision matches
    ``LabwareSpec.size``. Set ``visual=True`` only for hero/suite renders —
    visual centrifuges are ~0.28 m boxes and collapse pick-place success.
    """
    if visual:
        from .labware_visuals import spawn_visual_labware
        return spawn_visual_labware(spec, position, yaw)

    orn = p.getQuaternionFromEuler([0.0, 0.0, yaw])
    sx, sy, sz = spec.size

    if spec.mesh:
        col = p.createCollisionShape(p.GEOM_MESH, fileName=spec.mesh)
        vis = p.createVisualShape(p.GEOM_MESH, fileName=spec.mesh, rgbaColor=spec.color)
    elif spec.shape == "cylinder":
        radius = sx / 2.0
        col = p.createCollisionShape(p.GEOM_CYLINDER, radius=radius, height=sz)
        vis = p.createVisualShape(p.GEOM_CYLINDER, radius=radius, length=sz,
                                  rgbaColor=spec.color)
    else:  # box
        half = [sx / 2.0, sy / 2.0, sz / 2.0]
        col = p.createCollisionShape(p.GEOM_BOX, halfExtents=half)
        vis = p.createVisualShape(p.GEOM_BOX, halfExtents=half, rgbaColor=spec.color)

    body = p.createMultiBody(
        baseMass=0.0 if not spec.graspable else spec.mass,
        baseCollisionShapeIndex=col,
        baseVisualShapeIndex=vis,
        basePosition=list(position),
        baseOrientation=orn,
    )
    # A little friction so grasped items don't slip out of the fingers.
    p.changeDynamics(body, -1, lateralFriction=1.0, spinningFriction=0.002)
    if spec.graspable:
        # Keep dynamic labware always awake: PyBullet puts near-stationary
        # bodies to sleep, and a payload released while asleep hangs frozen in
        # mid-air until the retreating arm bats it across the bench.
        p.changeDynamics(body, -1, activationState=p.ACTIVATION_STATE_DISABLE_SLEEPING)
    return body


# Re-exported for backward compatibility; implementation is simulator-free.
from ..perception.models import sample_model_points  # noqa: E402,F401
