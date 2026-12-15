"""Bench-top tools & consumables — pipettes, Kimwipes, gloves, Parafilm, etc.

Catalog already lists these IDs; this module gives them recognizable silhouettes
and denser scatter so prep benches read like a wet lab, not empty islands.
"""
from __future__ import annotations

import math
from typing import Callable

import pybullet as p

from .instrument_detail import (
    _Ctx,
    _col_box,
    _orn,
    _rot,
    _shell,
    _vis_box,
    _vis_cyl,
)

# Always place on prep / shared even when zone caps are tight.
BENCH_ESSENTIALS: tuple[str, ...] = (
    "kimwipe_dispenser",
    "parafilm_dispenser",
    "glove_dispenser_triple",
    "multichannel_pipette_stand",
    "serological_pipet_aid",
    "pipette_controller_aid",
    "multichannel_electronic",
    "ice_pan_station",
    "weighing_boat_dispenser",
    "bottle_top_dispenser_stand",
)

SUPPORT_ESSENTIALS: tuple[str, ...] = (
    "tip_waste_station",
    "sharps_container_station",
    "ppe_dispenser",
)


def _kimwipe_dispenser(ctx: _Ctx):
    """Blue Kimwipe carton with white tissue flap (reads as a tissue box)."""
    body = _shell(ctx, (0.28, 0.48, 0.78, 1.0))
    # top opening slot
    _vis_box([ctx.sx * 0.32, ctx.sy * 0.18, 0.008], (0.12, 0.18, 0.28, 1.0),
             [ctx.x, ctx.y, ctx.z + ctx.sz * 0.48], ctx.yaw)
    # crumpled white tissue puff
    px, py = _rot(0.0, -ctx.sy * 0.05, ctx.yaw)
    _vis_box([ctx.sx * 0.22, 0.03, 0.05], (0.97, 0.97, 0.98, 1.0),
             [ctx.x + px, ctx.y + py, ctx.z + ctx.sz * 0.55], ctx.yaw)
    _vis_box([ctx.sx * 0.18, 0.04, 0.03], (0.94, 0.94, 0.96, 1.0),
             [ctx.x + px, ctx.y + py + 0.01, ctx.z + ctx.sz * 0.58], ctx.yaw)
    # white brand band
    fx, fy = _rot(0.0, -ctx.sy * 0.48, ctx.yaw)
    _vis_box([ctx.sx * 0.40, 0.008, ctx.sz * 0.18], (0.95, 0.95, 0.98, 1.0),
             [ctx.x + fx, ctx.y + fy, ctx.z], ctx.yaw)
    return body, {"approach": "side_pull", "consumable": "kimwipe"}


def _parafilm_dispenser(ctx: _Ctx):
    """Cardboard roll dispenser with green Parafilm spool."""
    body = _shell(ctx, (0.72, 0.58, 0.38, 1.0))
    r = min(ctx.sx, ctx.sy) * 0.28
    _vis_cyl(r, ctx.sx * 0.55, (0.25, 0.55, 0.35, 1.0),
             [ctx.x, ctx.y, ctx.z + ctx.sz * 0.05], ctx.yaw + math.pi / 2)
    _vis_box([0.01, ctx.sy * 0.35, ctx.sz * 0.35], (0.55, 0.45, 0.30, 1.0),
             [ctx.x + ctx.sx * 0.35, ctx.y, ctx.z], ctx.yaw)
    return body, {"approach": "roll_pull", "consumable": "parafilm"}


def _glove_dispenser_triple(ctx: _Ctx):
    """Wall/bench triple glove box (S/M/L color-coded)."""
    body = _shell(ctx, (0.88, 0.88, 0.90, 1.0))
    colors = (
        (0.85, 0.55, 0.20, 1.0),  # S orange
        (0.25, 0.55, 0.85, 1.0),  # M blue
        (0.35, 0.70, 0.40, 1.0),  # L green
    )
    for i, col in enumerate(colors):
        lx = (i - 1) * ctx.sx * 0.28
        wx, wy = _rot(lx, 0.0, ctx.yaw)
        _vis_box([ctx.sx * 0.12, ctx.sy * 0.35, ctx.sz * 0.35], col,
                 [ctx.x + wx, ctx.y + wy, ctx.z], ctx.yaw)
        # oval pull opening
        ox, oy = _rot(lx, -ctx.sy * 0.32, ctx.yaw)
        _vis_cyl(0.025, 0.01, (0.12, 0.12, 0.14, 1.0),
                 [ctx.x + ox, ctx.y + oy, ctx.z], ctx.yaw)
    return body, {"approach": "pull_opening", "consumable": "nitrile_glove"}


