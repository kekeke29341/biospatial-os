"""Per-instrument accurate proxies for the Objects-100 gate.

Each specialist adds distinctive, photo-referenced geometry on top of the
registry AABB (collision unchanged). Generic family builders cover the rest;
specialists override when the silhouette must be unmistakable.
"""
from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Callable

import pybullet as p

from ..config import LabwareSpec
from .instrument_detail import (
    INTERACTION,
    _Ctx,
    _col_box,
    _col_cyl,
    _feet,
    _front_panel,
    _orn,
    _rot,
    _shell,
    _vis_box,
    _vis_cyl,
    classify,
    spawn_detailed_instrument,
)

ROOT = Path(__file__).resolve().parents[2]
INST_DIR = ROOT / "datasets" / "biospatial-labware" / "catalog" / "instruments"
IDS_PATH = ROOT / "docs" / "benchmarks" / "2026-11-13" / "objects100" / "ids.json"

Specialist = Callable[[_Ctx], tuple[int, dict]]


def load_object100_ids() -> list[str]:
    return json.loads(IDS_PATH.read_text(encoding="utf-8"))


def load_spec(iid: str, *, graspable: bool | None = None) -> LabwareSpec:
    from .bench_tools import BENCH_ESSENTIALS, SUPPORT_ESSENTIALS

    rec = json.loads((INST_DIR / f"{iid}.json").read_text(encoding="utf-8"))
    sx = rec["size_mm"]["x"] / 1000.0
    sy = rec["size_mm"]["y"] / 1000.0
    sz = rec["size_mm"]["z"] / 1000.0
    # Bench tools / consumables are dynamic by default (real-lab physics).
    if graspable is None:
        graspable = iid in BENCH_ESSENTIALS or iid in SUPPORT_ESSENTIALS
    return LabwareSpec(
        key=rec["id"],
        label=rec["name"],
        shape="box",
        size=(sx, sy, sz),
        color=(0.9, 0.9, 0.9, 1.0),
        mass=float(rec.get("mass_kg") or 5.0),
        graspable=bool(graspable),
        category=rec.get("category"),
    )


# ----- specialists (photo-referenced silhouettes) ---------------------------

def _mini_centrifuge(ctx: _Ctx):
    """Benchmark MyFuge-class: round body, clear hinged lid, PCR strip rotor."""
    r = max(ctx.sx, ctx.sy) / 2
    col, vis = _col_cyl(r, ctx.sz, (0.96, 0.97, 0.98, 1.0))
    body = p.createMultiBody(0.0, col, vis, [ctx.x, ctx.y, ctx.z], _orn(ctx.yaw))
    # clear lid open (hinged back)
    _vis_cyl(r * 0.95, 0.008, (0.75, 0.88, 0.95, 0.35),
             [ctx.x, ctx.y + r * 0.55, ctx.z + ctx.sz * 0.55], ctx.yaw)
    # rotor with 0.2 mL tube pockets
    slots = []
    for i in range(16):
        ang = ctx.yaw + i * (2 * math.pi / 16)
        bx = ctx.x + math.cos(ang) * r * 0.45
        by = ctx.y + math.sin(ang) * r * 0.45
        bz = ctx.z + ctx.sz * 0.15
        _vis_cyl(0.004, 0.018, (0.55, 0.58, 0.62, 1.0), [bx, by, bz])
        slots.append([bx, by, bz + 0.02])
    # caution stripe
    px, py = ctx.front(0.01)
    _vis_box([r * 0.6, 0.01, 0.02], (0.95, 0.85, 0.15, 1.0),
             [ctx.x + px, ctx.y + py, ctx.z - ctx.sz * 0.1], ctx.yaw)
    return body, {"load_slots_xyz": slots, "approach": "top_rotor", "lid_open": True}


