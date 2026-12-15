"""Hollow lab refrigerators / freezers with real doors + interior shelves.

Replaces the old solid-box fridge proxy. Each unit is a thin-walled shell so
an open door reveals chrome wire shelves and sample boxes — closer to a real
wet-lab cold bank.
"""
from __future__ import annotations

import math
from typing import Iterable

import numpy as np


def _box(half, rgba, pos, mass: float = 0.0) -> int:
    import pybullet as p
    col = p.createCollisionShape(p.GEOM_BOX, halfExtents=list(half))
    vis = p.createVisualShape(p.GEOM_BOX, halfExtents=list(half), rgbaColor=list(rgba))
    return p.createMultiBody(mass, col, vis, list(pos))


def _vis_box(half, rgba, pos) -> int:
    """Visual-only (no collision) detail — shelves/contents stay cheap."""
    import pybullet as p
    vis = p.createVisualShape(p.GEOM_BOX, halfExtents=list(half), rgbaColor=list(rgba))
    return p.createMultiBody(0.0, -1, vis, list(pos))


def fridge_cabinet(
    pos: Iterable[float],
    size: Iterable[float],
    *,
    kind: str = "fridge",
    open_frac: float = 0.0,
    face: str = "-y",
    n_shelves: int | None = None,
    seed: int = 0,
    key_prefix: str | None = None,
    constraints: dict | None = None,
    bodies_map: dict | None = None,
    body_to_labware: dict | None = None,
    specs: dict | None = None,
) -> list[int]:
    """Build one fridge/freezer/incubator.

    Parameters
    ----------
    pos : (x, y, z0) floor contact
    size : (sx, sy, sz) outer envelope
    kind : fridge | freezer | minus80 | plasma | incubator
    open_frac : 0=closed, 1=90° open (door swings about hinge)
    face : which side the door faces (+x/-x/+y/-y), toward the aisle
    key_prefix : if set with ``constraints``, doors are hinged dynamic parts
    """
    sx, sy, sz = (float(v) for v in size)
    x, y, z0 = (float(v) for v in pos)
    rng = np.random.default_rng(seed)
    bodies: list[int] = []

    if kind in {"freezer", "minus80", "plasma"}:
        body_c = (0.86, 0.88, 0.92, 1.0)
        door_c = (0.18, 0.40, 0.70, 1.0)
        stripe = (0.10, 0.28, 0.58, 1.0)
        liner = (0.92, 0.94, 0.97, 1.0)
        dual = kind in {"minus80", "plasma"}
        n_shelves = n_shelves if n_shelves is not None else 4
    elif kind == "incubator":
        body_c = (0.90, 0.90, 0.88, 1.0)
        door_c = (0.72, 0.74, 0.76, 1.0)
        stripe = (0.85, 0.45, 0.20, 1.0)
        liner = (0.95, 0.93, 0.88, 1.0)
        dual = False
        n_shelves = n_shelves if n_shelves is not None else 3
    else:
        body_c = (0.94, 0.95, 0.96, 1.0)
        door_c = (0.90, 0.92, 0.94, 1.0)
        stripe = (0.15, 0.55, 0.65, 1.0)
        liner = (0.98, 0.98, 0.99, 1.0)
        dual = False
        n_shelves = n_shelves if n_shelves is not None else 4

    wall = 0.045
    # Inner clear dimensions
    ix, iy, iz = sx - 2 * wall, sy - 2 * wall, sz - 2 * wall
    cx, cy = x, y
    cz = z0 + sz / 2

    # --- shell (hollow): floor, ceiling, back, left, right -------------------
    # Floor / ceiling
    bodies.append(_box([sx / 2, sy / 2, wall / 2], body_c, [cx, cy, z0 + wall / 2]))
    bodies.append(_box([sx / 2, sy / 2, wall / 2], body_c, [cx, cy, z0 + sz - wall / 2]))
    # Side / back panels depend on face
    # Local axes: depth along face normal, width along tangent.
    if face in {"+y", "-y"}:
        # width = x, depth = y
        bodies.append(_box([wall / 2, sy / 2, iz / 2], body_c,
                           [cx - sx / 2 + wall / 2, cy, cz]))
        bodies.append(_box([wall / 2, sy / 2, iz / 2], body_c,
                           [cx + sx / 2 - wall / 2, cy, cz]))
        back_y = cy + (sy / 2 - wall / 2) if face == "-y" else cy - (sy / 2 - wall / 2)
        bodies.append(_box([ix / 2, wall / 2, iz / 2], body_c, [cx, back_y, cz]))
        # thin interior liner on the back wall only (do not fill the cavity)
        bodies.append(_vis_box([ix / 2 - 0.02, 0.008, iz / 2 - 0.02], liner,
                              [cx, back_y - (0.02 if face == "-y" else -0.02), cz]))
    else:
        bodies.append(_box([sx / 2, wall / 2, iz / 2], body_c,
                           [cx, cy - sy / 2 + wall / 2, cz]))
        bodies.append(_box([sx / 2, wall / 2, iz / 2], body_c,
                           [cx, cy + sy / 2 - wall / 2, cz]))
        back_x = cx + (sx / 2 - wall / 2) if face == "-x" else cx - (sx / 2 - wall / 2)
        bodies.append(_box([wall / 2, iy / 2, iz / 2], body_c, [back_x, cy, cz]))
        bodies.append(_vis_box([0.008, iy / 2 - 0.02, iz / 2 - 0.02], liner,
                              [back_x - (0.02 if face == "-x" else -0.02), cy, cz]))

    # Feet
    for dx, dy in ((-1, -1), (1, -1), (-1, 1), (1, 1)):
        bodies.append(_box(
            [0.04, 0.04, 0.03], (0.32, 0.32, 0.35, 1.0),
            [cx + dx * (sx / 2 - 0.07), cy + dy * (sy / 2 - 0.07), z0 + 0.03],
        ))

    # Compressor grille (bottom front)
    gx, gy, gz = _face_point(cx, cy, z0 + 0.12, sx, sy, face, out=0.01)
    if face in {"+y", "-y"}:
        bodies.append(_box([sx / 2 - 0.06, 0.02, 0.06], (0.25, 0.26, 0.28, 1.0), [gx, gy, gz]))
    else:
        bodies.append(_box([0.02, sy / 2 - 0.06, 0.06], (0.25, 0.26, 0.28, 1.0), [gx, gy, gz]))

    # --- interior wire shelves + contents -----------------------------------
    shelf_zs = np.linspace(z0 + wall + 0.18, z0 + sz - wall - 0.18, n_shelves)
    chrome = (0.72, 0.74, 0.78, 1.0)
    for si, sz_i in enumerate(shelf_zs):
        if face in {"+y", "-y"}:
            bodies.append(_vis_box([ix / 2 - 0.02, iy / 2 - 0.04, 0.008], chrome,
                                  [cx, cy, float(sz_i)]))
            # front lip
            lip_y = cy - (iy / 2 - 0.03) if face == "-y" else cy + (iy / 2 - 0.03)
            bodies.append(_vis_box([ix / 2 - 0.02, 0.006, 0.012], chrome,
                                  [cx, lip_y, float(sz_i) + 0.01]))
        else:
            bodies.append(_vis_box([ix / 2 - 0.04, iy / 2 - 0.02, 0.008], chrome,
                                  [cx, cy, float(sz_i)]))
        # sample boxes / racks on shelf
        n_boxes = int(rng.integers(1, 4))
        for bi in range(n_boxes):
            bw = float(rng.uniform(0.08, 0.14))
            bd = float(rng.uniform(0.06, 0.10))
            bh = float(rng.uniform(0.04, 0.09))
            ox = float(rng.uniform(-ix / 2 + bw, ix / 2 - bw))
            oy = float(rng.uniform(-iy / 2 + bd + 0.02, iy / 2 - bd - 0.02))
            tint = float(rng.uniform(0.0, 1.0))
            if tint < 0.35:
                box_c = (0.95, 0.55, 0.15, 1.0)  # cryo orange
            elif tint < 0.65:
                box_c = (0.20, 0.45, 0.85, 1.0)  # blue rack
            else:
                box_c = (0.85, 0.85, 0.88, 1.0)  # cardboard
            bodies.append(_vis_box(
                [bw / 2, bd / 2, bh / 2], box_c,
                [cx + ox, cy + oy, float(sz_i) + bh / 2 + 0.01],
            ))

    # --- door leaf(s) -------------------------------------------------------
    open_frac = float(np.clip(open_frac, 0.0, 1.0))
    chassis = bodies[0] if bodies else None
    door_ids = _build_doors(
        bodies, cx, cy, z0, sx, sy, sz, wall,
        door_c=door_c, stripe=stripe, dual=dual,
        face=face, open_frac=open_frac, kind=kind,
        chassis=chassis,
        key_prefix=key_prefix,
        constraints=constraints,
        bodies_map=bodies_map,
        body_to_labware=body_to_labware,
        specs=specs,
        cz=cz,
    )
    bodies.extend(door_ids)

    # Temp display on upper front frame
    dx, dy, dz = _face_point(cx, cy, z0 + sz * 0.82, sx, sy, face, out=0.02)
    if face in {"+y", "-y"}:
        bodies.append(_box([0.09, 0.015, 0.055], (0.05, 0.07, 0.09, 1.0), [dx - sx * 0.28, dy, dz]))
        bodies.append(_vis_box([0.06, 0.004, 0.03], (0.15, 0.90, 0.45, 1.0),
                              [dx - sx * 0.28, dy - _out_sign(face) * 0.02, dz]))
    else:
        bodies.append(_box([0.015, 0.09, 0.055], (0.05, 0.07, 0.09, 1.0), [dx, dy - sy * 0.28, dz]))
        bodies.append(_vis_box([0.004, 0.06, 0.03], (0.15, 0.90, 0.45, 1.0),
                              [dx - _out_sign(face) * 0.02, dy - sy * 0.28, dz]))

    return bodies