def _pipette_stand(ctx: _Ctx):
    """Linear pipette carousel: P20 / P200 / P1000 color coding."""
    body = _shell(ctx, (0.18, 0.20, 0.22, 1.0))
    colors = (
        (0.95, 0.75, 0.15, 1.0),  # yellow P20
        (0.85, 0.25, 0.20, 1.0),  # red P200
        (0.15, 0.45, 0.85, 1.0),  # blue P1000
    )
    for i, col in enumerate(colors):
        lx = (i - 1) * min(0.05, ctx.sx * 0.38)
        wx, wy = _rot(lx, 0.0, ctx.yaw)
        # body shaft
        _vis_cyl(0.011, ctx.sz * 0.62, col,
                 [ctx.x + wx, ctx.y + wy, ctx.z + ctx.sz * 0.08], ctx.yaw)
        # plunger button
        _vis_cyl(0.013, 0.018, (0.92, 0.92, 0.94, 1.0),
                 [ctx.x + wx, ctx.y + wy, ctx.z + ctx.sz * 0.48], ctx.yaw)
        # volume window
        _vis_box([0.012, 0.006, 0.022], (0.15, 0.16, 0.18, 1.0),
                 [ctx.x + wx, ctx.y + wy - 0.012, ctx.z + ctx.sz * 0.25], ctx.yaw)
        # tip cone
        _vis_cyl(0.005, 0.04, (0.90, 0.90, 0.85, 1.0),
                 [ctx.x + wx, ctx.y + wy, ctx.z - ctx.sz * 0.32], ctx.yaw)
    return body, {"approach": "side_grasp", "consumable": "pipette"}


def _serological_aid(ctx: _Ctx):
    """Motorized serological pipet controller (gun)."""
    body = _shell(ctx, (0.25, 0.28, 0.32, 1.0))
    _vis_cyl(0.022, ctx.sz * 0.55, (0.20, 0.55, 0.85, 1.0),
             [ctx.x, ctx.y, ctx.z], ctx.yaw)
    _vis_box([0.035, 0.05, 0.04], (0.15, 0.16, 0.18, 1.0),
             [ctx.x, ctx.y, ctx.z + ctx.sz * 0.35], ctx.yaw)
    # glass pipet stub
    _vis_cyl(0.005, ctx.sz * 0.45, (0.85, 0.90, 0.95, 0.7),
             [ctx.x, ctx.y, ctx.z - ctx.sz * 0.35], ctx.yaw)
    return body, {"approach": "handle_grasp", "consumable": "serological"}


def _pipette_controller(ctx: _Ctx):
    return _serological_aid(ctx)


def _multichannel_electronic(ctx: _Ctx):
    """8-channel electronic pipette resting on stand."""
    body = _shell(ctx, (0.90, 0.91, 0.92, 1.0))
    # head bar
    _vis_box([ctx.sx * 0.38, 0.02, 0.025], (0.20, 0.45, 0.75, 1.0),
             [ctx.x, ctx.y, ctx.z + ctx.sz * 0.15], ctx.yaw)
    for i in range(8):
        lx = (i - 3.5) * 0.018
        if abs(lx) > ctx.sx * 0.4:
            continue
        wx, wy = _rot(lx, 0.0, ctx.yaw)
        _vis_cyl(0.0035, 0.05, (0.88, 0.88, 0.82, 1.0),
                 [ctx.x + wx, ctx.y + wy, ctx.z - ctx.sz * 0.15], ctx.yaw)
    _vis_box([0.03, 0.04, 0.08], (0.15, 0.16, 0.18, 1.0),
             [ctx.x, ctx.y, ctx.z + ctx.sz * 0.35], ctx.yaw)
    return body, {"approach": "handle_grasp", "consumable": "multichannel"}