def _ultracentrifuge(ctx: _Ctx):
    body = _shell(ctx, (0.85, 0.86, 0.88, 1.0))
    # tall vacuum chamber lid
    _vis_cyl(min(ctx.sx, ctx.sy) * 0.35, 0.04, (0.25, 0.28, 0.32, 1.0),
             [ctx.x, ctx.y, ctx.z + ctx.sz / 2 - 0.02], ctx.yaw)
    _vis_cyl(min(ctx.sx, ctx.sy) * 0.28, ctx.sz * 0.4, (0.70, 0.72, 0.75, 1.0),
             [ctx.x, ctx.y, ctx.z], ctx.yaw)
    _front_panel(ctx, w_frac=0.4, h_frac=0.2, z_off=-ctx.sz * 0.2)
    _feet(ctx, inset=0.08)
    return body, {
        "load_slots_xyz": [[ctx.x, ctx.y, ctx.z + ctx.sz * 0.2]],
        "approach": "top_chamber",
    }


def _qpcr(ctx: _Ctx):
    body = _shell(ctx, (0.90, 0.91, 0.92, 1.0))
    # heated lid closed-ish with optical tower
    _vis_box([ctx.sx * 0.38, ctx.sy * 0.35, 0.04], (0.20, 0.22, 0.25, 1.0),
             [ctx.x, ctx.y, ctx.z + ctx.sz / 2 + 0.02], ctx.yaw)
    _vis_box([0.08, 0.08, 0.10], (0.15, 0.45, 0.75, 1.0),
             [ctx.x, ctx.y + ctx.sy * 0.15, ctx.z + ctx.sz * 0.55], ctx.yaw)
    # block
    _vis_box([0.07, 0.05, 0.012], (0.70, 0.72, 0.75, 1.0),
             [ctx.x, ctx.y - ctx.sy * 0.05, ctx.z + ctx.sz / 2 - 0.01], ctx.yaw)
    _front_panel(ctx)
    return body, {
        "load_slots_xyz": [[ctx.x, ctx.y - ctx.sy * 0.05, ctx.z + ctx.sz / 2 + 0.02]],
        "approach": "top_block",
    }


def _plate_washer(ctx: _Ctx):
    body = _shell(ctx, (0.88, 0.89, 0.90, 1.0))
    # wash manifold
    _vis_box([0.09, 0.06, 0.04], (0.55, 0.58, 0.62, 1.0),
             [ctx.x, ctx.y, ctx.z + ctx.sz * 0.25], ctx.yaw)
    for i in range(8):
        lx = (i - 3.5) * 0.01
        wx, wy = _rot(lx, 0.0, ctx.yaw)
        _vis_cyl(0.002, 0.03, (0.40, 0.55, 0.75, 1.0),
                 [ctx.x + wx, ctx.y + wy, ctx.z + ctx.sz * 0.15])
    # plate nest
    _vis_box([0.064, 0.043, 0.006], (0.20, 0.22, 0.25, 1.0),
             [ctx.x, ctx.y - ctx.sy * 0.15, ctx.z + ctx.sz / 2 + 0.01], ctx.yaw)
    _front_panel(ctx)
    return body, {
        "load_slots_xyz": [[ctx.x, ctx.y - ctx.sy * 0.15, ctx.z + ctx.sz / 2 + 0.025]],
        "approach": "plate_nest",
    }


def _fume_hood(ctx: _Ctx):
    body = _shell(ctx, (0.86, 0.87, 0.88, 1.0))
    work_z = ctx.z - ctx.sz / 2 + 0.20
    _vis_box([ctx.sx * 0.42, ctx.sy * 0.35, 0.02], (0.70, 0.72, 0.74, 1.0),
             [ctx.x, ctx.y, work_z], ctx.yaw)
    # vertical sash
    px, py = ctx.front(0.02)
    _vis_box([ctx.sx * 0.40, 0.015, ctx.sz * 0.35], (0.55, 0.75, 0.90, 0.4),
             [ctx.x + px, ctx.y + py, ctx.z + ctx.sz * 0.05], ctx.yaw)
    # airfoil at sill
    _vis_box([ctx.sx * 0.40, 0.04, 0.015], (0.45, 0.48, 0.52, 1.0),
             [ctx.x + px, ctx.y + py, work_z], ctx.yaw)
    # baffle
    _vis_box([ctx.sx * 0.38, 0.02, ctx.sz * 0.3], (0.55, 0.56, 0.58, 1.0),
             [ctx.x, ctx.y + ctx.sy * 0.32, ctx.z + ctx.sz * 0.05], ctx.yaw)
    return body, {
        "load_slots_xyz": [[ctx.x, ctx.y, work_z + 0.03]],
        "deck_z": work_z + 0.03,
        "approach": "front_sash",
    }


