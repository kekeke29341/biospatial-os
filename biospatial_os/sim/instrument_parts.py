"""Detachable instrument parts: lids, buckets, plates, flasks, boats.

Each part is a dynamic body FIXED to the chassis. ``release_part`` breaks the
weld so the arm (or a shove) can move it alone — same contract as pipettes.
"""
from __future__ import annotations

import math
from typing import Any

import pybullet as p

from ..config import LabwareSpec
from .instrument_detail import _Ctx, _orn, _rot


def _dyn_box(half, rgba, pos, mass: float, yaw: float = 0.0) -> int:
    col = p.createCollisionShape(p.GEOM_BOX, halfExtents=half)
    vis = p.createVisualShape(p.GEOM_BOX, halfExtents=half, rgbaColor=rgba)
    body = p.createMultiBody(mass, col, vis, list(pos), _orn(yaw))
    p.changeDynamics(
        body, -1, lateralFriction=1.2, spinningFriction=0.002, rollingFriction=0.002,
        restitution=0.05,
        activationState=p.ACTIVATION_STATE_DISABLE_SLEEPING,
    )
    return body


def _dyn_cyl(radius, height, rgba, pos, mass: float, yaw: float = 0.0) -> int:
    col = p.createCollisionShape(p.GEOM_CYLINDER, radius=radius, height=height)
    vis = p.createVisualShape(p.GEOM_CYLINDER, radius=radius, length=height, rgbaColor=rgba)
    body = p.createMultiBody(mass, col, vis, list(pos), _orn(yaw))
    p.changeDynamics(
        body, -1, lateralFriction=1.2, spinningFriction=0.002, rollingFriction=0.002,
        restitution=0.05,
        activationState=p.ACTIVATION_STATE_DISABLE_SLEEPING,
    )
    return body


def _register(bodies, body_to_labware, specs, key, label, body, size, mass, color):
    bodies[key] = body
    body_to_labware[body] = (key, label)
    specs[key] = LabwareSpec(
        key=key, label=label, shape="box", size=size, color=color,
        mass=mass, graspable=True,
    )


def _weld(parent: int, child: int, parent_frame, child_frame=(0, 0, 0)) -> int:
    return p.createConstraint(
        parent, -1, child, -1, p.JOINT_FIXED,
        jointAxis=[0, 0, 0],
        parentFramePosition=list(parent_frame),
        childFramePosition=list(child_frame),
    )


def release_part(constraints: dict, key: str) -> bool:
    cid = constraints.pop(key, None)
    if cid is None:
        return False
    p.removeConstraint(cid)
    return True


def _add(ctx, chassis, bodies, body_to_labware, specs, constraints, *,
         suffix: str, label: str, body: int, size, mass, color, parent_frame):
    key = f"{ctx.key}__{suffix}"
    _register(bodies, body_to_labware, specs, key, label, body, size, mass, color)
    # Parts sit in cavities of the chassis (buckets in a rotor, a slide in a
    # stage, a waste bin under a hood) that the chassis' solid proxy box does
    # not model. Without this filter they spawn 10-38 cm deep inside it and
    # the contact solver fights the weld: assemblies jitter, break loose and
    # fling parts metres across the room (measured in the mobile lab).
    p.setCollisionFilterPair(chassis, body, -1, -1, 0)
    constraints[key] = _weld(chassis, body, parent_frame)
    return key


def _parts_centrifuge(ctx, chassis, bodies, b2l, specs, cons) -> list[str]:
    keys = []
    r = max(ctx.sx, ctx.sy) * 0.42
    # Lid (closed on top — detachable)
    lid_z = ctx.z + ctx.sz / 2 + 0.01
    lid = _dyn_cyl(r + 0.01, 0.03, (0.18, 0.20, 0.22, 1.0),
                   [ctx.x, ctx.y, lid_z], mass=0.35, yaw=ctx.yaw)
    keys.append(_add(ctx, chassis, bodies, b2l, specs, cons,
                     suffix="lid", label="centrifuge lid", body=lid,
                     size=((r + 0.01) * 2, (r + 0.01) * 2, 0.03), mass=0.35,
                     color=(0.18, 0.20, 0.22, 1.0),
                     parent_frame=[0.0, 0.0, ctx.sz / 2 + 0.01]))
    # Four swing buckets
    for i, ang in enumerate((45, 135, 225, 315)):
        rad = math.radians(ang) + ctx.yaw
        lx = math.cos(rad) * r * 0.55
        ly = math.sin(rad) * r * 0.55
        bz = ctx.z + ctx.sz * 0.05
        bucket = _dyn_box([0.035, 0.022, 0.018], (0.55, 0.58, 0.62, 1.0),
                          [ctx.x + lx, ctx.y + ly, bz], mass=0.08, yaw=rad)
        keys.append(_add(ctx, chassis, bodies, b2l, specs, cons,
                         suffix=f"bucket_{i}", label=f"swing bucket {i}",
                         body=bucket, size=(0.07, 0.044, 0.036), mass=0.08,
                         color=(0.55, 0.58, 0.62, 1.0),
                         parent_frame=[lx, ly, bz - ctx.z]))
    return keys