def _ice_pan(ctx: _Ctx):
    """White styrofoam ice pan with blue ice bricks."""
    body = _shell(ctx, (0.95, 0.95, 0.96, 1.0))
    _vis_box([ctx.sx * 0.38, ctx.sy * 0.35, 0.02], (0.55, 0.72, 0.90, 1.0),
             [ctx.x, ctx.y, ctx.z + ctx.sz * 0.15], ctx.yaw)
    for i in range(3):
        lx = (i - 1) * ctx.sx * 0.22
        wx, wy = _rot(lx, 0.0, ctx.yaw)
        _vis_box([0.04, 0.05, 0.025], (0.70, 0.85, 0.95, 1.0),
                 [ctx.x + wx, ctx.y + wy, ctx.z + ctx.sz * 0.25], ctx.yaw)
    return body, {"approach": "top_open", "consumable": "ice"}


def _weighing_boat_dispenser(ctx: _Ctx):
    """Stack dispenser for plastic weighing boats."""
    body = _shell(ctx, (0.85, 0.86, 0.88, 1.0))
    for i in range(4):
        fz = -0.25 + i * 0.18
        _vis_box([ctx.sx * 0.30, ctx.sy * 0.28, 0.008], (0.92, 0.92, 0.90, 1.0),
                 [ctx.x, ctx.y, ctx.z + ctx.sz * fz], ctx.yaw)
    return body, {"approach": "front_pull", "consumable": "weigh_boat"}


def _bottle_top_dispenser(ctx: _Ctx):
    """Reagent bottle + bottle-top dispenser plunger."""
    body = _shell(ctx, (0.15, 0.45, 0.30, 1.0))
    r = min(ctx.sx, ctx.sy) * 0.35
    _vis_cyl(r, ctx.sz * 0.55, (0.20, 0.50, 0.35, 0.85),
             [ctx.x, ctx.y, ctx.z - ctx.sz * 0.1], ctx.yaw)
    _vis_cyl(r * 0.55, 0.06, (0.85, 0.85, 0.88, 1.0),
             [ctx.x, ctx.y, ctx.z + ctx.sz * 0.25], ctx.yaw)
    _vis_cyl(0.008, ctx.sz * 0.35, (0.55, 0.58, 0.62, 1.0),
             [ctx.x, ctx.y, ctx.z + ctx.sz * 0.40], ctx.yaw)
    return body, {"approach": "plunger", "consumable": "dispenser"}


def _tip_waste(ctx: _Ctx):
    """Orange tip-waste / biohazard side station."""
    body = _shell(ctx, (0.92, 0.55, 0.12, 1.0))
    _vis_cyl(min(ctx.sx, ctx.sy) * 0.35, 0.04, (0.15, 0.15, 0.16, 1.0),
             [ctx.x, ctx.y, ctx.z + ctx.sz * 0.35], ctx.yaw)
    _vis_box([0.06, 0.01, 0.05], (0.95, 0.85, 0.10, 1.0),
             [ctx.x, ctx.y - ctx.sy * 0.4, ctx.z], ctx.yaw)
    return body, {"approach": "top_drop", "consumable": "tip_waste"}


def _ppe_dispenser(ctx: _Ctx):
    """Tall PPE / coat / sleeve dispenser cabinet."""
    body = _shell(ctx, (0.88, 0.89, 0.90, 1.0))
    for i in range(3):
        fz = -0.3 + i * 0.3
        _vis_box([ctx.sx * 0.38, 0.01, ctx.sz * 0.12], (0.70, 0.72, 0.75, 1.0),
                 [ctx.x, ctx.y - ctx.sy * 0.4, ctx.z + ctx.sz * fz], ctx.yaw)
    return body, {"approach": "front_pull", "consumable": "ppe"}


def _sharps(ctx: _Ctx):
    body = _shell(ctx, (0.92, 0.55, 0.12, 1.0))
    _vis_box([ctx.sx * 0.25, ctx.sy * 0.25, 0.02], (0.15, 0.15, 0.16, 1.0),
             [ctx.x, ctx.y, ctx.z + ctx.sz * 0.4], ctx.yaw)
    _vis_box([0.05, 0.01, 0.04], (0.95, 0.85, 0.10, 1.0),
             [ctx.x, ctx.y - ctx.sy * 0.4, ctx.z], ctx.yaw)
    return body, {"approach": "top_slot", "consumable": "sharps"}