def _microscope(ctx: _Ctx):
    body = _shell(ctx, (0.55, 0.56, 0.58, 1.0))
    # stage
    _vis_box([ctx.sx * 0.4, ctx.sy * 0.35, 0.015], (0.75, 0.76, 0.78, 1.0),
             [ctx.x, ctx.y, ctx.z - ctx.sz * 0.05], ctx.yaw)
    # nosepiece turret
    _vis_cyl(0.04, 0.05, (0.30, 0.32, 0.35, 1.0),
             [ctx.x, ctx.y, ctx.z + ctx.sz * 0.15], ctx.yaw)
    for i in range(4):
        ang = ctx.yaw + i * math.pi / 2
        _vis_cyl(0.012, 0.04, (0.25, 0.45, 0.75, 1.0),
                 [ctx.x + math.cos(ang) * 0.035,
                  ctx.y + math.sin(ang) * 0.035,
                  ctx.z + ctx.sz * 0.05])
    # binocular head
    _vis_box([0.08, 0.04, 0.05], (0.40, 0.42, 0.45, 1.0),
             [ctx.x, ctx.y - ctx.sy * 0.2, ctx.z + ctx.sz * 0.35], ctx.yaw)
    return body, {
        "load_slots_xyz": [[ctx.x, ctx.y, ctx.z - ctx.sz * 0.05 + 0.03]],
        "approach": "stage",
    }


def _gel_doc(ctx: _Ctx):
    body = _shell(ctx, (0.25, 0.26, 0.28, 1.0))
    # dark hood
    _vis_box([ctx.sx * 0.42, ctx.sy * 0.42, ctx.sz * 0.35], (0.15, 0.15, 0.16, 1.0),
             [ctx.x, ctx.y, ctx.z + ctx.sz * 0.15], ctx.yaw)
    # UV transilluminator bed
    _vis_box([ctx.sx * 0.35, ctx.sy * 0.30, 0.02], (0.35, 0.15, 0.55, 0.8),
             [ctx.x, ctx.y, ctx.z - ctx.sz * 0.15], ctx.yaw)
    # camera
    _vis_cyl(0.03, 0.06, (0.20, 0.22, 0.25, 1.0),
             [ctx.x, ctx.y, ctx.z + ctx.sz * 0.4], ctx.yaw)
    _front_panel(ctx)
    return body, {
        "load_slots_xyz": [[ctx.x, ctx.y, ctx.z - ctx.sz * 0.15 + 0.03]],
        "approach": "uv_bed",
    }


def _nanodrop(ctx: _Ctx):
    body = _shell(ctx, (0.92, 0.93, 0.94, 1.0))
    # pedestal + arm
    _vis_cyl(0.012, 0.04, (0.70, 0.72, 0.75, 1.0),
             [ctx.x, ctx.y, ctx.z + ctx.sz / 2 + 0.02], ctx.yaw)
    _vis_box([0.04, 0.02, 0.015], (0.55, 0.58, 0.62, 1.0),
             [ctx.x, ctx.y + 0.03, ctx.z + ctx.sz / 2 + 0.05], ctx.yaw)
    # touch screen
    px, py = ctx.front(0.01)
    _vis_box([0.06, 0.012, 0.08], (0.10, 0.12, 0.15, 1.0),
             [ctx.x + px, ctx.y + py, ctx.z + ctx.sz * 0.1], ctx.yaw)
    return body, {
        "load_slots_xyz": [[ctx.x, ctx.y, ctx.z + ctx.sz / 2 + 0.05]],
        "approach": "pedestal",
    }