def _parts_thermocycler(ctx, chassis, bodies, b2l, specs, cons) -> list[str]:
    keys = []
    # Heated lid (ajar / liftable)
    lid = _dyn_box([ctx.sx * 0.38, 0.02, ctx.sz * 0.30], (0.55, 0.56, 0.58, 1.0),
                   [ctx.x, ctx.y + ctx.sy * 0.28, ctx.z + ctx.sz * 0.55],
                   mass=0.55, yaw=ctx.yaw)
    keys.append(_add(ctx, chassis, bodies, b2l, specs, cons,
                     suffix="lid", label="thermocycler lid", body=lid,
                     size=(ctx.sx * 0.76, 0.04, ctx.sz * 0.60), mass=0.55,
                     color=(0.55, 0.56, 0.58, 1.0),
                     parent_frame=[0.0, ctx.sy * 0.28, ctx.sz * 0.55]))
    # Plate on block
    pz = ctx.z + ctx.sz / 2 + 0.02
    plate = _dyn_box([0.06385, 0.04275, 0.011], (0.90, 0.92, 0.95, 1.0),
                     [ctx.x, ctx.y - ctx.sy * 0.02, pz], mass=0.06, yaw=ctx.yaw)
    keys.append(_add(ctx, chassis, bodies, b2l, specs, cons,
                     suffix="plate", label="PCR plate", body=plate,
                     size=(0.1277, 0.0855, 0.022), mass=0.06,
                     color=(0.90, 0.92, 0.95, 1.0),
                     parent_frame=[0.0, -ctx.sy * 0.02, ctx.sz / 2 + 0.02]))
    return keys


def _parts_plate_reader(ctx, chassis, bodies, b2l, specs, cons) -> list[str]:
    px, py = _rot(0.0, -ctx.sy / 2 + 0.05, ctx.yaw)
    plate = _dyn_box([0.06385, 0.04275, 0.011], (0.88, 0.90, 0.94, 1.0),
                     [ctx.x + px, ctx.y + py, ctx.z - ctx.sz * 0.05 + 0.015],
                     mass=0.06, yaw=ctx.yaw)
    return [_add(ctx, chassis, bodies, b2l, specs, cons,
                 suffix="plate", label="reader plate", body=plate,
                 size=(0.1277, 0.0855, 0.022), mass=0.06,
                 color=(0.88, 0.90, 0.94, 1.0),
                 parent_frame=[px, py, -ctx.sz * 0.05 + 0.015])]


def _parts_liquid_handler(ctx, chassis, bodies, b2l, specs, cons) -> list[str]:
    keys = []
    deck_z = ctx.z - ctx.sz / 2 + 0.08
    slots = [(-0.12, -0.08), (0.0, -0.08), (0.12, -0.08)]
    for i, (lx, ly) in enumerate(slots):
        if abs(lx) > ctx.sx * 0.4:
            continue
        wx, wy = _rot(lx, ly, ctx.yaw)
        tip = _dyn_box([0.055, 0.038, 0.028], (0.95, 0.85, 0.25, 1.0),
                       [ctx.x + wx, ctx.y + wy, deck_z + 0.03], mass=0.12, yaw=ctx.yaw)
        keys.append(_add(ctx, chassis, bodies, b2l, specs, cons,
                         suffix=f"tiprack_{i}", label=f"deck tip rack {i}",
                         body=tip, size=(0.11, 0.076, 0.056), mass=0.12,
                         color=(0.95, 0.85, 0.25, 1.0),
                         parent_frame=[lx, ly, deck_z + 0.03 - ctx.z]))
    # One SBS plate
    wx, wy = _rot(0.0, 0.08, ctx.yaw)
    plate = _dyn_box([0.06385, 0.04275, 0.011], (0.90, 0.92, 0.95, 1.0),
                     [ctx.x + wx, ctx.y + wy, deck_z + 0.015], mass=0.06, yaw=ctx.yaw)
    keys.append(_add(ctx, chassis, bodies, b2l, specs, cons,
                     suffix="plate", label="deck plate", body=plate,
                     size=(0.1277, 0.0855, 0.022), mass=0.06,
                     color=(0.90, 0.92, 0.95, 1.0),
                     parent_frame=[0.0, 0.08, deck_z + 0.015 - ctx.z]))
    return keys


