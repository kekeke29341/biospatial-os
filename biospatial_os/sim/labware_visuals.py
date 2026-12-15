"""Multi-color labware visuals for PyBullet (TINY renderer friendly).

OBJ proxies remain the dataset/collision source of truth. For *looks*, we
compose recognizable wet-lab silhouettes from colored primitives so demos
read as a university bench — not a gray CAD blob.
"""
from __future__ import annotations

import math

import pybullet as p

from ..config import LabwareSpec


def _orn(yaw: float):
    return p.getQuaternionFromEuler([0.0, 0.0, yaw])


def _rot(x, y, yaw):
    ca, sa = math.cos(yaw), math.sin(yaw)
    return ca * x - sa * y, sa * x + ca * y


def _box_shape(half, rgba):
    col = p.createCollisionShape(p.GEOM_BOX, halfExtents=half)
    vis = p.createVisualShape(p.GEOM_BOX, halfExtents=half, rgbaColor=rgba)
    return col, vis


def _cyl_shape(radius, height, rgba):
    col = p.createCollisionShape(p.GEOM_CYLINDER, radius=radius, height=height)
    vis = p.createVisualShape(p.GEOM_CYLINDER, radius=radius, length=height, rgbaColor=rgba)
    return col, vis


def _vis_box(half, rgba, pos, yaw=0.0) -> int:
    vis = p.createVisualShape(p.GEOM_BOX, halfExtents=half, rgbaColor=rgba)
    return p.createMultiBody(0, -1, vis, list(pos), _orn(yaw))


def _vis_cyl(radius, height, rgba, pos, yaw=0.0) -> int:
    vis = p.createVisualShape(p.GEOM_CYLINDER, radius=radius, length=height, rgbaColor=rgba)
    return p.createMultiBody(0, -1, vis, list(pos), _orn(yaw))


def spawn_visual_labware(spec: LabwareSpec, position, yaw: float = 0.0) -> int:
    """Spawn a visually distinctive body; falls back to detailed instrument family."""
    key = spec.key
    label = (spec.label or "").lower()
    # Movable SBS plates only — do NOT match "microplate" inside centrifuge /
    # reader labels (that turned a 35 kg centrifuge into a 60 g plate).
    plate_keys = {
        "well_plate", "ansi_sbs_96_shallow", "ansi_sbs_96_deepwell", "ansi_sbs_pcr_96",
    }
    if key in plate_keys or key.startswith("ansi_sbs") or (
        ("microplate" in label or "well plate" in label or "wellplate" in label)
        and "reader" not in label
        and "centrifuge" not in label
        and "centrifuge" not in key
        and "washer" not in label
        and "hotel" not in label
    ):
        if "deep" in key or "deep" in label:
            return _spawn_plate(position, yaw, height=0.041, well_rgba=(0.35, 0.55, 0.72, 0.95))
        if "pcr" in key or "pcr" in label:
            return _spawn_plate(position, yaw, height=0.020, well_rgba=(0.55, 0.70, 0.88, 0.9))
        return _spawn_plate(position, yaw, height=spec.size[2], well_rgba=(0.45, 0.65, 0.82, 0.92))
    if "tube_rack" in key or "tube rack" in label or key == "tube_rack":
        return _spawn_tube_rack(position, yaw)
    if key in {"tip_rack", "tip_rack_96_universal"} or (key.startswith("tip_") and "rack" in key):
        return _spawn_tip_rack(position, yaw)
    if "petri" in key:
        return _spawn_petri(position, yaw)
    if "reservoir" in key:
        return _spawn_reservoir(position, yaw)
    # Prefer Objects-100 specialists when available; else family detail.
    from .accurate_lab_objects import SPECIALISTS, spawn_accurate_object
    if spec.key in SPECIALISTS:
        body, _card = spawn_accurate_object(spec.key, position, yaw)
        return body
    from .instrument_detail import spawn_detailed_instrument
    return spawn_detailed_instrument(spec, position, yaw, category=spec.category)