SPECIALISTS: dict[str, Callable[[_Ctx], tuple[int, dict]]] = {
    "kimwipe_dispenser": _kimwipe_dispenser,
    "parafilm_dispenser": _parafilm_dispenser,
    "glove_dispenser_triple": _glove_dispenser_triple,
    "multichannel_pipette_stand": _pipette_stand,
    "serological_pipet_aid": _serological_aid,
    "pipette_controller_aid": _pipette_controller,
    "multichannel_electronic": _multichannel_electronic,
    "ice_pan_station": _ice_pan,
    "weighing_boat_dispenser": _weighing_boat_dispenser,
    "bottle_top_dispenser_stand": _bottle_top_dispenser,
    "tip_waste_station": _tip_waste,
    "ppe_dispenser": _ppe_dispenser,
    "sharps_container_station": _sharps,
    "sharps_mailback_kiosk": _sharps,
}


def _dyn_box(half, rgba, pos, mass: float) -> int:
    col = p.createCollisionShape(p.GEOM_BOX, halfExtents=half)
    vis = p.createVisualShape(p.GEOM_BOX, halfExtents=half, rgbaColor=rgba)
    body = p.createMultiBody(mass, col, vis, list(pos))
    p.changeDynamics(
        body, -1, lateralFriction=1.2, spinningFriction=0.002, rollingFriction=0.002,
        restitution=0.05,
        activationState=p.ACTIVATION_STATE_DISABLE_SLEEPING,
    )
    return body


def _dyn_cyl(radius, height, rgba, pos, mass: float) -> int:
    col = p.createCollisionShape(p.GEOM_CYLINDER, radius=radius, height=height)
    vis = p.createVisualShape(p.GEOM_CYLINDER, radius=radius, length=height, rgbaColor=rgba)
    body = p.createMultiBody(mass, col, vis, list(pos))
    p.changeDynamics(
        body, -1, lateralFriction=1.2, spinningFriction=0.002, rollingFriction=0.002,
        restitution=0.05,
        activationState=p.ACTIVATION_STATE_DISABLE_SLEEPING,
    )
    return body


_PIPETTE_SLOTS = (
    # dx, color, length_m, mass_kg, label
    (-0.032, (0.95, 0.75, 0.15, 1.0), 0.20, 0.06, "P20 pipette"),
    (0.0, (0.85, 0.25, 0.20, 1.0), 0.24, 0.07, "P200 pipette"),
    (0.032, (0.15, 0.45, 0.85, 1.0), 0.28, 0.08, "P1000 pipette"),
)


def _dyn_pipette_stand_with_slots(
    pos,
    *,
    bodies: dict,
    body_to_labware: dict,
    specs: dict,
    constraints: dict,
    key_prefix: str,
) -> int:
    """Stand base + 3 independent pipettes held by FIXED constraints.

    ``release_pipette(constraints, key)`` removes the weld so one pipette
    can be grasped alone; the stand and siblings stay put.
    """
    x, y, z = pos
    stand = _dyn_box([0.055, 0.04, 0.045], (0.18, 0.20, 0.22, 1.0), [x, y, z], mass=0.25)
    _register(bodies, body_to_labware, specs, f"{key_prefix}_pipette_stand",
              "pipette stand", stand, (0.11, 0.08, 0.09), 0.25,
              (0.18, 0.20, 0.22, 1.0))

    for j, (dx, col, hz, mass, label) in enumerate(_PIPETTE_SLOTS):
        pip_pos = [x + dx, y, z + 0.045 + hz / 2]
        pip = _dyn_cyl(0.010, hz, col, pip_pos, mass=mass)
        # button tip
        _vis = p.createVisualShape(
            p.GEOM_CYLINDER, radius=0.012, length=0.014, rgbaColor=(0.92, 0.92, 0.94, 1.0),
        )
        p.createMultiBody(0, -1, _vis, [pip_pos[0], pip_pos[1], pip_pos[2] + hz / 2 + 0.007])
        key = f"{key_prefix}_pipette_{j}"
        _register(bodies, body_to_labware, specs, key, label, pip,
                  (0.02, 0.02, hz), mass, col)
        # FIXED weld: pipette child frame at base sits in stand socket
        cid = p.createConstraint(
            stand, -1, pip, -1, p.JOINT_FIXED,
            jointAxis=[0, 0, 0],
            parentFramePosition=[dx, 0.0, 0.045],
            childFramePosition=[0.0, 0.0, -hz / 2],
        )
        constraints[key] = cid
    return stand


def release_pipette(constraints: dict, key: str) -> bool:
    """Break stand weld so ``key`` becomes a free graspable pipette."""
    from .instrument_parts import release_part
    return release_part(constraints, key)