def _parts_enclosure(ctx, chassis, bodies, b2l, specs, cons) -> list[str]:
    """BSC / hood work surface clutter that is removable."""
    keys = []
    work_z = ctx.z - ctx.sz / 2 + 0.18
    tip = _dyn_box([0.055, 0.038, 0.028], (0.25, 0.60, 0.40, 1.0),
                   [ctx.x - ctx.sx * 0.2, ctx.y - ctx.sy * 0.1, work_z + 0.03],
                   mass=0.12, yaw=ctx.yaw)
    keys.append(_add(ctx, chassis, bodies, b2l, specs, cons,
                     suffix="tipbox", label="BSC tip box", body=tip,
                     size=(0.11, 0.076, 0.056), mass=0.12,
                     color=(0.25, 0.60, 0.40, 1.0),
                     parent_frame=[-ctx.sx * 0.2, -ctx.sy * 0.1, work_z + 0.03 - ctx.z]))
    waste = _dyn_cyl(0.04, 0.12, (0.92, 0.55, 0.12, 1.0),
                     [ctx.x + ctx.sx * 0.25, ctx.y - ctx.sy * 0.15, work_z + 0.06],
                     mass=0.25, yaw=ctx.yaw)
    keys.append(_add(ctx, chassis, bodies, b2l, specs, cons,
                     suffix="waste", label="BSC waste cup", body=waste,
                     size=(0.08, 0.08, 0.12), mass=0.25,
                     color=(0.92, 0.55, 0.12, 1.0),
                     parent_frame=[ctx.sx * 0.25, -ctx.sy * 0.15, work_z + 0.06 - ctx.z]))
    return keys


def _parts_cold_or_chamber(ctx, chassis, bodies, b2l, specs, cons) -> list[str]:
    box = _dyn_box([0.05, 0.04, 0.035], (0.20, 0.45, 0.85, 1.0),
                   [ctx.x, ctx.y, ctx.z + ctx.sz * 0.1], mass=0.4, yaw=ctx.yaw)
    return [_add(ctx, chassis, bodies, b2l, specs, cons,
                 suffix="cryobox", label="sample box", body=box,
                 size=(0.10, 0.08, 0.07), mass=0.4,
                 color=(0.20, 0.45, 0.85, 1.0),
                 parent_frame=[0.0, 0.0, ctx.sz * 0.1])]


def _parts_bath(ctx, chassis, bodies, b2l, specs, cons) -> list[str]:
    rack = _dyn_box([0.08, 0.05, 0.03], (0.75, 0.78, 0.80, 1.0),
                    [ctx.x, ctx.y, ctx.z + ctx.sz * 0.2], mass=0.2, yaw=ctx.yaw)
    return [_add(ctx, chassis, bodies, b2l, specs, cons,
                 suffix="float_rack", label="bath rack", body=rack,
                 size=(0.16, 0.10, 0.06), mass=0.2,
                 color=(0.75, 0.78, 0.80, 1.0),
                 parent_frame=[0.0, 0.0, ctx.sz * 0.2])]


def _parts_hotplate(ctx, chassis, bodies, b2l, specs, cons) -> list[str]:
    beaker = _dyn_cyl(0.035, 0.10, (0.85, 0.90, 0.95, 0.7),
                      [ctx.x, ctx.y, ctx.z + ctx.sz / 2 + 0.06], mass=0.18, yaw=ctx.yaw)
    return [_add(ctx, chassis, bodies, b2l, specs, cons,
                 suffix="beaker", label="beaker", body=beaker,
                 size=(0.07, 0.07, 0.10), mass=0.18,
                 color=(0.85, 0.90, 0.95, 0.7),
                 parent_frame=[0.0, 0.0, ctx.sz / 2 + 0.06])]


def _parts_shaker(ctx, chassis, bodies, b2l, specs, cons) -> list[str]:
    flask = _dyn_cyl(0.04, 0.12, (0.90, 0.92, 0.95, 0.8),
                     [ctx.x, ctx.y, ctx.z + ctx.sz / 2 + 0.08], mass=0.22, yaw=ctx.yaw)
    return [_add(ctx, chassis, bodies, b2l, specs, cons,
                 suffix="flask", label="shaker flask", body=flask,
                 size=(0.08, 0.08, 0.12), mass=0.22,
                 color=(0.90, 0.92, 0.95, 0.8),
                 parent_frame=[0.0, 0.0, ctx.sz / 2 + 0.08])]