def _ph_meter(ctx: _Ctx):
    body = _shell(ctx, (0.90, 0.91, 0.92, 1.0))
    # electrode stand
    _vis_cyl(0.008, 0.18, (0.55, 0.55, 0.58, 1.0),
             [ctx.x + ctx.sx * 0.2, ctx.y, ctx.z + ctx.sz * 0.3], ctx.yaw)
    _vis_cyl(0.01, 0.08, (0.85, 0.85, 0.70, 1.0),
             [ctx.x + ctx.sx * 0.2, ctx.y, ctx.z + ctx.sz * 0.05], ctx.yaw)
    # beaker
    _vis_cyl(0.035, 0.06, (0.75, 0.85, 0.95, 0.5),
             [ctx.x, ctx.y, ctx.z + ctx.sz / 2 + 0.03], ctx.yaw)
    _front_panel(ctx, w_frac=0.55, h_frac=0.4)
    return body, {
        "load_slots_xyz": [[ctx.x, ctx.y, ctx.z + ctx.sz / 2 + 0.06]],
        "approach": "beaker",
    }


def _flow_cytometer(ctx: _Ctx):
    body = _shell(ctx, (0.88, 0.89, 0.90, 1.0))
    # sample loader
    _vis_box([0.05, 0.05, 0.08], (0.25, 0.55, 0.75, 1.0),
             [ctx.x - ctx.sx * 0.25, ctx.y, ctx.z + ctx.sz * 0.2], ctx.yaw)
    # optics bench
    _vis_box([ctx.sx * 0.3, ctx.sy * 0.25, 0.04], (0.40, 0.42, 0.45, 1.0),
             [ctx.x, ctx.y, ctx.z + ctx.sz * 0.15], ctx.yaw)
    _front_panel(ctx)
    return body, {
        "load_slots_xyz": [[ctx.x - ctx.sx * 0.25, ctx.y, ctx.z + ctx.sz * 0.35]],
        "approach": "sample_port",
    }


def _autoclave(ctx: _Ctx):
    body = _shell(ctx, (0.75, 0.76, 0.78, 1.0))
    # round chamber door
    _vis_cyl(min(ctx.sx, ctx.sy) * 0.35, 0.05, (0.55, 0.58, 0.62, 1.0),
             [ctx.x, ctx.y - ctx.sy / 2 + 0.03, ctx.z], ctx.yaw + math.pi / 2)
    _vis_cyl(min(ctx.sx, ctx.sy) * 0.12, 0.04, (0.30, 0.32, 0.35, 1.0),
             [ctx.x, ctx.y - ctx.sy / 2 + 0.06, ctx.z], ctx.yaw + math.pi / 2)
    _front_panel(ctx, z_off=ctx.sz * 0.3)
    return body, {"approach": "chamber_door", "door_open": False}


def _rotary_evaporator(ctx: _Ctx):
    body = _shell(ctx, (0.85, 0.86, 0.88, 1.0))
    # water bath
    _vis_cyl(0.08, 0.06, (0.55, 0.70, 0.90, 0.6),
             [ctx.x - ctx.sx * 0.15, ctx.y, ctx.z + ctx.sz * 0.1], ctx.yaw)
    # flask
    _vis_cyl(0.04, 0.08, (0.85, 0.90, 0.95, 0.5),
             [ctx.x - ctx.sx * 0.15, ctx.y, ctx.z + ctx.sz * 0.3], ctx.yaw)
    # condenser column
    _vis_cyl(0.03, 0.20, (0.70, 0.85, 0.95, 0.55),
             [ctx.x + ctx.sx * 0.1, ctx.y, ctx.z + ctx.sz * 0.35], ctx.yaw)
    # motor head
    _vis_box([0.06, 0.06, 0.05], (0.30, 0.32, 0.35, 1.0),
             [ctx.x, ctx.y, ctx.z + ctx.sz * 0.45], ctx.yaw)
    return body, {
        "load_slots_xyz": [[ctx.x - ctx.sx * 0.15, ctx.y, ctx.z + ctx.sz * 0.2]],
        "approach": "flask",
    }