def _register(bodies, body_to_labware, specs, key, label, body, size, mass, color):
    from ..config import LabwareSpec
    bodies[key] = body
    body_to_labware[body] = (key, label)
    specs[key] = LabwareSpec(
        key=key, label=label, shape="box", size=size, color=color,
        mass=mass, graspable=True,
    )


def scatter_physical_bench_tools(
    *,
    bodies: dict,
    body_to_labware: dict,
    specs: dict,
    zones: dict,
    th: float,
    rng,
    constraints: dict | None = None,
) -> dict:
    """Spawn *dynamic* graspable consumables on bench lips (real physics)."""
    constraints = constraints if constraints is not None else {}
    clutter_zones = ("prep_bench", "shared_instruments", "bsc", "imaging")
    spawned: list[str] = []
    for zkey in clutter_zones:
        if zkey not in zones:
            continue
        ox, oy = zones[zkey]["origin_m"]
        zw, zd = zones[zkey]["size_m"]
        # Keep tools inset from the aisle so they settle on the deck.
        # Prep faces the main corridor — use a deeper lip so dynamic tip boxes
        # cannot rest near the AMR free band (y≈2.9).
        depth = min(0.95, zd * 0.55) if zkey == "prep_bench" else min(0.75, zd * 0.45)
        n = 4 if zkey == "prep_bench" else 2
        for i in range(n):
            x = ox + 0.55 + i * min(1.15, max(0.75, (zw - 1.2) / max(n - 1, 1)))
            y = oy + depth - 0.08
            pref = f"{zkey}_tool_{i}"

            tip_c = (0.95, 0.85, 0.25, 1.0) if i % 2 == 0 else (0.25, 0.60, 0.40, 1.0)
            hx, hy, hz = 0.055, 0.038, 0.028
            bid = _dyn_box([hx, hy, hz], tip_c, [x, y, th + hz + 0.002], mass=0.12)
            _register(bodies, body_to_labware, specs, f"{pref}_tipbox",
                      "tip box", bid, (hx * 2, hy * 2, hz * 2), 0.12, tip_c)
            spawned.append(f"{pref}_tipbox")

            _dyn_pipette_stand_with_slots(
                [x + 0.16, y, th + 0.045 + 0.002],
                bodies=bodies, body_to_labware=body_to_labware, specs=specs,
                constraints=constraints, key_prefix=pref,
            )
            spawned.append(f"{pref}_pipette_stand")
            spawned.extend([f"{pref}_pipette_{j}" for j in range(3)])

            # Loose single pipette (already free — no stand weld)
            if i == 0:
                pip = _dyn_cyl(0.012, 0.22, (0.15, 0.45, 0.85, 1.0),
                               [x + 0.30, y - 0.05, th + 0.12], mass=0.08)
                _register(bodies, body_to_labware, specs, f"{pref}_pipette_loose",
                          "P1000 pipette", pip, (0.024, 0.024, 0.22), 0.08,
                          (0.15, 0.45, 0.85, 1.0))
                spawned.append(f"{pref}_pipette_loose")

            kx, ky, kz = 0.065, 0.05, 0.055
            kim = _dyn_box([kx, ky, kz], (0.32, 0.52, 0.78, 1.0),
                           [x - 0.16, y, th + kz + 0.002], mass=0.18)
            _register(bodies, body_to_labware, specs, f"{pref}_kimwipe",
                      "Kimwipe box", kim, (kx * 2, ky * 2, kz * 2), 0.18,
                      (0.32, 0.52, 0.78, 1.0))
            spawned.append(f"{pref}_kimwipe")

            if i % 2 == 0:
                etoh = _dyn_cyl(0.028, 0.16, (0.85, 0.92, 0.95, 0.85),
                                [x - 0.28, y, th + 0.08 + 0.002], mass=0.22)
                _register(bodies, body_to_labware, specs, f"{pref}_etoh",
                          "EtOH wash bottle", etoh, (0.056, 0.056, 0.16), 0.22,
                          (0.85, 0.92, 0.95, 0.85))
                spawned.append(f"{pref}_etoh")
            else:
                para = _dyn_cyl(0.035, 0.08, (0.25, 0.55, 0.35, 1.0),
                                [x - 0.28, y, th + 0.04 + 0.002], mass=0.15)
                _register(bodies, body_to_labware, specs, f"{pref}_parafilm",
                          "Parafilm roll", para, (0.07, 0.07, 0.08), 0.15,
                          (0.25, 0.55, 0.35, 1.0))
                spawned.append(f"{pref}_parafilm")

            tubes = _dyn_box([0.07, 0.035, 0.022], (0.15, 0.40, 0.80, 1.0),
                             [x + 0.30, y, th + 0.024], mass=0.10)
            _register(bodies, body_to_labware, specs, f"{pref}_tubes",
                      "microtube strip", tubes, (0.14, 0.07, 0.044), 0.10,
                      (0.15, 0.40, 0.80, 1.0))
            spawned.append(f"{pref}_tubes")

            waste = _dyn_cyl(0.035, 0.10, (0.92, 0.55, 0.12, 1.0),
                             [x + 0.42, y, th + 0.05 + 0.002], mass=0.20)
            _register(bodies, body_to_labware, specs, f"{pref}_tipwaste",
                      "tip waste cup", waste, (0.07, 0.07, 0.10), 0.20,
                      (0.92, 0.55, 0.12, 1.0))
            spawned.append(f"{pref}_tipwaste")

            if zkey in {"prep_bench", "imaging"} and i == 0:
                tray = _dyn_box([0.08, 0.04, 0.008], (0.75, 0.78, 0.80, 1.0),
                                [x + 0.55, y, th + 0.01], mass=0.08)
                _register(bodies, body_to_labware, specs, f"{pref}_tray",
                          "instrument tray", tray, (0.16, 0.08, 0.016), 0.08,
                          (0.75, 0.78, 0.80, 1.0))
                forceps = _dyn_box([0.06, 0.008, 0.008], (0.70, 0.72, 0.75, 1.0),
                                   [x + 0.55, y, th + 0.02], mass=0.03)
                _register(bodies, body_to_labware, specs, f"{pref}_forceps",
                          "forceps", forceps, (0.12, 0.016, 0.016), 0.03,
                          (0.70, 0.72, 0.75, 1.0))
                marker = _dyn_cyl(0.008, 0.12, (0.10, 0.10, 0.12, 1.0),
                                  [x + 0.64, y, th + 0.06], mass=0.02)
                _register(bodies, body_to_labware, specs, f"{pref}_marker",
                          "lab marker", marker, (0.016, 0.016, 0.12), 0.02,
                          (0.10, 0.10, 0.12, 1.0))
                spawned.extend([f"{pref}_tray", f"{pref}_forceps", f"{pref}_marker"])

            if i == 1:
                glove = _dyn_box([0.09, 0.05, 0.06], (0.25, 0.55, 0.85, 1.0),
                                  [x + 0.58, y, th + 0.062], mass=0.35)
                _register(bodies, body_to_labware, specs, f"{pref}_glove",
                          "glove box", glove, (0.18, 0.10, 0.12), 0.35,
                          (0.25, 0.55, 0.85, 1.0))
                spawned.append(f"{pref}_glove")

    return {"spawned": spawned, "n": len(spawned), "constraints": constraints}