def _spawn_plate(position, yaw, height=0.022, well_rgba=(0.45, 0.65, 0.82, 0.92)) -> int:
    x, y, z = position
    sx, sy = 0.1277, 0.0855
    # Opaque white SBS deck (reads as plate, not glass blob)
    col, vis = _box_shape([sx / 2, sy / 2, height / 2], (0.93, 0.94, 0.95, 1.0))
    body = p.createMultiBody(0.06, col, vis, [x, y, z], _orn(yaw))
    # Dark skirt rim
    _vis_box([sx / 2 * 1.01, sy / 2 * 1.01, 0.0025], (0.55, 0.58, 0.62, 1.0),
             [x, y, z - height / 2 + 0.002], yaw)
    # A1 corner notch (orientation cue)
    lx, ly = -sx / 2 + 0.008, sy / 2 - 0.008
    nx, ny = _rot(lx, ly, yaw)
    _vis_box([0.006, 0.006, height / 2 * 0.9], (0.2, 0.55, 0.85, 1.0),
             [x + nx, y + ny, z], yaw)
    # Full 8x12 wells (TINY can handle ~96 cylinders)
    pitch = 0.009
    x0, y0 = -5.5 * pitch, -3.5 * pitch
    wh = max(0.008, height * 0.55)
    wr = 0.0032
    for r in range(8):
        for c in range(12):
            lx = x0 + c * pitch
            ly = y0 + r * pitch
            wx, wy = _rot(lx, ly, yaw)
            _vis_cyl(wr, wh, well_rgba, [x + wx, y + wy, z + height / 2 - wh / 2 - 0.001])
    p.changeDynamics(body, -1, lateralFriction=1.0,
                     activationState=p.ACTIVATION_STATE_DISABLE_SLEEPING)
    return body


def _spawn_tube_rack(position, yaw) -> int:
    x, y, z = position
    sx, sy, sz = 0.1277, 0.0855, 0.050
    # Classic blue PCR rack
    col, vis = _box_shape([sx / 2, sy / 2, sz / 2], (0.12, 0.42, 0.82, 1.0))
    body = p.createMultiBody(0.1, col, vis, [x, y, z], _orn(yaw))
    pitch_x, pitch_y = 0.020, 0.018
    x0, y0 = -2.5 * pitch_x, -1.5 * pitch_y
    caps = [
        (0.90, 0.22, 0.18, 1), (0.18, 0.55, 0.90, 1),
        (0.95, 0.78, 0.12, 1), (0.25, 0.72, 0.35, 1),
        (0.85, 0.40, 0.75, 1), (0.95, 0.55, 0.15, 1),
    ]
    for r in range(4):
        for c in range(6):
            lx, ly = x0 + c * pitch_x, y0 + r * pitch_y
            tx, ty = _rot(lx, ly, yaw)
            # conical microtube silhouette (body + taper + snap-cap)
            _vis_cyl(0.0062, 0.055, (0.90, 0.93, 0.97, 0.8),
                     [x + tx, y + ty, z + sz / 2 + 0.022])
            tip = p.createVisualShape(
                p.GEOM_SPHERE, radius=0.0055, rgbaColor=[0.85, 0.90, 0.95, 0.85],
            )
            p.createMultiBody(0, -1, tip, [x + tx, y + ty, z + sz / 2 - 0.005])
            _vis_cyl(0.0070, 0.011, caps[(r * 6 + c) % 6],
                     [x + tx, y + ty, z + sz / 2 + 0.055])
    p.changeDynamics(body, -1, lateralFriction=1.0,
                     activationState=p.ACTIVATION_STATE_DISABLE_SLEEPING)
    return body


def _spawn_tip_rack(position, yaw) -> int:
    x, y, z = position
    sx, sy, sz = 0.1277, 0.0855, 0.042
    # Yellow tip-box lid + blue tip grid
    col, vis = _box_shape([sx / 2, sy / 2, sz / 2], (0.95, 0.78, 0.12, 1.0))
    body = p.createMultiBody(0.08, col, vis, [x, y, z], _orn(yaw))
    _vis_box([sx / 2 * 0.95, sy / 2 * 0.95, 0.004], (0.15, 0.45, 0.75, 1.0),
             [x, y, z + sz / 2 + 0.002], yaw)
    pitch = 0.009
    x0, y0 = -5.5 * pitch, -3.5 * pitch
    for r in range(0, 8, 1):
        for c in range(0, 12, 1):
            if (r + c) % 2:
                continue  # denser than before but not full 96 for speed
            lx, ly = x0 + c * pitch, y0 + r * pitch
            tx, ty = _rot(lx, ly, yaw)
            _vis_cyl(0.0020, 0.038, (0.55, 0.75, 0.92, 1.0),
                     [x + tx, y + ty, z + sz / 2 + 0.018])
    p.changeDynamics(body, -1, lateralFriction=1.0,
                     activationState=p.ACTIVATION_STATE_DISABLE_SLEEPING)
    return body