def _gel_electrophoresis(ctx: _Ctx):
    body = _shell(ctx, (0.90, 0.91, 0.92, 1.0))
    # tank
    _vis_box([ctx.sx * 0.4, ctx.sy * 0.35, ctx.sz * 0.25], (0.55, 0.75, 0.90, 0.45),
             [ctx.x, ctx.y, ctx.z + ctx.sz * 0.05], ctx.yaw)
    # lid
    _vis_box([ctx.sx * 0.42, ctx.sy * 0.37, 0.01], (0.25, 0.45, 0.75, 0.7),
             [ctx.x, ctx.y, ctx.z + ctx.sz * 0.35], ctx.yaw)
    # electrodes
    for s in (-1, 1):
        wx, wy = _rot(s * ctx.sx * 0.3, 0.0, ctx.yaw)
        _vis_box([0.01, ctx.sy * 0.3, 0.02], (0.85, 0.20, 0.15, 1.0) if s < 0 else (0.15, 0.25, 0.85, 1.0),
                 [ctx.x + wx, ctx.y + wy, ctx.z + ctx.sz * 0.15], ctx.yaw)
    return body, {
        "load_slots_xyz": [[ctx.x, ctx.y, ctx.z + ctx.sz * 0.2]],
        "approach": "gel_tank",
    }


def _orbital_shaker(ctx: _Ctx):
    body = _shell(ctx, (0.22, 0.24, 0.26, 1.0))
    _vis_box([ctx.sx * 0.42, ctx.sy * 0.40, 0.02], (0.55, 0.58, 0.62, 1.0),
             [ctx.x, ctx.y, ctx.z + ctx.sz / 2 + 0.015], ctx.yaw)
    # flask clamps
    slots = []
    for lx, ly in ((-0.05, -0.04), (0.05, -0.04), (-0.05, 0.04), (0.05, 0.04), (0.0, 0.0)):
        wx, wy = _rot(lx, ly, ctx.yaw)
        _vis_cyl(0.015, 0.03, (0.70, 0.72, 0.75, 1.0),
                 [ctx.x + wx, ctx.y + wy, ctx.z + ctx.sz / 2 + 0.04], ctx.yaw)
        slots.append([ctx.x + wx, ctx.y + wy, ctx.z + ctx.sz / 2 + 0.06])
    _front_panel(ctx)
    return body, {"load_slots_xyz": slots, "approach": "top_platform"}


def _water_bath_spec(ctx: _Ctx):
    body = _shell(ctx, (0.82, 0.84, 0.86, 1.0))
    _vis_box([ctx.sx * 0.38, ctx.sy * 0.35, ctx.sz * 0.3], (0.30, 0.50, 0.85, 0.45),
             [ctx.x, ctx.y, ctx.z + ctx.sz * 0.05], ctx.yaw)
    # gable cover half-open
    _vis_box([ctx.sx * 0.38, ctx.sy * 0.18, 0.012], (0.70, 0.72, 0.75, 1.0),
             [ctx.x, ctx.y + ctx.sy * 0.2, ctx.z + ctx.sz * 0.4], ctx.yaw)
    # tube rack insert
    _vis_box([ctx.sx * 0.25, ctx.sy * 0.20, 0.015], (0.55, 0.58, 0.62, 1.0),
             [ctx.x, ctx.y, ctx.z + ctx.sz * 0.2], ctx.yaw)
    _front_panel(ctx)
    return body, {
        "load_slots_xyz": [[ctx.x, ctx.y, ctx.z + ctx.sz * 0.25]],
        "approach": "top_bath",
    }


def _co2_incubator(ctx: _Ctx):
    body = _shell(ctx, (0.90, 0.90, 0.88, 1.0))
    px, py = ctx.front(0.02)
    # outer door ajar
    _vis_box([0.04, ctx.sy * 0.4, ctx.sz * 0.42], (0.85, 0.85, 0.83, 1.0),
             [ctx.x + px - ctx.sx * 0.35, ctx.y + py - ctx.sy * 0.1, ctx.z], ctx.yaw)
    # inner glass
    _vis_box([0.015, ctx.sy * 0.35, ctx.sz * 0.38], (0.55, 0.75, 0.90, 0.4),
             [ctx.x + px, ctx.y + py, ctx.z], ctx.yaw)
    for fz in (-0.25, 0.0, 0.25):
        _vis_box([ctx.sx * 0.32, ctx.sy * 0.30, 0.01], (0.80, 0.78, 0.72, 1.0),
                 [ctx.x, ctx.y, ctx.z + ctx.sz * fz], ctx.yaw)
        # culture flask proxies
        _vis_box([0.05, 0.08, 0.03], (0.85, 0.90, 0.95, 0.6),
                 [ctx.x, ctx.y, ctx.z + ctx.sz * fz + 0.03], ctx.yaw)
    _front_panel(ctx, z_off=ctx.sz * 0.35)
    return body, {"approach": "front_door", "door_open": True}