def _out_sign(face: str) -> float:
    return 1.0 if face in {"+y", "+x"} else -1.0


def _face_point(cx, cy, z, sx, sy, face: str, *, out: float = 0.0):
    if face == "-y":
        return cx, cy - sy / 2 - out, z
    if face == "+y":
        return cx, cy + sy / 2 + out, z
    if face == "-x":
        return cx - sx / 2 - out, cy, z
    return cx + sx / 2 + out, cy, z


def _build_doors(
    _bodies, cx, cy, z0, sx, sy, sz, wall, *,
    door_c, stripe, dual, face, open_frac, kind,
    chassis=None, key_prefix=None, constraints=None,
    bodies_map=None, body_to_labware=None, specs=None, cz=0.0,
) -> list[int]:
    """Door leaf(s) — closed flush, or swung open about the hinge.

    When ``key_prefix`` + ``constraints`` + ``chassis`` are set, the door leaf
    is a dynamic body on a vertical HINGE (openable / releasable).
    """
    import pybullet as p
    out: list[int] = []
    door_t = 0.04
    door_h = sz - 2 * wall - 0.04
    z_door = z0 + wall + 0.02 + door_h / 2
    door_i = 0

    def one_door(*, hinge_x, hinge_y, width, swing_sign: float):
        nonlocal door_i
        """Axis-aligned door leaf. Closed = flush on face; open ≈90° into aisle."""
        ny = -1.0 if face == "-y" else 1.0 if face == "+y" else 0.0
        nx = -1.0 if face == "-x" else 1.0 if face == "+x" else 0.0
        opened = open_frac >= 0.40
        hinged = (
            chassis is not None and key_prefix and constraints is not None
            and bodies_map is not None
        )
        door_mass = 12.0 if hinged else 0.0
        if face in {"+y", "-y"}:
            if not opened:
                # flush on cabinet face, extends along +x from hinge
                half = [width / 2, door_t / 2, door_h / 2]
                pos = [hinge_x + width / 2, hinge_y + ny * (door_t / 2), z_door]
            else:
                # swung open: thin panel into aisle, still vertical
                half = [door_t / 2, width / 2, door_h / 2]
                pos = [
                    hinge_x + swing_sign * (door_t / 2),
                    hinge_y + ny * (width / 2 + door_t),
                    z_door,
                ]
            door_id = _box(half, door_c, pos, mass=door_mass)
            out.append(door_id)
            if hinged:
                # Vertical hinge at the hinge edge of the leaf
                parent_frame = [hinge_x - cx, hinge_y - cy, z_door - cz]
                child_frame = [
                    (hinge_x - pos[0]),
                    (hinge_y - pos[1]),
                    0.0,
                ]
                # FIXED weld at posed angle; release_tool frees the door leaf.
                # (createConstraint does not support REVOLUTE on multi-bodies.)
                cid = p.createConstraint(
                    chassis, -1, door_id, -1, p.JOINT_FIXED,
                    jointAxis=[0, 0, 0],
                    parentFramePosition=[
                        pos[0] - cx, pos[1] - cy, pos[2] - cz,
                    ],
                    childFramePosition=[0, 0, 0],
                )
                key = f"{key_prefix}__door_{door_i}"
                door_i += 1
                constraints[key] = cid
                bodies_map[key] = door_id
                if body_to_labware is not None:
                    body_to_labware[door_id] = (key, f"{kind} door")
                if specs is not None:
                    from biospatial_os.config import LabwareSpec
                    specs[key] = LabwareSpec(
                        key=key, label=f"{kind} door", shape="box",
                        size=(half[0] * 2, half[1] * 2, half[2] * 2),
                        color=door_c, mass=door_mass, graspable=True,
                    )
            # handle on free edge
            if not opened:
                hx = hinge_x + width - 0.08
                hy = hinge_y + ny * (door_t + 0.03)
            else:
                hx = pos[0] - ny * 0.0 + swing_sign * 0.0
                hy = hinge_y + ny * (width - 0.08)
            out.append(_box([0.015, 0.02, 0.18], (0.50, 0.50, 0.53, 1.0),
                            [hx, hy, z_door + 0.05]))
            if not opened:
                out.append(_vis_box([width / 2 - 0.03, 0.006, door_h / 2 - 0.03],
                                   (0.10, 0.10, 0.10, 1.0),
                                   [pos[0], pos[1] + ny * 0.01, z_door]))
                out.append(_vis_box(
                    [width / 2 - 0.05, 0.008, 0.028], stripe,
                    [pos[0], pos[1] - ny * 0.01, z0 + sz * 0.88],
                ))
        else:
            if not opened:
                half = [door_t / 2, width / 2, door_h / 2]
                pos = [hinge_x + nx * (door_t / 2), hinge_y + width / 2, z_door]
            else:
                half = [width / 2, door_t / 2, door_h / 2]
                pos = [
                    hinge_x + nx * (width / 2 + door_t),
                    hinge_y + swing_sign * (door_t / 2),
                    z_door,
                ]
            door_id = _box(half, door_c, pos, mass=door_mass)
            out.append(door_id)
            if hinged:
                cid = p.createConstraint(
                    chassis, -1, door_id, -1, p.JOINT_FIXED,
                    jointAxis=[0, 0, 0],
                    parentFramePosition=[
                        pos[0] - cx, pos[1] - cy, pos[2] - cz,
                    ],
                    childFramePosition=[0, 0, 0],
                )
                key = f"{key_prefix}__door_{door_i}"
                door_i += 1
                constraints[key] = cid
                bodies_map[key] = door_id
                if body_to_labware is not None:
                    body_to_labware[door_id] = (key, f"{kind} door")
                if specs is not None:
                    from biospatial_os.config import LabwareSpec
                    specs[key] = LabwareSpec(
                        key=key, label=f"{kind} door", shape="box",
                        size=(half[0] * 2, half[1] * 2, half[2] * 2),
                        color=door_c, mass=door_mass, graspable=True,
                    )
            out.append(_box([0.02, 0.015, 0.18], (0.50, 0.50, 0.53, 1.0),
                            [pos[0] - nx * 0.04, pos[1] + width * 0.3, z_door + 0.05]))
        return

    face_y = cy - sy / 2 if face == "-y" else cy + sy / 2 if face == "+y" else cy
    face_x = cx - sx / 2 if face == "-x" else cx + sx / 2 if face == "+x" else cx

    if dual:
        # French doors meeting at centre
        half_w = sx / 2 - wall - 0.02
        if face in {"+y", "-y"}:
            one_door(hinge_x=cx - sx / 2 + wall, hinge_y=face_y,
                     width=half_w, swing_sign=-1.0)
            one_door(hinge_x=cx + sx / 2 - wall, hinge_y=face_y,
                     width=half_w, swing_sign=+1.0)
        else:
            one_door(hinge_x=face_x, hinge_y=cy - sy / 2 + wall,
                     width=sy / 2 - wall - 0.02, swing_sign=-1.0)
            one_door(hinge_x=face_x, hinge_y=cy + sy / 2 - wall,
                     width=sy / 2 - wall - 0.02, swing_sign=+1.0)
    else:
        if face in {"+y", "-y"}:
            one_door(hinge_x=cx - sx / 2 + wall, hinge_y=face_y,
                     width=sx - 2 * wall - 0.02, swing_sign=-1.0)
        else:
            one_door(hinge_x=face_x, hinge_y=cy - sy / 2 + wall,
                     width=sy - 2 * wall - 0.02, swing_sign=-1.0)

    # Glass vision panel on incubator / fridge when mostly closed
    if kind in {"fridge", "incubator"} and open_frac < 0.25:
        gx, gy, gz = _face_point(cx, cy, z_door + 0.15, sx, sy, face, out=door_t + 0.005)
        if face in {"+y", "-y"}:
            out.append(_vis_box([sx * 0.28, 0.008, door_h * 0.28],
                               (0.55, 0.75, 0.90, 0.35), [gx, gy, gz]))
        else:
            out.append(_vis_box([0.008, sy * 0.28, door_h * 0.28],
                               (0.55, 0.75, 0.90, 0.35), [gx, gy, gz]))
    return out


