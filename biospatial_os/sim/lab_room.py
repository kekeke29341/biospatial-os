"""University wet-lab suite: corridors, walk-in cold room, freezer alley, bays.

Builds from ``equipment_registry.json`` room architecture + selected instruments.
Franka stays on the prep/arm cell bench for pick-place loops.
"""
from __future__ import annotations

import json
import zlib
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
import pybullet as p
import pybullet_data

from ..config import LABWARE, WORKSPACE, SIM, LabwareSpec
from .labware import spawn_labware
from .world import (
    FINGER_OPEN, PANDA_ARM_JOINTS, PANDA_FINGER_JOINTS, PANDA_REST,
    World,
)

ROOT = Path(__file__).resolve().parents[2]
REG_PATH = ROOT / "datasets" / "biospatial-labware" / "catalog" / "equipment_registry.json"
INST_DIR = ROOT / "datasets" / "biospatial-labware" / "catalog" / "instruments"

# Hard cap so a bay stays walkable; catalog can still hold hundreds.
_DEFAULT_MAX_PER_ZONE = {
    "prep_bench": 16,
    "shared_instruments": 10,
    "automation": 8,
    "bsc": 6,
    "freezer_alley": 16,
    "cold_culture": 12,
    "storage": 8,
    "imaging": 6,
    "support": 10,
    "arm_cell": 0,
}

_HEROES = (
    "centrifuge_benchtop_4bucket", "thermocycler_96", "biosafety_cabinet_6ft",
    "freezer_minus80", "freezer_minus20", "fridge_4c", "liquid_handler_ot2",
    "microscope_inverted", "plate_reader_epoch", "incubator_co2",
    "autoclave_benchtop", "fume_hood_6ft", "balance_analytical",
)

# Wet-lab benches are never empty of hand tools / consumables.
from .bench_tools import BENCH_ESSENTIALS, SUPPORT_ESSENTIALS  # noqa: E402

_ZONE_COLOR = {
    "prep_bench": (0.52, 0.70, 0.86, 1.0),
    "shared_instruments": (0.62, 0.74, 0.48, 1.0),
    "automation": (0.86, 0.64, 0.40, 1.0),
    "bsc": (0.45, 0.78, 0.72, 1.0),
    "freezer_alley": (0.72, 0.80, 0.92, 1.0),
    "cold_culture": (0.55, 0.68, 0.90, 1.0),
    "storage": (0.74, 0.68, 0.58, 1.0),
    "imaging": (0.76, 0.58, 0.74, 1.0),
    "support": (0.68, 0.68, 0.70, 1.0),
}


def _load_registry() -> dict:
    return json.loads(REG_PATH.read_text(encoding="utf-8"))


def _spec_from_instrument(rec: dict, color=(0.75, 0.76, 0.78, 1.0)) -> LabwareSpec:
    sx = rec["size_mm"]["x"] / 1000.0
    sy = rec["size_mm"]["y"] / 1000.0
    sz = rec["size_mm"]["z"] / 1000.0
    mesh = None
    rel = (rec.get("assets") or {}).get("proxy_mesh")
    if rel:
        path = ROOT / "datasets" / "biospatial-labware" / rel
        if path.exists():
            mesh = str(path)
    return LabwareSpec(
        key=rec["id"],
        label=rec["name"],
        shape="box",
        size=(sx, sy, sz),
        color=color,
        mass=float(rec.get("mass_kg") or 5.0),
        graspable=False,
        mesh=mesh,
        category=rec.get("category"),
    )


def _box(half, rgba, pos, mass=0.0) -> int:
    col = p.createCollisionShape(p.GEOM_BOX, halfExtents=half)
    vis = p.createVisualShape(p.GEOM_BOX, halfExtents=half, rgbaColor=rgba)
    return p.createMultiBody(mass, col, vis, list(pos))


def _fridge_cabinet(pos, size, *, kind: str = "fridge", open_frac: float = 0.0,
                    face: str = "-y", seed: int = 0, key_prefix: str | None = None,
                    constraints: dict | None = None, bodies_map: dict | None = None,
                    body_to_labware: dict | None = None, specs: dict | None = None,
                    ) -> list[int]:
    """Tall fridge/freezer: hollow shell, hinged door(s), interior shelves."""
    from biospatial_os.sim.lab_cabinets import fridge_cabinet
    return fridge_cabinet(
        pos, size, kind=kind, open_frac=open_frac, face=face, seed=seed,
        key_prefix=key_prefix, constraints=constraints, bodies_map=bodies_map,
        body_to_labware=body_to_labware, specs=specs,
    )