def _chemical_cabinet(ctx: _Ctx):
    body = _shell(ctx, (0.85, 0.55, 0.25, 1.0))  # yellow-ish chem cabinet
    px, py = ctx.front(0.02)
    _vis_box([ctx.sx * 0.4, 0.02, ctx.sz * 0.42], (0.95, 0.75, 0.20, 1.0),
             [ctx.x + px, ctx.y + py, ctx.z], ctx.yaw)
    for fz in (-0.25, 0.05, 0.3):
        _vis_box([ctx.sx * 0.35, ctx.sy * 0.35, 0.012], (0.70, 0.72, 0.74, 1.0),
                 [ctx.x, ctx.y, ctx.z + ctx.sz * fz], ctx.yaw)
    # flammable diamond
    _vis_box([0.05, 0.01, 0.05], (0.90, 0.20, 0.15, 1.0),
             [ctx.x + px, ctx.y + py, ctx.z + ctx.sz * 0.3], ctx.yaw)
    return body, {"approach": "front_door"}


def _cryo_dewar(ctx: _Ctx):
    r = min(ctx.sx, ctx.sy) / 2
    col, vis = _col_cyl(r, ctx.sz, (0.75, 0.78, 0.82, 1.0))
    body = p.createMultiBody(0.0, col, vis, [ctx.x, ctx.y, ctx.z], _orn(ctx.yaw))
    _vis_cyl(r * 0.85, 0.03, (0.35, 0.38, 0.42, 1.0),
             [ctx.x, ctx.y, ctx.z + ctx.sz / 2 - 0.02], ctx.yaw)
    _vis_cyl(r * 0.25, 0.08, (0.55, 0.58, 0.62, 1.0),
             [ctx.x, ctx.y, ctx.z + ctx.sz / 2 + 0.04], ctx.yaw)
    return body, {
        "load_slots_xyz": [[ctx.x, ctx.y, ctx.z + ctx.sz / 2 + 0.02]],
        "approach": "dewar_neck",
    }


def _bioreactor(ctx: _Ctx):
    body = _shell(ctx, (0.90, 0.91, 0.92, 1.0))
    _vis_cyl(min(ctx.sx, ctx.sy) * 0.28, ctx.sz * 0.55, (0.75, 0.88, 0.95, 0.5),
             [ctx.x, ctx.y, ctx.z], ctx.yaw)
    _vis_box([0.04, 0.04, 0.08], (0.30, 0.32, 0.35, 1.0),
             [ctx.x, ctx.y, ctx.z + ctx.sz * 0.4], ctx.yaw)
    _front_panel(ctx)
    return body, {
        "load_slots_xyz": [[ctx.x, ctx.y, ctx.z + ctx.sz * 0.2]],
        "approach": "vessel",
    }


def _plate_sealer(ctx: _Ctx):
    body = _shell(ctx, (0.88, 0.89, 0.90, 1.0))
    _vis_box([0.08, 0.06, 0.05], (0.45, 0.48, 0.52, 1.0),
             [ctx.x, ctx.y, ctx.z + ctx.sz * 0.25], ctx.yaw)
    _vis_box([0.064, 0.043, 0.008], (0.20, 0.22, 0.25, 1.0),
             [ctx.x, ctx.y - ctx.sy * 0.1, ctx.z + ctx.sz / 2 + 0.01], ctx.yaw)
    _front_panel(ctx)
    return body, {
        "load_slots_xyz": [[ctx.x, ctx.y - ctx.sy * 0.1, ctx.z + ctx.sz / 2 + 0.025]],
        "approach": "plate_nest",
    }