def _spawn_centrifuge(position, yaw, spec: LabwareSpec | None = None) -> int:
    """Benchtop microcentrifuge: round white chamber + dark lid + control face.

    Collision uses ``LabwareSpec.size`` (canonical cylinder ≈0.11 m). Decorative
    parts are visual-only so hero renders cannot inflate the place-region AABB
    (WP0: hardcoded 0.22×0.26×0.20 box dropped full success to ~0.39).
    """
    x, y, z = position
    if spec is not None:
        sx, sy, sz = float(spec.size[0]), float(spec.size[1]), float(spec.size[2])
    else:
        sx, sy, sz = 0.11, 0.11, 0.12
    # Collision = registry footprint (cylinder when shape matches, else box).
    if spec is not None and spec.shape == "cylinder":
        radius = max(sx, sy) / 2.0
        col, vis = _cyl_shape(radius, sz, (0.94, 0.95, 0.96, 1.0))
    else:
        col, vis = _box_shape([sx / 2, sy / 2, sz / 2], (0.94, 0.95, 0.96, 1.0))
    body = p.createMultiBody(0.0, col, vis, [x, y, z], _orn(yaw))

    # Visual dress (no collision) — iconic benchtop silhouette, may exceed AABB.
    dress_r = max(0.055, max(sx, sy) / 2.0)
    _vis_cyl(dress_r, sz * 0.78, (0.97, 0.97, 0.98, 1.0), [x, y, z], yaw)
    _vis_cyl(dress_r + 0.002, 0.030, (0.18, 0.20, 0.22, 1.0), [x, y, z + sz / 2 - 0.005], yaw)
    _vis_cyl(dress_r * 0.48, 0.008, (0.20, 0.55, 0.92, 0.75), [x, y, z + sz / 2 + 0.012], yaw)
    _vis_cyl(dress_r * 0.32, 0.005, (0.40, 0.43, 0.48, 1.0), [x, y, z + sz / 2 + 0.006], yaw)
    face_y = -max(sy, 0.11) / 2 + 0.012
    lx, ly = 0.0, face_y
    px, py = _rot(lx, ly, yaw)
    _vis_box([0.075, 0.014, 0.048], (0.10, 0.11, 0.13, 1.0),
             [x + px, y + py, z - 0.015], yaw)
    lx2, ly2 = -0.045, face_y - 0.006
    ex, ey = _rot(lx2, ly2, yaw)
    _vis_box([0.014, 0.007, 0.009], (0.15, 0.95, 0.35, 1.0),
             [x + ex, y + ey, z + 0.02], yaw)
    lx3, ly3 = 0.02, face_y - 0.004
    sx_, sy_ = _rot(lx3, ly3, yaw)
    _vis_box([0.055, 0.006, 0.012], (0.08, 0.58, 0.78, 1.0),
             [x + sx_, y + sy_, z + 0.045], yaw)
    return body


def _spawn_thermocycler(position, yaw) -> int:
    """Thermal cycler: white chassis + teal lid + black sample block."""
    x, y, z = position
    sx, sy, sz = 0.26, 0.28, 0.13
    col, vis = _box_shape([sx / 2, sy / 2, sz / 2], (0.93, 0.94, 0.95, 1.0))
    body = p.createMultiBody(0.0, col, vis, [x, y, z], _orn(yaw))
    # Teal hinged lid
    _vis_box([sx / 2 * 0.92, sy / 2 * 0.70, 0.018], (0.12, 0.58, 0.62, 1.0),
             [x, y + 0.02, z + sz / 2 + 0.012], yaw)
    # Sample block
    _vis_box([0.065, 0.042, 0.012], (0.18, 0.20, 0.22, 1.0),
             [x, y - 0.02, z + sz / 2 + 0.008], yaw)
    for r in range(4):
        for c in range(6):
            lx = (c - 2.5) * 0.009
            ly = (r - 1.5) * 0.009 - 0.02
            wx, wy = _rot(lx, ly, yaw)
            _vis_cyl(0.0026, 0.006, (0.10, 0.11, 0.13, 1.0),
                     [x + wx, y + wy, z + sz / 2 + 0.022])
    # Display strip
    lx, ly = 0.0, -sy / 2 + 0.01
    px, py = _rot(lx, ly, yaw)
    _vis_box([0.08, 0.01, 0.025], (0.08, 0.08, 0.10, 1.0),
             [x + px, y + py, z + 0.02], yaw)
    return body