def _swing_door(
    room_bodies: dict,
    prefix: str,
    *,
    hinge: tuple[float, float],
    facing: str,
    width: float = 0.95,
    height: float = 2.15,
    open_frac: float = 0.75,
    color=(0.72, 0.74, 0.76, 1.0),
    frame_color=(0.55, 0.57, 0.60, 1.0),
    vision: bool = True,
    sign_rgba=None,
) -> None:
    """Door leaf + frame + handle + kick plate. facing: +x/-x/+y/-y."""
    hx, hy = hinge
    leaf_t = 0.045
    # opening direction unit
    if facing == "+x":
        ox, oy = 1.0, 0.0
        closed_along = (0.0, 1.0)
    elif facing == "-x":
        ox, oy = -1.0, 0.0
        closed_along = (0.0, 1.0)
    elif facing == "+y":
        ox, oy = 0.0, 1.0
        closed_along = (1.0, 0.0)
    else:
        ox, oy = 0.0, -1.0
        closed_along = (1.0, 0.0)

    # mix closed and open orientations for ajar door
    ax = closed_along[0] * (1 - open_frac) + ox * open_frac
    ay = closed_along[1] * (1 - open_frac) + oy * open_frac
    n = max((ax * ax + ay * ay) ** 0.5, 1e-6)
    ax, ay = ax / n, ay / n
    # leaf center
    cx = hx + ax * (width / 2) + ox * (leaf_t / 2 + 0.01)
    cy = hy + ay * (width / 2) + oy * (leaf_t / 2 + 0.01)
    # approximate leaf as box aligned to open direction
    if abs(ax) > abs(ay):
        half = [width / 2, leaf_t / 2, height / 2]
    else:
        half = [leaf_t / 2, width / 2, height / 2]
    room_bodies[f"{prefix}_leaf"] = _box(half, color, [cx, cy, height / 2])
    # frame posts
    for side in (-1, 1):
        fx = hx + closed_along[0] * (width / 2 * side)
        fy = hy + closed_along[1] * (width / 2 * side)
        if facing in {"+x", "-x"}:
            room_bodies[f"{prefix}_jamb_{side}"] = _box(
                [0.04, 0.05, height / 2 + 0.05], frame_color, [fx, fy, height / 2 + 0.05],
            )
        else:
            room_bodies[f"{prefix}_jamb_{side}"] = _box(
                [0.05, 0.04, height / 2 + 0.05], frame_color, [fx, fy, height / 2 + 0.05],
            )
    room_bodies[f"{prefix}_header"] = _box(
        [
            abs(closed_along[0]) * (width / 2) + 0.08 + abs(ox) * 0.04,
            abs(closed_along[1]) * (width / 2) + 0.08 + abs(oy) * 0.04,
            0.05,
        ],
        frame_color,
        [
            hx + closed_along[0] * 0 + ox * 0.02,
            hy + closed_along[1] * 0 + oy * 0.02,
            height + 0.05,
        ],
    )
    # kick plate
    room_bodies[f"{prefix}_kick"] = _box(
        [half[0] * 0.9, half[1] * 1.2, 0.12],
        (0.45, 0.47, 0.50, 1.0),
        [cx, cy, 0.14],
    )
    # handle
    room_bodies[f"{prefix}_handle"] = _box(
        [0.02, 0.02, 0.12],
        (0.85, 0.85, 0.80, 1.0),
        [cx + ox * 0.06 + ay * 0.28, cy + oy * 0.06 - ax * 0.28, 1.0],
    )
    # vision panel
    if vision:
        room_bodies[f"{prefix}_glass"] = _box(
            [half[0] * 0.35, half[1] * 1.3, 0.28],
            (0.55, 0.72, 0.88, 0.35),
            [cx, cy, 1.45],
        )
    # optional wall sign above
    if sign_rgba is not None:
        room_bodies[f"{prefix}_sign"] = _box(
            [0.22, 0.04, 0.10],
            sign_rgba,
            [hx + ox * 0.08, hy + oy * 0.08, height + 0.22],
        )
    # threshold
    room_bodies[f"{prefix}_threshold"] = _box(
        [
            abs(closed_along[0]) * (width / 2) + 0.05 + abs(ox) * 0.08,
            abs(closed_along[1]) * (width / 2) + 0.05 + abs(oy) * 0.08,
            0.015,
        ],
        (0.40, 0.40, 0.42, 1.0),
        [hx + closed_along[0] * (width / 4), hy + closed_along[1] * (width / 4), 0.02],
    )


def _zone_sign(room_bodies: dict, key: str, pos, rgba, *, facing="+y") -> None:
    x, y, z = pos
    room_bodies[f"sign_{key}_back"] = _box([0.28, 0.03, 0.12], (0.25, 0.25, 0.28, 1.0), [x, y, z])
    room_bodies[f"sign_{key}"] = _box([0.24, 0.02, 0.08], rgba, [x, y - 0.03, z])
    # hanging stem from ceiling-ish
    room_bodies[f"sign_{key}_stem"] = _box([0.015, 0.015, 0.18], (0.45, 0.45, 0.48, 1.0), [x, y, z + 0.22])


def _window_panel(room_bodies: dict, key: str, pos, size) -> None:
    sx, sy, sz = size
    x, y, z = pos
    room_bodies[f"{key}_frame"] = _box([sx / 2, sy / 2, sz / 2], (0.55, 0.57, 0.60, 1.0), [x, y, z])
    room_bodies[f"{key}_glass"] = _box(
        [sx / 2 - 0.04, sy / 2 + 0.01, sz / 2 - 0.04],
        (0.55, 0.72, 0.88, 0.28),
        [x, y, z],
    )