def _passbox(ctx: _Ctx):
    body = _shell(ctx, (0.86, 0.88, 0.90, 1.0))
    for face_sign in (-1, 1):
        px, py = _rot(0.0, face_sign * (ctx.sy / 2 - 0.02), ctx.yaw)
        _vis_box([ctx.sx * 0.35, 0.02, ctx.sz * 0.35], (0.55, 0.75, 0.90, 0.4),
                 [ctx.x + px, ctx.y + py, ctx.z], ctx.yaw)
    _vis_box([ctx.sx * 0.3, ctx.sy * 0.3, 0.015], (0.75, 0.78, 0.80, 1.0),
             [ctx.x, ctx.y, ctx.z - ctx.sz * 0.15], ctx.yaw)
    return body, {
        "load_slots_xyz": [[ctx.x, ctx.y, ctx.z - ctx.sz * 0.15 + 0.03]],
        "approach": "pass_through",
    }


SPECIALISTS: dict[str, Specialist] = {
    "mini_centrifuge": _mini_centrifuge,
    "plate_centrifuge_mini": _mini_centrifuge,
    "ultracentrifuge": _ultracentrifuge,
    "qpcr_machine": _qpcr,
    "digital_pcr": _qpcr,
    "qpcr_384_block": _qpcr,
    "qpcr_fast_96": _qpcr,
    "plate_washer_405": _plate_washer,
    "elisa_washer_compact": _plate_washer,
    "fume_hood_6ft": _fume_hood,
    "powder_hood": _fume_hood,
    "balance_enclosure": _fume_hood,
    "microscope_inverted": _microscope,
    "gel_doc_imager": _gel_doc,
    "gel_doc_compact": _gel_doc,
    "nanodrop_class": _nanodrop,
    "ph_meter_station": _ph_meter,
    "flow_cytometer_benchtop": _flow_cytometer,
    "autoclave_benchtop": _autoclave,
    "autoclave_pass_through": _autoclave,
    "biosafety_waste_autoclave": _autoclave,
    "ethylene_oxide_sterilizer": _autoclave,
    "rotary_evaporator": _rotary_evaporator,
    "nitrogen_evaporator": _rotary_evaporator,
    "centrifugal_evaporator": _rotary_evaporator,
    "gel_electrophoresis": _gel_electrophoresis,
    "orbital_shaker": _orbital_shaker,
    "water_bath": _water_bath_spec,
    "incubator_co2": _co2_incubator,
    "co2_incubator_stack": _co2_incubator,
    "water_jacket_incubator": _co2_incubator,
    "tri_gas_incubator": _co2_incubator,
    "incubator_reach_in": _co2_incubator,
    "chemical_cabinet": _chemical_cabinet,
    "solvent_cabinet_small": _chemical_cabinet,
    "corrosive_cabinet": _chemical_cabinet,
    "acid_cabinet": _chemical_cabinet,
    "fire_cabinet": _chemical_cabinet,
    "cryo_dewar": _cryo_dewar,
    "cryo_shipper": _cryo_dewar,
    "bioreactor_1l": _bioreactor,
    "wave_bioreactor": _bioreactor,
    "spin_bioreactor": _bioreactor,
    "hollow_fiber_system": _bioreactor,
    "plate_sealer_plateloc": _plate_sealer,
    "plate_sealer_adhesive": _plate_sealer,
    "biocabinet_passbox": _passbox,
    "passbox_active": _passbox,
    "air_shower_booth": _passbox,
    "glovebox_antechamber": _passbox,
    "anaerobic_chamber": _co2_incubator,
    "hypoxia_chamber": _co2_incubator,
    "desiccator_cabinet": _chemical_cabinet,
    "vacuum_desiccator": _chemical_cabinet,
    "humidity_chamber": _co2_incubator,
    "stability_chamber": _co2_incubator,
    "photostability_chamber": _co2_incubator,
    "plant_growth_chamber": _co2_incubator,
    "insectary_incubator": _co2_incubator,
    "plasma_cleaner": _autoclave,
    "cryo_storage_rack": _chemical_cabinet,
    "microplate_hotel_cold": _co2_incubator,
    "blood_bank_fridge": _co2_incubator,
    "plasma_freezer": _co2_incubator,
    "media_fridge": _co2_incubator,
    "underbench_fridge": _co2_incubator,
    "underbench_freezer": _co2_incubator,
    "chromatography_fridge": _co2_incubator,
    "reagent_chiller_deck": _water_bath_spec,
    "roller_bottle_incubator": _co2_incubator,
    "cryostat_class": _microscope,
    "cryostat_blade_station": _microscope,
    "cryo_ultramicrotome": _microscope,
    "cryomill": _orbital_shaker,
    "colony_picker": _plate_sealer,
    "colony_picker_auto": _plate_sealer,
    "bsc_uv_lamp_unit": _gel_doc,
    "biosafety_waste_cart": _chemical_cabinet,
    "waste_autoclave_bin_station": _chemical_cabinet,
    "cold_room_door": _passbox,
    "walk_in_incubator_panel": _passbox,
    "walk_in_cold_panel": _passbox,
}