def _spawn_balance(position, yaw) -> int:
    x, y, z = position
    col, vis = _box_shape([0.10, 0.14, 0.035], (0.90, 0.91, 0.92, 1.0))
    body = p.createMultiBody(0.0, col, vis, [x, y, z], _orn(yaw))
    _vis_cyl(0.048, 0.010, (0.72, 0.74, 0.76, 1.0), [x, y + 0.02, z + 0.045], yaw)
    lx, ly = 0.0, -0.11
    px, py = _rot(lx, ly, yaw)
    _vis_box([0.055, 0.012, 0.022], (0.08, 0.09, 0.10, 1.0),
             [x + px, y + py, z + 0.025], yaw)
    return body


def _spawn_box_instrument(position, yaw, spec: LabwareSpec, accent=(0.2, 0.5, 0.7, 1.0)) -> int:
    """Generic recognizable instrument: chassis + front panel + status LED."""
    x, y, z = position
    sx, sy, sz = spec.size
    col, vis = _box_shape([sx / 2, sy / 2, sz / 2], (0.90, 0.91, 0.92, 1.0))
    body = p.createMultiBody(0.0, col, vis, [x, y, z], _orn(yaw))
    lx, ly = 0.0, -sy / 2 + 0.01
    px, py = _rot(lx, ly, yaw)
    _vis_box([sx * 0.35, 0.012, sz * 0.18], (0.10, 0.11, 0.13, 1.0),
             [x + px, y + py, z + sz * 0.1], yaw)
    _vis_box([0.02, 0.008, 0.015], list(accent),
             [x + px, y + py, z + sz * 0.28], yaw)
    return body


def _spawn_plate_reader(position, yaw, spec: LabwareSpec) -> int:
    x, y, z = position
    sx, sy, sz = spec.size
    col, vis = _box_shape([sx / 2, sy / 2, sz / 2], (0.88, 0.89, 0.91, 1.0))
    body = p.createMultiBody(0.0, col, vis, [x, y, z], _orn(yaw))
    # plate carriage slot
    lx, ly = 0.0, -sy / 2 + 0.02
    px, py = _rot(lx, ly, yaw)
    _vis_box([0.07, 0.04, 0.012], (0.15, 0.16, 0.18, 1.0),
             [x + px, y + py, z - sz * 0.05], yaw)
    _vis_box([0.06, 0.01, 0.04], (0.08, 0.09, 0.10, 1.0),
             [x + px, y + py, z + sz * 0.15], yaw)
    return body


def _spawn_liquid_handler(position, yaw, spec: LabwareSpec) -> int:
    x, y, z = position
    sx, sy, sz = spec.size
    col, vis = _box_shape([sx / 2, sy / 2, sz / 2], (0.92, 0.93, 0.94, 0.35))
    body = p.createMultiBody(0.0, col, vis, [x, y, z], _orn(yaw))
    # deck
    _vis_box([sx * 0.42, sy * 0.42, 0.02], (0.55, 0.58, 0.62, 1.0),
             [x, y, z - sz / 2 + 0.04], yaw)
    # gantry rail
    _vis_box([sx * 0.4, 0.02, 0.02], (0.25, 0.45, 0.75, 1.0),
             [x, y, z + sz * 0.15], yaw)
    # pipette head
    _vis_box([0.04, 0.04, 0.12], (0.20, 0.40, 0.70, 1.0),
             [x - sx * 0.1, y, z + sz * 0.05], yaw)
    return body


def _spawn_bsc(position, yaw, spec: LabwareSpec) -> int:
    x, y, z = position
    sx, sy, sz = spec.size
    col, vis = _box_shape([sx / 2, sy / 2, sz / 2], (0.86, 0.88, 0.90, 1.0))
    body = p.createMultiBody(0.0, col, vis, [x, y, z], _orn(yaw))
    # sash window (front glass)
    lx, ly = 0.0, -sy / 2 + 0.02
    px, py = _rot(lx, ly, yaw)
    _vis_box([sx * 0.42, 0.01, sz * 0.28], (0.55, 0.72, 0.88, 0.45),
             [x + px, y + py, z + sz * 0.05], yaw)
    # work surface ledge
    _vis_box([sx * 0.4, sy * 0.35, 0.02], (0.75, 0.78, 0.80, 1.0),
             [x, y - sy * 0.05, z - sz / 2 + 0.15], yaw)
    return body