def _build_cold_room(room_bodies: dict, cr: dict, rh: float) -> None:
    ox, oy = cr["origin_m"]
    w, d = cr["size_m"]
    wall_t = 0.14
    # colder epoxy floor + ceiling
    room_bodies["cold_floor"] = _box(
        [w / 2, d / 2, 0.03], (0.58, 0.70, 0.82, 1.0),
        [ox + w / 2, oy + d / 2, 0.03],
    )
    room_bodies["cold_ceiling"] = _box(
        [w / 2, d / 2, 0.06], (0.72, 0.80, 0.88, 1.0),
        [ox + w / 2, oy + d / 2, rh - 0.12],
    )
    wall_c = (0.68, 0.76, 0.84, 1.0)
    room_bodies["cold_wall_n"] = _box(
        [w / 2, wall_t / 2, rh / 2 - 0.08], wall_c,
        [ox + w / 2, oy + d, (rh - 0.1) / 2],
    )
    room_bodies["cold_wall_s"] = _box(
        [w / 2, wall_t / 2, rh / 2 - 0.08], wall_c,
        [ox + w / 2, oy, (rh - 0.1) / 2],
    )
    room_bodies["cold_wall_e"] = _box(
        [wall_t / 2, d / 2, rh / 2 - 0.08], wall_c,
        [ox + w, oy + d / 2, (rh - 0.1) / 2],
    )
    door_w = 1.15
    side = (d - door_w) / 2
    room_bodies["cold_wall_w_a"] = _box(
        [wall_t / 2, side / 2, rh / 2 - 0.08], wall_c,
        [ox, oy + side / 2, (rh - 0.1) / 2],
    )
    room_bodies["cold_wall_w_b"] = _box(
        [wall_t / 2, side / 2, rh / 2 - 0.08], wall_c,
        [ox, oy + d - side / 2, (rh - 0.1) / 2],
    )
    # hinged cold-room door (ajar into corridor)
    _swing_door(
        room_bodies, "cold_door",
        hinge=(ox, oy + d / 2 - door_w / 2),
        facing="-x",
        width=door_w,
        height=2.20,
        open_frac=0.82,
        color=(0.48, 0.60, 0.74, 1.0),
        frame_color=(0.40, 0.50, 0.62, 1.0),
        vision=True,
        sign_rgba=(0.15, 0.45, 0.75, 1.0),
    )
    # COLD ROOM plaque
    room_bodies["cold_plaque"] = _box(
        [0.04, 0.35, 0.14], (0.12, 0.35, 0.65, 1.0),
        [ox - 0.08, oy + d / 2 + 0.85, 2.35],
    )
    room_bodies["cold_plaque_icon"] = _box(
        [0.02, 0.18, 0.06], (0.85, 0.92, 1.0, 1.0),
        [ox - 0.11, oy + d / 2 + 0.85, 2.35],
    )
    # temp display next to door
    room_bodies["cold_temp_panel"] = _box(
        [0.04, 0.18, 0.22], (0.15, 0.18, 0.22, 1.0),
        [ox - 0.08, oy + d / 2 - 0.95, 1.55],
    )
    room_bodies["cold_temp_lcd"] = _box(
        [0.02, 0.12, 0.10], (0.20, 0.90, 0.55, 1.0),
        [ox - 0.11, oy + d / 2 - 0.95, 1.58],
    )
    # strip curtain inside threshold
    for i in range(10):
        room_bodies[f"cold_strip_{i}"] = _box(
            [0.01, 0.055, 0.95], (0.70, 0.82, 0.95, 0.45),
            [ox + 0.08, oy + d / 2 - 0.55 + i * 0.11, 1.05],
        )
    # Open chrome racks with shelves + boxes (not solid blocks)
    from biospatial_os.sim.lab_cabinets import cold_room_racks
    cold_room_racks(room_bodies, ox=ox, oy=oy, w=w, d=d)
    room_bodies["cold_drain"] = _box(
        [0.12, 0.12, 0.01], (0.35, 0.38, 0.40, 1.0),
        [ox + w / 2, oy + d / 2, 0.06],
    )


def _build_corridor(room_bodies: dict, corridors: dict) -> None:
    """Corridor paint as thin overlays well above the epoxy slab (no z-fight)."""
    import pybullet as p

    def _paint(half, rgba, pos):
        # Visual-only — collision stays on the main floor slab.
        vis = p.createVisualShape(p.GEOM_BOX, halfExtents=list(half), rgbaColor=list(rgba))
        return p.createMultiBody(0.0, -1, vis, list(pos))

    for name, c in corridors.items():
        ox, oy = c["origin_m"]
        w, d = c["size_m"]
        # Top of paint ≈ 8 mm — clear of floor top at z=0.
        room_bodies[f"corridor_{name}"] = _paint(
            [w / 2, d / 2, 0.004], (0.78, 0.78, 0.76, 1.0),
            [ox + w / 2, oy + d / 2, 0.008],
        )
        if name == "main":
            room_bodies["corridor_stripe"] = _paint(
                [w / 2 - 0.2, 0.04, 0.003], (0.92, 0.78, 0.18, 1.0),
                [ox + w / 2, oy + d / 2, 0.014],
            )
            for ey in (oy + 0.08, oy + d - 0.08):
                room_bodies[f"corridor_edge_{ey:.2f}"] = _paint(
                    [w / 2 - 0.15, 0.012, 0.002], (0.95, 0.95, 0.95, 1.0),
                    [ox + w / 2, ey, 0.012],
                )
        else:
            room_bodies["cross_stripe"] = _paint(
                [0.04, d / 2 - 0.2, 0.003], (0.92, 0.78, 0.18, 1.0),
                [ox + w / 2, oy + d / 2, 0.014],
            )