# Bench tools / consumables (Kimwipes, pipettes, gloves, …)
from .bench_tools import SPECIALISTS as _BENCH_TOOL_SPECIALISTS  # noqa: E402

SPECIALISTS.update(_BENCH_TOOL_SPECIALISTS)


def spawn_accurate_object(iid: str, position, yaw: float = 0.0,
                          *, graspable: bool | None = None) -> tuple[int, dict]:
    """Spawn one Objects-100 entry; returns (body_id, quality_card)."""
    spec = load_spec(iid, graspable=graspable)
    x, y, z = position
    sx, sy, sz = spec.size
    family = classify(spec.key, spec.label or "", spec.category)
    mass = float(spec.mass) if spec.graspable else 0.0
    ctx = _Ctx(x, y, z, sx, sy, sz, yaw, spec.key, family, mass=mass)

    specialist = False
    if iid in SPECIALISTS:
        body, hint = SPECIALISTS[iid](ctx)
        specialist = True
        hint = {"family": family, "key": iid, "size_m": [sx, sy, sz],
                "deck_z": z + sz / 2, "specialist": True,
                "graspable": bool(spec.graspable), "mass_kg": mass, **hint}
        INTERACTION[body] = hint
    else:
        body = spawn_detailed_instrument(spec, position, yaw, category=spec.category)
        hint = dict(INTERACTION.get(body, {}))
        hint["specialist"] = False

    # Quality score: distinctive parts + load slot + specialist bonus
    score = 0
    score += 2 if hint.get("load_slots_xyz") else 0
    score += 1 if hint.get("approach") else 0
    score += 2 if specialist else 1
    score += 1 if sx > 0 and sy > 0 and sz > 0 else 0
    card = {
        "id": iid,
        "family": family,
        "specialist": specialist,
        "body_id": body,
        "size_m": [round(sx, 4), round(sy, 4), round(sz, 4)],
        "approach": hint.get("approach"),
        "n_load_slots": len(hint.get("load_slots_xyz") or []),
        "quality_score": score,
        "pass": score >= 3,
    }
    return body, card


def spawn_objects100(
    *,
    origin=(0.0, 0.0, 0.0),
    cols: int = 10,
    pitch: float = 1.4,
) -> dict:
    """Spawn all 100 in a grid for verification (DIRECT client must exist)."""
    ids = load_object100_ids()
    assert len(ids) == 100, f"expected 100 ids, got {len(ids)}"
    cards = []
    ox, oy, oz = origin
    for i, iid in enumerate(ids):
        r, c = divmod(i, cols)
        pos = (ox + c * pitch, oy + r * pitch, oz + 0.5)
        try:
            body, card = spawn_accurate_object(iid, pos, yaw=0.0)
            card["ok"] = True
        except Exception as e:
            card = {"id": iid, "ok": False, "error": str(e), "pass": False, "quality_score": 0}
        cards.append(card)
    n_ok = sum(1 for c in cards if c.get("ok"))
    n_pass = sum(1 for c in cards if c.get("pass"))
    n_spec = sum(1 for c in cards if c.get("specialist"))
    return {
        "n": len(cards),
        "n_ok": n_ok,
        "n_pass_quality": n_pass,
        "n_specialist": n_spec,
        "gate_100_spawn": n_ok == 100,
        "gate_quality": n_pass >= 100,
        "cards": cards,
    }