def _parts_heat_block(ctx, chassis, bodies, b2l, specs, cons) -> list[str]:
    keys = []
    for i, dx in enumerate((-0.03, 0.0, 0.03)):
        wx, wy = _rot(dx, 0.0, ctx.yaw)
        tube = _dyn_cyl(0.006, 0.05, (0.15, 0.45, 0.85, 1.0),
                        [ctx.x + wx, ctx.y + wy, ctx.z + ctx.sz * 0.35],
                        mass=0.02, yaw=ctx.yaw)
        keys.append(_add(ctx, chassis, bodies, b2l, specs, cons,
                         suffix=f"tube_{i}", label=f"block tube {i}",
                         body=tube, size=(0.012, 0.012, 0.05), mass=0.02,
                         color=(0.15, 0.45, 0.85, 1.0),
                         parent_frame=[dx, 0.0, ctx.sz * 0.35]))
    return keys


def _parts_pipette(ctx, chassis, bodies, b2l, specs, cons) -> list[str]:
    keys = []
    for i, (dx, col, hz, mass, label) in enumerate((
        (-0.04, (0.95, 0.75, 0.15, 1.0), 0.18, 0.06, "P20"),
        (0.0, (0.85, 0.25, 0.20, 1.0), 0.22, 0.07, "P200"),
        (0.04, (0.15, 0.45, 0.85, 1.0), 0.26, 0.08, "P1000"),
    )):
        if abs(dx) > ctx.sx * 0.45:
            continue
        wx, wy = _rot(dx, 0.0, ctx.yaw)
        pip = _dyn_cyl(0.010, hz, col,
                       [ctx.x + wx, ctx.y + wy, ctx.z + ctx.sz * 0.1],
                       mass=mass, yaw=ctx.yaw)
        keys.append(_add(ctx, chassis, bodies, b2l, specs, cons,
                         suffix=f"pipette_{i}", label=label, body=pip,
                         size=(0.02, 0.02, hz), mass=mass, color=col,
                         parent_frame=[dx, 0.0, ctx.sz * 0.1]))
    return keys


def _parts_balance(ctx, chassis, bodies, b2l, specs, cons) -> list[str]:
    boat = _dyn_box([0.04, 0.03, 0.008], (0.92, 0.92, 0.90, 1.0),
                    [ctx.x, ctx.y + ctx.sy * 0.08, ctx.z + ctx.sz / 2 + 0.025],
                    mass=0.02, yaw=ctx.yaw)
    return [_add(ctx, chassis, bodies, b2l, specs, cons,
                 suffix="boat", label="weigh boat", body=boat,
                 size=(0.08, 0.06, 0.016), mass=0.02,
                 color=(0.92, 0.92, 0.90, 1.0),
                 parent_frame=[0.0, ctx.sy * 0.08, ctx.sz / 2 + 0.025])]


def _parts_imaging(ctx, chassis, bodies, b2l, specs, cons) -> list[str]:
    blob = ctx.key.lower()
    # Automated CE: ScreenTape / gel cartridge is the loadable consumable.
    if any(t in blob for t in (
        "tapestation", "tape_station", "qiaxcel", "femto", "proteoanalyzer",
        "fragment_analyzer", "bioanalyzer", "bluepippin",
    )):
        tape = _dyn_box([0.045, 0.004, 0.055], (0.45, 0.75, 0.50, 1.0),
                        [ctx.x + ctx.sx * 0.15, ctx.y - ctx.sy * 0.15,
                         ctx.z + ctx.sz / 2 + 0.02],
                        mass=0.03, yaw=ctx.yaw)
        plate = _dyn_box([0.06385, 0.04275, 0.011], (0.90, 0.92, 0.95, 1.0),
                         [ctx.x - ctx.sx * 0.15, ctx.y - ctx.sy * 0.10,
                          ctx.z + ctx.sz / 2 + 0.02],
                         mass=0.06, yaw=ctx.yaw)
        return [
            _add(ctx, chassis, bodies, b2l, specs, cons,
                 suffix="screentape", label="ScreenTape cassette", body=tape,
                 size=(0.09, 0.008, 0.11), mass=0.03,
                 color=(0.45, 0.75, 0.50, 1.0),
                 parent_frame=[ctx.sx * 0.15, -ctx.sy * 0.15, ctx.sz / 2 + 0.02]),
            _add(ctx, chassis, bodies, b2l, specs, cons,
                 suffix="plate", label="sample plate", body=plate,
                 size=(0.1277, 0.0855, 0.022), mass=0.06,
                 color=(0.90, 0.92, 0.95, 1.0),
                 parent_frame=[-ctx.sx * 0.15, -ctx.sy * 0.10, ctx.sz / 2 + 0.02]),
        ]
    slide = _dyn_box([0.038, 0.012, 0.002], (0.85, 0.90, 0.95, 0.7),
                     [ctx.x, ctx.y, ctx.z - ctx.sz * 0.1 + 0.02],
                     mass=0.01, yaw=ctx.yaw)
    return [_add(ctx, chassis, bodies, b2l, specs, cons,
                 suffix="slide", label="microscope slide", body=slide,
                 size=(0.076, 0.024, 0.004), mass=0.01,
                 color=(0.85, 0.90, 0.95, 0.7),
                 parent_frame=[0.0, 0.0, -ctx.sz * 0.1 + 0.02])]