def _build_suite_details(room_bodies: dict, rw: float, rd: float, rh: float, zones: dict) -> None:
    """Doors, windows, baseboards, signs, safety fixtures."""
    # Baseboards on outer walls
    room_bodies["base_n"] = _box([rw / 2 - 0.1, 0.03, 0.08], (0.55, 0.56, 0.58, 1.0), [rw / 2, rd - 0.08, 0.08])
    room_bodies["base_s"] = _box([rw / 2 - 0.1, 0.03, 0.08], (0.55, 0.56, 0.58, 1.0), [rw / 2, 0.08, 0.08])
    room_bodies["base_w"] = _box([0.03, rd / 2 - 0.1, 0.08], (0.55, 0.56, 0.58, 1.0), [0.08, rd / 2, 0.08])
    room_bodies["base_e"] = _box([0.03, rd / 2 - 0.1, 0.08], (0.55, 0.56, 0.58, 1.0), [rw - 0.08, rd / 2, 0.08])

    # Service chase on the south wall ABOVE the freezer bank (not across open doors)
    room_bodies["service_chase"] = _box(
        [6.0, 0.05, 0.08], (0.55, 0.56, 0.58, 1.0), [7.0, 0.48, 2.35],
    )
    for i in range(8):
        room_bodies[f"outlet_{i}"] = _box(
            [0.06, 0.02, 0.05], (0.85, 0.85, 0.82, 1.0),
            [2.0 + i * 1.35, 0.52, 1.15],
        )

    # Main entrance (west wall into prep corridor)
    _swing_door(
        room_bodies, "main_entrance",
        hinge=(0.05, 2.5),
        facing="+x",
        width=1.05,
        height=2.20,
        open_frac=0.70,
        color=(0.62, 0.66, 0.70, 1.0),
        sign_rgba=(0.20, 0.55, 0.35, 1.0),
    )
    # Fire exit (north wall)
    _swing_door(
        room_bodies, "fire_exit",
        hinge=(9.0, rd - 0.05),
        facing="-y",
        width=1.0,
        height=2.20,
        open_frac=0.15,
        color=(0.78, 0.35, 0.28, 1.0),
        frame_color=(0.55, 0.25, 0.20, 1.0),
        vision=False,
        sign_rgba=(0.85, 0.20, 0.15, 1.0),
    )
    # Imaging bay door (from cross aisle)
    _swing_door(
        room_bodies, "imaging_door",
        hinge=(7.3, 11.7),
        facing="+y",
        width=0.95,
        height=2.10,
        open_frac=0.55,
        color=(0.70, 0.58, 0.72, 1.0),
        sign_rgba=(0.55, 0.30, 0.55, 1.0),
    )
    # Support / glasswash door
    _swing_door(
        room_bodies, "support_door",
        hinge=(12.5, 11.7),
        facing="+y",
        width=0.95,
        height=2.10,
        open_frac=0.45,
        color=(0.68, 0.68, 0.70, 1.0),
        sign_rgba=(0.45, 0.45, 0.48, 1.0),
    )
    # Storage door
    _swing_door(
        room_bodies, "storage_door",
        hinge=(2.5, 11.7),
        facing="+y",
        width=0.95,
        height=2.10,
        open_frac=0.40,
        color=(0.70, 0.64, 0.55, 1.0),
        sign_rgba=(0.55, 0.45, 0.30, 1.0),
    )

    # Exterior windows on north wall
    for i, wx in enumerate((3.5, 12.5, 16.0)):
        _window_panel(room_bodies, f"win_n_{i}", [wx, rd - 0.06, 1.7], [1.6, 0.06, 1.1])

    # Zone hanging signs
    _zone_sign(room_bodies, "prep", [3.2, 4.0, 2.45], (0.45, 0.65, 0.85, 1.0))
    _zone_sign(room_bodies, "shared", [10.5, 4.0, 2.45], (0.55, 0.70, 0.40, 1.0))
    _zone_sign(room_bodies, "auto", [3.2, 8.4, 2.45], (0.85, 0.60, 0.35, 1.0))
    _zone_sign(room_bodies, "bsc", [10.5, 8.4, 2.45], (0.35, 0.75, 0.68, 1.0))
    _zone_sign(room_bodies, "freezer", [6.5, 1.6, 2.35], (0.35, 0.50, 0.80, 1.0))

    # PPE locker + coat hooks near entrance
    room_bodies["ppe_locker"] = _box([0.35, 0.45, 0.95], (0.55, 0.62, 0.70, 1.0), [0.55, 4.0, 0.95])
    room_bodies["ppe_locker_door"] = _box([0.02, 0.40, 0.85], (0.45, 0.55, 0.65, 1.0), [0.38, 4.0, 0.95])
    for i in range(4):
        room_bodies[f"coat_hook_{i}"] = _box(
            [0.03, 0.03, 0.08], (0.70, 0.70, 0.72, 1.0),
            [0.25, 4.6 + i * 0.25, 1.55],
        )

    # Eyewash / safety shower at cold-room approach alcove (east), not on the
    # main×cross junction — AMR transit along y=2.9 still clipped [8.55, 3.75]
    # when detours rode the north clamp (y=3.25) + arm AABB.
    room_bodies["safety_pole"] = _box([0.05, 0.05, 1.1], (0.85, 0.75, 0.15, 1.0), [13.2, 4.15, 1.15])
    room_bodies["safety_shower_head"] = _box([0.18, 0.18, 0.05], (0.90, 0.85, 0.30, 1.0), [13.2, 4.15, 2.25])
    room_bodies["eyewash_basin"] = _box([0.22, 0.18, 0.08], (0.75, 0.78, 0.82, 1.0), [13.2, 3.95, 0.95])
    room_bodies["safety_sign"] = _box([0.20, 0.03, 0.20], (0.90, 0.80, 0.10, 1.0), [13.2, 3.90, 1.80])

    # Fire extinguisher cabinet
    room_bodies["ext_cabinet"] = _box([0.18, 0.12, 0.45], (0.80, 0.20, 0.18, 1.0), [0.35, 6.5, 1.15])
    room_bodies["ext_glass"] = _box([0.02, 0.08, 0.30], (0.55, 0.72, 0.88, 0.4), [0.27, 6.5, 1.18])

    # Waste / biohazard bin near prep
    room_bodies["bio_bin"] = _box([0.22, 0.22, 0.35], (0.75, 0.55, 0.15, 1.0), [6.0, 4.0, 0.38])
    room_bodies["bio_lid"] = _box([0.23, 0.23, 0.04], (0.55, 0.40, 0.12, 1.0), [6.0, 4.0, 0.58])
    room_bodies["bio_mark"] = _box([0.10, 0.01, 0.10], (0.85, 0.15, 0.10, 1.0), [6.0, 3.88, 0.42])

    # Handwash sink near entrance — keep AABB north of main-corridor free band
    # (y≤3.25). Prior y=3.2 with half-depth 0.40 reached y=2.8 into the aisle.
    room_bodies["sink_cabinet"] = _box([0.45, 0.40, 0.42], (0.88, 0.88, 0.90, 1.0), [0.70, 3.75, 0.45])
    room_bodies["sink_basin"] = _box([0.35, 0.28, 0.08], (0.70, 0.78, 0.85, 1.0), [0.70, 3.75, 0.72])
    room_bodies["sink_faucet"] = _box([0.03, 0.03, 0.18], (0.65, 0.68, 0.72, 1.0), [0.70, 3.90, 0.92])

    # Glass partition between BSC bay and shared (with pass door gap)
    room_bodies["bsc_glass_a"] = _box([1.4, 0.04, 1.0], (0.55, 0.72, 0.88, 0.30), [9.5, 8.3, 1.3])
    room_bodies["bsc_glass_b"] = _box([1.4, 0.04, 1.0], (0.55, 0.72, 0.88, 0.30), [12.2, 8.3, 1.3])
    room_bodies["bsc_glass_frame_a"] = _box([1.45, 0.05, 0.05], (0.55, 0.57, 0.60, 1.0), [9.5, 8.3, 2.3])
    room_bodies["bsc_glass_frame_b"] = _box([1.45, 0.05, 0.05], (0.55, 0.57, 0.60, 1.0), [12.2, 8.3, 2.3])