def cold_room_racks(
    room_bodies: dict,
    *,
    ox: float, oy: float, w: float, d: float,
) -> None:
    """Open chrome racks with shelves + boxes inside the walk-in cold room."""
    chrome = (0.62, 0.66, 0.70, 1.0)
    deck = (0.78, 0.80, 0.82, 1.0)
    rng = np.random.default_rng(11)
    for i, yy in enumerate((oy + 0.90, oy + d / 2, oy + d - 0.90)):
        rx = ox + w - 0.55
        # uprights
        for ux in (-0.32, 0.32):
            for uy in (-0.45, 0.45):
                room_bodies[f"cold_rack_{i}_up_{ux}_{uy}"] = _box(
                    [0.02, 0.02, 0.95], chrome, [rx + ux, yy + uy, 1.05],
                )
        for si, sz in enumerate((0.35, 0.70, 1.05, 1.40, 1.75)):
            room_bodies[f"cold_rack_{i}_shelf_{si}"] = _box(
                [0.34, 0.48, 0.015], deck, [rx, yy, sz],
            )
            # contents
            for bi in range(int(rng.integers(2, 5))):
                bw = float(rng.uniform(0.10, 0.18))
                bd = float(rng.uniform(0.08, 0.14))
                bh = float(rng.uniform(0.06, 0.12))
                oxb = float(rng.uniform(-0.22, 0.22))
                oyb = float(rng.uniform(-0.30, 0.30))
                tint = float(rng.uniform(0.0, 1.0))
                c = (0.95, 0.55, 0.15, 1.0) if tint < 0.4 else (0.85, 0.88, 0.92, 1.0)
                room_bodies[f"cold_rack_{i}_box_{si}_{bi}"] = _vis_box(
                    [bw / 2, bd / 2, bh / 2], c,
                    [rx + oxb, yy + oyb, sz + bh / 2 + 0.01],
                )