def _spawn_ult_freezer(position, yaw, spec: LabwareSpec) -> int:
    x, y, z = position
    sx, sy, sz = spec.size
    col, vis = _box_shape([sx / 2, sy / 2, sz / 2], (0.92, 0.93, 0.94, 1.0))
    body = p.createMultiBody(0.0, col, vis, [x, y, z], _orn(yaw))
    lx, ly = 0.0, -sy / 2 + 0.01
    px, py = _rot(lx, ly, yaw)
    _vis_box([sx * 0.4, 0.015, sz * 0.4], (0.15, 0.45, 0.75, 1.0),
             [x + px, y + py, z], yaw)  # blue door
    _vis_box([0.06, 0.02, 0.04], (0.08, 0.08, 0.10, 1.0),
             [x + px, y + py, z + sz * 0.35], yaw)
    return body


def _spawn_vortex(position, yaw) -> int:
    x, y, z = position
    col, vis = _box_shape([0.07, 0.08, 0.04], (0.12, 0.14, 0.18, 1.0))
    body = p.createMultiBody(0.0, col, vis, [x, y, z], _orn(yaw))
    _vis_cyl(0.032, 0.045, (0.25, 0.28, 0.32, 1.0), [x, y, z + 0.05], yaw)
    _vis_cyl(0.028, 0.012, (0.15, 0.45, 0.85, 1.0), [x, y, z + 0.075], yaw)
    return body


def _spawn_heat_block(position, yaw) -> int:
    x, y, z = position
    col, vis = _box_shape([0.10, 0.14, 0.04], (0.88, 0.88, 0.90, 1.0))
    body = p.createMultiBody(0.0, col, vis, [x, y, z], _orn(yaw))
    _vis_box([0.07, 0.09, 0.025], (0.45, 0.48, 0.52, 1.0),
             [x, y, z + 0.05], yaw)
    for r in range(3):
        for c in range(4):
            lx, ly = (c - 1.5) * 0.025, (r - 1) * 0.03
            wx, wy = _rot(lx, ly, yaw)
            _vis_cyl(0.006, 0.012, (0.20, 0.22, 0.25, 1.0),
                     [x + wx, y + wy, z + 0.07])
    return body


def _spawn_mini_centrifuge(position, yaw) -> int:
    x, y, z = position
    sx, sy, sz = 0.18, 0.18, 0.12
    col, vis = _box_shape([sx / 2, sy / 2, sz / 2], (0.94, 0.95, 0.96, 1.0))
    body = p.createMultiBody(0.0, col, vis, [x, y, z], _orn(yaw))
    _vis_cyl(0.085, sz * 0.75, (0.96, 0.96, 0.97, 1.0), [x, y, z], yaw)
    _vis_cyl(0.088, 0.022, (0.20, 0.22, 0.24, 1.0), [x, y, z + sz / 2 - 0.005], yaw)
    _vis_cyl(0.035, 0.006, (0.25, 0.55, 0.90, 0.7), [x, y, z + sz / 2 + 0.01], yaw)
    return body


def _spawn_petri(position, yaw) -> int:
    x, y, z = position
    col, vis = _cyl_shape(0.045, 0.012, (0.88, 0.95, 0.88, 0.55))
    body = p.createMultiBody(0.02, col, vis, [x, y, z], _orn(yaw))
    _vis_cyl(0.048, 0.004, (0.92, 0.94, 0.92, 0.8), [x, y, z + 0.008], yaw)
    # agar tint
    _vis_cyl(0.040, 0.003, (0.75, 0.88, 0.70, 0.7), [x, y, z + 0.002], yaw)
    p.changeDynamics(body, -1, lateralFriction=1.0,
                     activationState=p.ACTIVATION_STATE_DISABLE_SLEEPING)
    return body


def _spawn_reservoir(position, yaw) -> int:
    x, y, z = position
    col, vis = _box_shape([0.063, 0.042, 0.018], (0.88, 0.92, 0.96, 0.85))
    body = p.createMultiBody(0.05, col, vis, [x, y, z], _orn(yaw))
    for i in range(1, 12):
        lx = -0.063 + i * (0.126 / 12)
        wx, wy = _rot(lx, 0.0, yaw)
        _vis_box([0.0008, 0.038, 0.012], (0.65, 0.72, 0.78, 1.0),
                 [x + wx, y + wy, z + 0.005], yaw)
    p.changeDynamics(body, -1, lateralFriction=1.0,
                     activationState=p.ACTIVATION_STATE_DISABLE_SLEEPING)
    return body