def _select_zone_items(items: list[dict], zone: str, max_n: int) -> list[dict]:
    essential_ids = ()
    if zone == "prep_bench":
        essential_ids = BENCH_ESSENTIALS
    elif zone == "support":
        essential_ids = SUPPORT_ESSENTIALS
    by_id = {e["id"]: e for e in items}
    heroes = [e for e in items if e["id"] in _HEROES]
    essentials = [by_id[i] for i in essential_ids if i in by_id]
    rest = sorted(
        [e for e in items if e["id"] not in _HEROES and e["id"] not in essential_ids],
        key=lambda e: (-int(e.get("mesh_lod", 0)), e["id"]),
    )
    picked: list[dict] = []
    seen = set()
    # Essentials first so Kimwipes / pipettes aren't crowded out by alphabet.
    for e in essentials + heroes + rest:
        if e["id"] in seen:
            continue
        picked.append(e)
        seen.add(e["id"])
        if len(picked) >= max_n:
            break
    return picked


def _scatter_bench_clutter(
    room_bodies: dict,
    zones: dict,
    th: float,
    rng,
    *,
    bodies: dict,
    body_to_labware: dict,
    specs: dict,
    constraints: dict,
) -> dict:
    """Pipettes, Kimwipes, gloves, Parafilm — dynamic graspable physics."""
    from .bench_tools import scatter_physical_bench_tools
    return scatter_physical_bench_tools(
        bodies=bodies, body_to_labware=body_to_labware, specs=specs,
        zones=zones, th=th, rng=rng, constraints=constraints,
    )


def _fridge_kind(eid: str) -> str:
    if "minus80" in eid or "plasma" in eid:
        return "minus80"
    if "freezer" in eid or "minus20" in eid:
        return "freezer"
    if "incubator" in eid:
        return "incubator"
    return "fridge"