def scatter_dense_bench_clutter(
    room_bodies: dict,
    zones: dict,
    th: float,
    rng,
    *,
    box_fn: Callable | None = None,
    bodies: dict | None = None,
    body_to_labware: dict | None = None,
    specs: dict | None = None,
    constraints: dict | None = None,
) -> dict | None:
    """Backward-compatible wrapper → physical scatter when registries given."""
    if bodies is not None and body_to_labware is not None and specs is not None:
        return scatter_physical_bench_tools(
            bodies=bodies, body_to_labware=body_to_labware, specs=specs,
            zones=zones, th=th, rng=rng, constraints=constraints,
        )
    # Legacy static path (tests only)
    _box = box_fn
    if _box is None:
        def _box(half, rgba, pos, mass=0.0):  # noqa: E306
            col = p.createCollisionShape(p.GEOM_BOX, halfExtents=half)
            vis = p.createVisualShape(p.GEOM_BOX, halfExtents=half, rgbaColor=rgba)
            return p.createMultiBody(mass, col, vis, list(pos))
    for zkey in ("prep_bench",):
        if zkey not in zones:
            continue
        ox, oy = zones[zkey]["origin_m"]
        room_bodies[f"clutter_{zkey}_legacy"] = _box(
            [0.05, 0.04, 0.04], (0.4, 0.6, 0.8, 1.0),
            [ox + 1.0, oy + 0.5, th + 0.04],
        )
    return None