def _parts_rack(ctx, chassis, bodies, b2l, specs, cons) -> list[str]:
    box = _dyn_box([0.06, 0.045, 0.04], (0.55, 0.40, 0.25, 1.0),
                   [ctx.x, ctx.y, ctx.z], mass=0.5, yaw=ctx.yaw)
    return [_add(ctx, chassis, bodies, b2l, specs, cons,
                 suffix="box", label="shelf box", body=box,
                 size=(0.12, 0.09, 0.08), mass=0.5,
                 color=(0.55, 0.40, 0.25, 1.0),
                 parent_frame=[0.0, 0.0, 0.0])]


def _parts_benchtop(ctx, chassis, bodies, b2l, specs, cons) -> list[str]:
    keys = []
    lid = _dyn_box([ctx.sx * 0.35, ctx.sy * 0.35, 0.015], (0.70, 0.72, 0.75, 1.0),
                   [ctx.x, ctx.y - ctx.sy * 0.05, ctx.z + ctx.sz / 2 + 0.02],
                   mass=0.25, yaw=ctx.yaw)
    keys.append(_add(ctx, chassis, bodies, b2l, specs, cons,
                     suffix="lid", label="instrument lid", body=lid,
                     size=(ctx.sx * 0.7, ctx.sy * 0.7, 0.03), mass=0.25,
                     color=(0.70, 0.72, 0.75, 1.0),
                     parent_frame=[0.0, -ctx.sy * 0.05, ctx.sz / 2 + 0.02]))
    plate = _dyn_box([0.06385, 0.04275, 0.011], (0.90, 0.92, 0.95, 1.0),
                     [ctx.x, ctx.y - ctx.sy * 0.05, ctx.z + ctx.sz / 2 + 0.04],
                     mass=0.06, yaw=ctx.yaw)
    keys.append(_add(ctx, chassis, bodies, b2l, specs, cons,
                     suffix="plate", label="load plate", body=plate,
                     size=(0.1277, 0.0855, 0.022), mass=0.06,
                     color=(0.90, 0.92, 0.95, 1.0),
                     parent_frame=[0.0, -ctx.sy * 0.05, ctx.sz / 2 + 0.04]))
    return keys


_FAMILY_PARTS = {
    "centrifuge": _parts_centrifuge,
    "thermocycler": _parts_thermocycler,
    "plate_reader": _parts_plate_reader,
    "liquid_handler": _parts_liquid_handler,
    "enclosure": _parts_enclosure,
    "cold_storage": _parts_cold_or_chamber,
    "chamber": _parts_cold_or_chamber,
    "bath": _parts_bath,
    "hotplate": _parts_hotplate,
    "shaker": _parts_shaker,
    "vortex": _parts_shaker,
    "heat_block": _parts_heat_block,
    "pipette": _parts_pipette,
    "balance": _parts_balance,
    "imaging": _parts_imaging,
    "rack": _parts_rack,
    "automation": _parts_liquid_handler,
    "benchtop": _parts_benchtop,
    "sink": None,
}


def dress_detachable_parts(
    ctx: _Ctx,
    chassis_body: int,
    *,
    bodies: dict,
    body_to_labware: dict,
    specs: dict,
    constraints: dict,
    family: str | None = None,
) -> dict[str, Any]:
    """Attach family-specific removable parts welded to ``chassis_body``."""
    fam = family or ctx.family
    fn = _FAMILY_PARTS.get(fam, _parts_benchtop)
    if fn is None:
        return {"family": fam, "parts": [], "n": 0}
    keys = fn(ctx, chassis_body, bodies, body_to_labware, specs, constraints)
    return {"family": fam, "parts": keys, "n": len(keys)}