@dataclass
class LabRoom(World):
    """World plus room metadata."""
    zone_origins: dict[str, tuple[float, float]] = field(default_factory=dict)
    room_bodies: dict[str, int] = field(default_factory=dict)
    tool_constraints: dict[str, int] = field(default_factory=dict)

    def release_tool(self, key: str) -> bool:
        """Break a FIXED weld (pipette slot, lid, bucket, plate, …)."""
        from .instrument_parts import release_part
        return release_part(self.tool_constraints, key)


def build_lab_room(
    gui: bool = False,
    seed: int | None = None,
    movable_keys: list[str] | None = None,
    place_instruments: bool = True,
    max_per_zone: dict[str, int] | None = None,
    *,
    fixed_arm: bool = True,
    bench_clutter: bool = True,
) -> LabRoom:
    """Construct a multi-bay wet-lab suite with corridors and a cold room.

    ``fixed_arm=False`` omits the bench-mounted Franka (``world.robot`` is -1)
    so a mobile manipulator can be spawned instead
    (``sim.mobile_base.spawn_mobile_manipulator``). ``bench_clutter=False``
    skips the scattered consumables.
    """
    rng = np.random.default_rng(SIM.seed if seed is None else seed)
    client = p.connect(p.GUI if gui else p.DIRECT)
    p.setAdditionalSearchPath(pybullet_data.getDataPath())
    p.setGravity(0, 0, SIM.gravity)
    p.setTimeStep(SIM.timestep)
    if gui:
        p.configureDebugVisualizer(p.COV_ENABLE_GUI, 0)
        p.resetDebugVisualizerCamera(8.0, 50, -35, [8.0, 6.0, 0.6])

    reg = _load_registry()
    room = reg["room"]
    rw, rd, rh = room["size_m"]
    zones = room["zones"]
    caps = {**_DEFAULT_MAX_PER_ZONE, **(max_per_zone or {})}

    # Deep collision plane only (no visual) — avoids z-fight shimmer with floor.
    plane = p.createMultiBody(
        0, p.createCollisionShape(p.GEOM_BOX, halfExtents=[rw, rd, 0.05]), -1,
        [rw / 2, rd / 2, -0.12],
    )
    room_bodies: dict[str, int] = {}
    # Single epoxy floor slab (top ≈ z=0). Corridor paint sits clearly above.
    room_bodies["floor"] = _box(
        [rw / 2, rd / 2, 0.04], [0.58, 0.62, 0.60, 1.0], [rw / 2, rd / 2, -0.04],
    )
    # Outer walls
    wt = 0.12
    room_bodies["wall_n"] = _box([rw / 2, wt / 2, rh / 2], [0.91, 0.92, 0.93, 1], [rw / 2, rd + wt / 2, rh / 2])
    room_bodies["wall_s"] = _box([rw / 2, wt / 2, rh / 2], [0.91, 0.92, 0.93, 1], [rw / 2, -wt / 2, rh / 2])
    room_bodies["wall_w"] = _box([wt / 2, rd / 2, rh / 2], [0.91, 0.92, 0.93, 1], [-wt / 2, rd / 2, rh / 2])
    room_bodies["wall_e"] = _box([wt / 2, rd / 2, rh / 2], [0.91, 0.92, 0.93, 1], [rw + wt / 2, rd / 2, rh / 2])

    # Corridors + cold room architecture
    if room.get("corridors"):
        _build_corridor(room_bodies, room["corridors"])
    if room.get("cold_room"):
        _build_cold_room(room_bodies, room["cold_room"], rh)
    _build_suite_details(room_bodies, rw, rd, rh, zones)

    # Low partition between prep and shared (leave cross-aisle open)
    room_bodies["partition_prep_shared"] = _box(
        [0.06, 1.2, 0.55], (0.82, 0.84, 0.86, 1.0), [8.3, 5.6, 0.55],
    )
    room_bodies["partition_cap"] = _box(
        [0.08, 1.25, 0.04], (0.70, 0.72, 0.74, 1.0), [8.3, 5.6, 1.12],
    )

    th = WORKSPACE.table_height

    def _bench(name: str, zone_key: str, color):
        zx, zy = zones[zone_key]["origin_m"]
        zw, zd = zones[zone_key]["size_m"]
        # bench depth ~0.75 m along zone, not full zone fill
        depth = min(0.75, zd * 0.45)
        room_bodies[name] = _box(
            [zw / 2 - 0.1, depth / 2, th / 2], color,
            [zx + zw / 2, zy + depth / 2 + 0.15, th / 2],
        )
        return zx, zy, zw, zd, depth

    bx, by, bw, bd, prep_depth = _bench(
        "prep_bench", "prep_bench", [0.96, 0.96, 0.97, 1.0],
    )
    table = room_bodies["prep_bench"]
    # reagent shelf + bottles on prep
    shelf_y = by + prep_depth + 0.05
    room_bodies["prep_shelf"] = _box(
        [bw / 2 - 0.25, 0.10, 0.015], [0.82, 0.83, 0.85, 1.0],
        [bx + bw / 2, shelf_y, 1.05],
    )
    for i, color in enumerate((
        (0.15, 0.45, 0.30, 1), (0.78, 0.18, 0.18, 1), (0.12, 0.32, 0.72, 1),
        (0.92, 0.82, 0.15, 1), (0.55, 0.55, 0.58, 1), (0.55, 0.20, 0.55, 1),
    )):
        dx = -0.55 + i * 0.18
        r, h = 0.025, 0.10
        col = p.createCollisionShape(p.GEOM_CYLINDER, radius=r, height=h)
        vis = p.createVisualShape(p.GEOM_CYLINDER, radius=r, length=h, rgbaColor=color)
        room_bodies[f"bottle_{i}"] = p.createMultiBody(
            0, -1, vis, [bx + bw / 2 + dx, shelf_y, 1.05 + 0.015 + h / 2],
        )

    _bench("instr_bench", "shared_instruments", [0.94, 0.94, 0.95, 1.0])
    _bench("imaging_bench", "imaging", [0.93, 0.93, 0.94, 1.0])
    _bench("support_bench", "support", [0.90, 0.91, 0.92, 1.0])

    # Automation raised pad
    ax, ay = zones["automation"]["origin_m"]
    aw, ad = zones["automation"]["size_m"]
    room_bodies["auto_pad"] = _box(
        [aw / 2 - 0.15, ad / 2 - 0.15, 0.06], [0.72, 0.74, 0.76, 1.0],
        [ax + aw / 2, ay + ad / 2, 0.06],
    )

    # BSC bay floor mark
    sx, sy = zones["bsc"]["origin_m"]
    sw, sd = zones["bsc"]["size_m"]
    room_bodies["bsc_pad"] = _box(
        [sw / 2 - 0.1, sd / 2 - 0.1, 0.01], [0.70, 0.82, 0.80, 1.0],
        [sx + sw / 2, sy + sd / 2, 0.01],
    )

    # Freezer alley baseboard
    fx, fy = zones["freezer_alley"]["origin_m"]
    fw, fd = zones["freezer_alley"]["size_m"]
    room_bodies["freezer_plinth"] = _box(
        [fw / 2, fd / 2, 0.04], [0.75, 0.78, 0.82, 1.0],
        [fx + fw / 2, fy + fd / 2, 0.04],
    )

    # Ceiling light panels (visual only)
    for i, (lx, ly) in enumerate((
        (3.0, 5.5), (10.0, 5.5), (3.0, 10.0), (10.0, 10.0), (15.5, 3.0),
    )):
        room_bodies[f"light_{i}"] = _box(
            [0.6, 0.25, 0.04], (0.95, 0.95, 0.88, 1.0), [lx, ly, rh - 0.08],
        )

    # Franka on prep bench (fixed-base cell); omitted for the mobile robot.
    robot = -1
    if fixed_arm:
        arm_x, arm_y = zones["arm_cell"]["origin_m"]
        robot = p.loadURDF(
            "franka_panda/panda.urdf",
            basePosition=[arm_x + 0.35, arm_y + 0.25, th],
            useFixedBase=True,
        )
        for j, q in zip(PANDA_ARM_JOINTS, PANDA_REST):
            p.resetJointState(robot, j, q)
        for j in PANDA_FINGER_JOINTS:
            p.resetJointState(robot, j, FINGER_OPEN)

    bodies: dict[str, int] = {}
    body_to_labware: dict[int, tuple[str, str]] = {}
    specs: dict[str, LabwareSpec] = {}
    tool_constraints: dict[str, int] = {}

    zone_queues: dict[str, list[dict]] = {}
    if place_instruments:
        for eq in reg["equipment"]:
            if eq.get("status") != "done":
                continue
            zone_queues.setdefault(eq.get("zone") or "prep_bench", []).append(eq)

    bench_zones = {"prep_bench", "shared_instruments", "imaging", "support"}
    floor_zones = {"automation", "bsc", "freezer_alley", "cold_culture", "storage"}

    for zone, items in zone_queues.items():
        if zone not in zones:
            zone = "prep_bench"
        zo = zones[zone]
        ox, oy = zo["origin_m"]
        zw, zd = zo["size_m"]
        picked = _select_zone_items(items, zone, caps.get(zone, 8))
        if not picked:
            continue

        # Freezer alley only: hollow cabinets in a line (cold_culture has
        # bioreactors / dewars — those must NOT become fridge doors).
        if zone == "freezer_alley":
            for idx, eq in enumerate(picked):
                iid = eq["id"]
                ip = INST_DIR / f"{iid}.json"
                if not ip.exists():
                    continue
                rec = json.loads(ip.read_text(encoding="utf-8"))
                spec = _spec_from_instrument(rec, _ZONE_COLOR.get(zone, (0.75, 0.76, 0.78, 1)))
                specs[iid] = spec
                sx, sy, sz = spec.size
                sx = max(sx, 0.55)
                sy = max(sy, 0.55)
                sz = max(sz, 1.5)
                gap = 0.18
                x = ox + 0.45 + idx * (sx + gap)
                if x + sx / 2 > ox + zw - 0.2:
                    break
                y = oy + zd * 0.45
                # Doors face the alley interior (−y), NOT the corridor.
                ajar = 0.65 if idx == 1 else 0.0
                parts = _fridge_cabinet(
                    [x, y, 0.02], (sx, sy, sz),
                    kind=_fridge_kind(iid),
                    open_frac=ajar,
                    face="-y",
                    # zlib.crc32, not hash(): str hashes are salted per
                    # process (PYTHONHASHSEED), which made the room — and every
                    # benchmark built on it — differ between runs of one seed.
                    seed=zlib.crc32(iid.encode()) % 10_000,
                    key_prefix=iid,
                    constraints=tool_constraints,
                    bodies_map=bodies,
                    body_to_labware=body_to_labware,
                    specs=specs,
                )
                bodies[iid] = parts[0]
                for pi, pb in enumerate(parts[1:], start=1):
                    room_bodies[f"{iid}_part{pi}"] = pb
                body_to_labware[parts[0]] = (iid, spec.label)
                # Removable cryobox on the first few freezers
                if idx < 3:
                    from .instrument_detail import _Ctx
                    from .instrument_parts import dress_detachable_parts
                    ctx = _Ctx(x, y, sz / 2, sx, sy, sz, 0.0, iid, "cold_storage", 0.0)
                    dress_detachable_parts(
                        ctx, parts[0],
                        bodies=bodies, body_to_labware=body_to_labware, specs=specs,
                        constraints=tool_constraints, family="cold_storage",
                    )
            continue

        cols = max(1, int(zw / 0.85))
        for idx, eq in enumerate(picked):
            iid = eq["id"]
            ip = INST_DIR / f"{iid}.json"
            if not ip.exists():
                continue
            rec = json.loads(ip.read_text(encoding="utf-8"))
            color = _ZONE_COLOR.get(zone, (0.75, 0.76, 0.78, 1.0))
            spec = _spec_from_instrument(rec, color)
            specs[iid] = spec
            col = idx % cols
            row = idx // cols
            pitch_x = min(0.95, max(0.55, (zw - 0.5) / max(cols, 1)))
            pitch_y = min(0.90, max(0.55, (zd - 0.4) / max(1, (len(picked) + cols - 1) // cols)))
            jx = 0.35 + col * pitch_x
            jy = 0.35 + row * pitch_y
            jx = min(jx, max(0.25, zw - 0.25))
            jy = min(jy, max(0.25, zd - 0.25))
            # Prep bench faces the main corridor (south). Keep chassis ≥0.85 m
            # from the aisle centerline so wall-rack dispensers / cord drapes
            # cannot clip the AMR during freezer_tidy ↔ exit transit.
            if zone == "prep_bench":
                jy = max(jy, 0.85)
                jy = min(jy, max(0.85, zd - 0.25))
            if zone in bench_zones:
                z = th + spec.size[2] / 2 + 0.002
            else:
                z = spec.size[2] / 2 + 0.02
            # Detailed family visuals (doors/decks/slots) — do not recolor
            # the chassis to a flat zone tint (that wiped instrument detail).
            body = spawn_labware(spec, (ox + jx, oy + jy, z), yaw=0.0, visual=True)
            bodies[iid] = body
            body_to_labware[body] = (iid, spec.label)
            # Power / fluid / data harnesses + detachable lids/plates/buckets.
            from .instrument_cabling import dress_instrument_cabling
            from .instrument_detail import _Ctx, classify
            from .instrument_parts import dress_detachable_parts
            fam = classify(iid, spec.label or "", spec.category)
            ctx = _Ctx(ox + jx, oy + jy, z, spec.size[0], spec.size[1], spec.size[2],
                       0.0, iid, fam, mass=0.0)
            dress_instrument_cabling(ctx, room_bodies, family=fam, chassis=body)
            dress_detachable_parts(
                ctx, body,
                bodies=bodies, body_to_labware=body_to_labware, specs=specs,
                constraints=tool_constraints, family=fam,
            )

    # Movable labware on prep bench for arm tasks
    keys = movable_keys or ["well_plate", "tube_rack", "tip_rack"]
    for key in keys:
        if key not in LABWARE:
            continue
        spec = LABWARE[key]
        specs[key] = spec
        x = bx + float(rng.uniform(0.45, bw - 0.35))
        y = by + float(rng.uniform(0.25, prep_depth - 0.15))
        z = th + spec.size[2] / 2 + 0.002
        body = spawn_labware(spec, (x, y, z), yaw=float(rng.uniform(-0.3, 0.3)))
        bodies[key] = body
        body_to_labware[body] = (key, spec.label)

    if "centrifuge_benchtop_4bucket" in bodies and "centrifuge" not in bodies:
        bodies["centrifuge"] = bodies["centrifuge_benchtop_4bucket"]
        body_to_labware[bodies["centrifuge"]] = ("centrifuge", "centrifuge")
        specs["centrifuge"] = specs["centrifuge_benchtop_4bucket"]

    # Real wet-lab benches: dynamic consumables (mass > 0, graspable).
    if bench_clutter:
        _scatter_bench_clutter(
            room_bodies, zones, th, rng,
            bodies=bodies, body_to_labware=body_to_labware, specs=specs,
            constraints=tool_constraints,
        )

    world = LabRoom(
        client=client, robot=robot, table=table, plane=plane,
        bodies=bodies, body_to_labware=body_to_labware, specs=specs, rng=rng,
        zone_origins={k: tuple(v["origin_m"]) for k, v in zones.items()},
        room_bodies=room_bodies,
        tool_constraints=tool_constraints,
    )
    world.step(60)
    return world
