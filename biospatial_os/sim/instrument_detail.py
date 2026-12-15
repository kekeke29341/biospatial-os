"""Detailed instrument proxies for suite reachability assessment.

Collision footprint stays equal to ``LabwareSpec.size`` (WP0-safe). Visual
layers add lids, doors, decks, wells, sashes, gantries so a mobile arm demo
can show *where* a human/robot would load — not gray CAD bricks.

Also records lightweight interaction hints in ``INTERACTION[body_id]``.
"""
from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any

import pybullet as p

from ..config import LabwareSpec


INTERACTION: dict[int, dict[str, Any]] = {}


def _orn(yaw: float):
    return p.getQuaternionFromEuler([0.0, 0.0, yaw])


def _rot(x, y, yaw):
    ca, sa = math.cos(yaw), math.sin(yaw)
    return ca * x - sa * y, sa * x + ca * y


def _col_box(half, rgba):
    return (
        p.createCollisionShape(p.GEOM_BOX, halfExtents=list(half)),
        p.createVisualShape(p.GEOM_BOX, halfExtents=list(half), rgbaColor=list(rgba)),
    )


def _col_cyl(radius, height, rgba):
    return (
        p.createCollisionShape(p.GEOM_CYLINDER, radius=radius, height=height),
        p.createVisualShape(p.GEOM_CYLINDER, radius=radius, length=height, rgbaColor=list(rgba)),
    )


def _vis_box(half, rgba, pos, yaw=0.0) -> int:
    vis = p.createVisualShape(p.GEOM_BOX, halfExtents=list(half), rgbaColor=list(rgba))
    return p.createMultiBody(0, -1, vis, list(pos), _orn(yaw))


def _vis_cyl(radius, height, rgba, pos, yaw=0.0) -> int:
    vis = p.createVisualShape(p.GEOM_CYLINDER, radius=radius, length=height, rgbaColor=list(rgba))
    return p.createMultiBody(0, -1, vis, list(pos), _orn(yaw))


def classify(key: str, label: str = "", category: str | None = None) -> str:
    """Map registry row → visual family."""
    k = (key or "").lower()
    lab = (label or "").lower()
    cat = (category or "").lower()
    blob = f"{k} {lab} {cat}"

    if cat in {
        "centrifuge", "thermocycler", "balance", "plate_reader",
        "liquid_handler", "fridge", "incubator", "pipette", "vortex",
        "heat_block", "shaker",
    }:
        if cat == "fridge":
            return "cold_storage"
        if cat == "incubator":
            return "chamber"
        return cat

    rules = [
        ("cold_storage", ("freezer", "fridge", "minus80", "minus20", "blood_bank", "cryo",
                          "cooler", "chiller", "cold_")),
        ("chamber", ("incubator", "chamber", "desiccator", "anaerobic", "humidity", "stability",
                     "autoclave", "steriliz", "bioreactor", "plasma_cleaner")),
        ("enclosure", ("biosafety", "bsc", "biocabinet", "passbox", "air_shower", "enclosure",
                       "fume_hood", "hood")),
        ("liquid_handler", ("liquid_handler", "ot2", "opentrons", "hamilton", "tecan", "epmotion",
                            "janus", "biomek", "echo_", "assist_plus", "mosquito",
                            "pipetting_robot", "colony_picker")),
        ("centrifuge", ("centrifuge", "ultracentrifuge", "microfuge", "evaporator")),
        ("thermocycler", ("thermocycler", "qpcr", "pcr_machine", "thermal_cycler", "absolute_q",
                          "digital_pcr", "dpcr")),
        ("automation", ("plate_sealer", "plate_peeler", "plate_washer", "el406", "multiflo",
                        "liconic", "plate_hotel", "biospa", "amr_dock", "barcode", "capper",
                        "decapper", "tunnel", "sorter", "printer", "recorder", "alarm",
                        "gas_mixer", "co2_", "applicator", "qiacube", "kingfisher", "magmax")),
        ("plate_reader", ("plate_reader", "multimode", "envision")),
        ("balance", ("balance", "scale", "calorimeter")),
        ("bath", ("water_bath", "oil_bath", "sand_bath", "bath_", "ultrasonic")),
        ("hotplate", ("hotplate", "stirrer", "heating_mantle", "ball_mill")),
        ("shaker", ("shaker", "rotator", "rocker", "vortex", "disruptor")),
        ("heat_block", ("heat_block", "dry_bath", "thermo_mixer")),
        # Do NOT match bare "dispenser"/"pipet" — kimwipe_dispenser / glove box
        # were wrongly classified as pipette stations.
        ("pipette", ("pipette_stand", "multichannel_pipette", "pipet_aid", "serological_pipet",
                     "bottle_top_dispenser", "multichannel_electronic", "pipette_controller")),
        # Automated CE / fragment QC before bare "electrophoresis" (manual gel).
        ("imaging", ("tapestation", "tape_station", "qiaxcel", "femto_pulse", "proteoanalyzer",
                     "fragment_analyzer", "bioanalyzer", "bluepippin", "chemidoc", "incucyte",
                     "cytation", "microscope", "gel_doc", "imager", "transilluminator",
                     "spectrometer", "electrophoresis", "blot", "camera", "cell_counter",
                     "colony_counter", "scanner")),
        ("rack", ("rack", "shelving", "cryobox", "carousel", "locker", "cabinet",
                  "bedding_disposal", "kimwipe", "parafilm", "glove_dispenser",
                  "weighing_boat_dispenser", "ppe_dispenser")),
        ("sink", ("sink", "eye_wash", "eyewash", "hand_wash", "shower")),
    ]
    for family, keys in rules:
        if any(tok in blob for tok in keys):
            return family
    return "benchtop"


@dataclass
class _Ctx:
    x: float
    y: float
    z: float
    sx: float
    sy: float
    sz: float
    yaw: float
    key: str
    family: str
    mass: float = 0.0

    def front(self, out=0.01):
        lx, ly = 0.0, -self.sy / 2 + out
        return _rot(lx, ly, self.yaw)


def spawn_detailed_instrument(
    spec: LabwareSpec,
    position,
    yaw: float = 0.0,
    *,
    category: str | None = None,
) -> int:
    """Collision = spec.size; visuals = family-specific detail."""
    family = classify(spec.key, spec.label or "", category or getattr(spec, "category", None))
    x, y, z = (float(v) for v in position)
    sx, sy, sz = (float(v) for v in spec.size)
    mass = float(spec.mass) if getattr(spec, "graspable", False) else 0.0
    ctx = _Ctx(x, y, z, sx, sy, sz, yaw, spec.key, family, mass=mass)

    builders = {
        "centrifuge": _build_centrifuge,
        "thermocycler": _build_thermocycler,
        "balance": _build_balance,
        "plate_reader": _build_plate_reader,
        "liquid_handler": _build_liquid_handler,
        "enclosure": _build_enclosure,
        "cold_storage": _build_cold_storage,
        "chamber": _build_chamber,
        "bath": _build_bath,
        "hotplate": _build_hotplate,
        "shaker": _build_shaker,
        "heat_block": _build_heat_block,
        "pipette": _build_pipette_station,
        "imaging": _build_imaging,
        "rack": _build_rack,
        "sink": _build_sink,
        "automation": _build_automation,
        "vortex": _build_shaker,
        "benchtop": _build_benchtop,
    }
    body, hint = builders.get(family, _build_benchtop)(ctx)
    hint = {
        "family": family,
        "key": spec.key,
        "size_m": [sx, sy, sz],
        "deck_z": z + sz / 2,
        **hint,
    }
    INTERACTION[body] = hint
    return body


# ----- family builders -------------------------------------------------------

def _shell(ctx: _Ctx, rgba=(0.90, 0.91, 0.92, 1.0)) -> int:
    col, vis = _col_box([ctx.sx / 2, ctx.sy / 2, ctx.sz / 2], rgba)
    mass = float(getattr(ctx, "mass", 0.0) or 0.0)
    body = p.createMultiBody(mass, col, vis, [ctx.x, ctx.y, ctx.z], _orn(ctx.yaw))
    if mass > 0.0:
        p.changeDynamics(
            body, -1, lateralFriction=1.2, spinningFriction=0.002, rollingFriction=0.002,
            restitution=0.05,
            activationState=p.ACTIVATION_STATE_DISABLE_SLEEPING,
        )
    return body


def _feet(ctx: _Ctx, inset=0.04):
    for dx, dy in ((-1, -1), (1, -1), (-1, 1), (1, 1)):
        lx = dx * (ctx.sx / 2 - inset)
        ly = dy * (ctx.sy / 2 - inset)
        wx, wy = _rot(lx, ly, ctx.yaw)
        _vis_box([0.025, 0.025, 0.02], (0.30, 0.30, 0.32, 1.0),
                 [ctx.x + wx, ctx.y + wy, ctx.z - ctx.sz / 2 + 0.02], ctx.yaw)


def _front_panel(ctx: _Ctx, *, w_frac=0.45, h_frac=0.22, z_off=0.05):
    px, py = ctx.front(0.012)
    _vis_box([ctx.sx * w_frac / 2, 0.012, ctx.sz * h_frac / 2], (0.08, 0.09, 0.10, 1.0),
             [ctx.x + px, ctx.y + py, ctx.z + z_off], ctx.yaw)
    _vis_box([0.012, 0.008, 0.01], (0.15, 0.90, 0.40, 1.0),
             [ctx.x + px + ctx.sx * 0.15, ctx.y + py, ctx.z + z_off + ctx.sz * 0.08], ctx.yaw)


def _build_centrifuge(ctx: _Ctx):
    body = _shell(ctx, (0.94, 0.95, 0.96, 1.0))
    r = max(ctx.sx, ctx.sy) * 0.42
    # lid
    _vis_cyl(r + 0.01, 0.025, (0.18, 0.20, 0.22, 1.0),
             [ctx.x, ctx.y, ctx.z + ctx.sz / 2 - 0.01], ctx.yaw)
    _vis_cyl(r * 0.45, 0.008, (0.25, 0.55, 0.90, 0.8),
             [ctx.x, ctx.y, ctx.z + ctx.sz / 2 + 0.015], ctx.yaw)
    # 4 swing buckets (load slots)
    slots = []
    for i, ang in enumerate((45, 135, 225, 315)):
        rad = math.radians(ang) + ctx.yaw
        bx = ctx.x + math.cos(rad) * r * 0.55
        by = ctx.y + math.sin(rad) * r * 0.55
        bz = ctx.z + ctx.sz * 0.05
        _vis_box([0.035, 0.022, 0.018], (0.55, 0.58, 0.62, 1.0), [bx, by, bz], rad)
        slots.append([bx, by, bz + 0.02])
    _front_panel(ctx, w_frac=0.55, h_frac=0.28, z_off=-ctx.sz * 0.05)
    _feet(ctx)
    return body, {
        "load_slots_xyz": slots,
        "lid_z": ctx.z + ctx.sz / 2,
        "approach": "top_lid",
    }


def _build_thermocycler(ctx: _Ctx):
    """Eppendorf Mastercycler-class: chassis, vertical-hinge lid up, silver 96 block, LCD."""
    body = _shell(ctx, (0.88, 0.89, 0.90, 1.0))
    # Lid hinged open upward (real units lift, not slide sideways)
    _vis_box([ctx.sx * 0.40, 0.018, ctx.sz * 0.35], (0.55, 0.56, 0.58, 1.0),
             [ctx.x, ctx.y + ctx.sy * 0.28, ctx.z + ctx.sz * 0.55], ctx.yaw)
    # Lid handle arch
    _vis_box([ctx.sx * 0.12, 0.02, 0.025], (0.40, 0.42, 0.45, 1.0),
             [ctx.x, ctx.y + ctx.sy * 0.28, ctx.z + ctx.sz * 0.75], ctx.yaw)
    # Silver sample block (96-well footprint)
    block_z = ctx.z + ctx.sz / 2 + 0.008
    _vis_box([0.072, 0.052, 0.014], (0.72, 0.74, 0.76, 1.0),
             [ctx.x, ctx.y - ctx.sy * 0.02, block_z], ctx.yaw)
    for r in range(8):
        for c in range(12):
            lx = (c - 5.5) * 0.009
            ly = (r - 3.5) * 0.009 - ctx.sy * 0.02
            wx, wy = _rot(lx, ly, ctx.yaw)
            _vis_cyl(0.0026, 0.007, (0.45, 0.48, 0.52, 1.0),
                     [ctx.x + wx, ctx.y + wy, block_z + 0.012])
    # Front nexus-style LCD + keypad (Mastercycler photo)
    px, py = ctx.front(0.015)
    _vis_box([0.09, 0.014, 0.055], (0.08, 0.25, 0.55, 1.0),
             [ctx.x + px, ctx.y + py, ctx.z - ctx.sz * 0.05], ctx.yaw)
    _vis_box([0.05, 0.01, 0.035], (0.12, 0.12, 0.14, 1.0),
             [ctx.x + px + ctx.sx * 0.18, ctx.y + py, ctx.z - ctx.sz * 0.05], ctx.yaw)
    return body, {
        "load_slots_xyz": [[ctx.x, ctx.y - ctx.sy * 0.02, block_z + 0.02]],
        "approach": "top_block",
        "lid_open": True,
    }


def _build_balance(ctx: _Ctx):
    body = _shell(ctx, (0.90, 0.91, 0.92, 1.0))
    _vis_cyl(min(ctx.sx, ctx.sy) * 0.35, 0.012, (0.70, 0.72, 0.75, 1.0),
             [ctx.x, ctx.y + ctx.sy * 0.08, ctx.z + ctx.sz / 2 + 0.02], ctx.yaw)
    # draft shield (optional tall)
    if ctx.sz > 0.15:
        for side, ox, oy in (
            ("n", 0.0, ctx.sy * 0.35), ("s", 0.0, -ctx.sy * 0.35),
            ("e", ctx.sx * 0.35, 0.0), ("w", -ctx.sx * 0.35, 0.0),
        ):
            wx, wy = _rot(ox, oy, ctx.yaw)
            _vis_box(
                [0.01 if side in "ew" else ctx.sx * 0.32,
                 0.01 if side in "ns" else ctx.sy * 0.32,
                 ctx.sz * 0.35],
                (0.75, 0.85, 0.92, 0.35),
                [ctx.x + wx, ctx.y + wy, ctx.z + ctx.sz * 0.25], ctx.yaw,
            )
    _front_panel(ctx, w_frac=0.5, h_frac=0.35)
    return body, {
        "load_slots_xyz": [[ctx.x, ctx.y + ctx.sy * 0.08, ctx.z + ctx.sz / 2 + 0.03]],
        "approach": "top_pan",
    }


def _build_plate_reader(ctx: _Ctx):
    body = _shell(ctx, (0.88, 0.89, 0.91, 1.0))
    # plate drawer extended
    px, py = ctx.front(0.05)
    _vis_box([0.068, 0.05, 0.012], (0.20, 0.22, 0.25, 1.0),
             [ctx.x + px, ctx.y + py, ctx.z - ctx.sz * 0.05], ctx.yaw)
    # SBS footprint on drawer
    _vis_box([0.063, 0.042, 0.004], (0.85, 0.88, 0.92, 1.0),
             [ctx.x + px, ctx.y + py, ctx.z - ctx.sz * 0.05 + 0.01], ctx.yaw)
    _front_panel(ctx, w_frac=0.4, h_frac=0.2, z_off=ctx.sz * 0.15)
    return body, {
        "load_slots_xyz": [[ctx.x + px, ctx.y + py, ctx.z - ctx.sz * 0.05 + 0.02]],
        "approach": "front_drawer",
        "drawer_open": True,
    }


def _build_liquid_handler(ctx: _Ctx):
    # translucent enclosure collision
    col, vis = _col_box([ctx.sx / 2, ctx.sy / 2, ctx.sz / 2], (0.92, 0.93, 0.94, 0.25))
    body = p.createMultiBody(0.0, col, vis, [ctx.x, ctx.y, ctx.z], _orn(ctx.yaw))
    # deck with SBS slots
    deck_z = ctx.z - ctx.sz / 2 + 0.06
    _vis_box([ctx.sx * 0.42, ctx.sy * 0.40, 0.015], (0.45, 0.48, 0.52, 1.0),
             [ctx.x, ctx.y, deck_z], ctx.yaw)
    slots = []
    for i, (lx, ly) in enumerate((
        (-0.12, -0.08), (0.0, -0.08), (0.12, -0.08),
        (-0.12, 0.08), (0.0, 0.08), (0.12, 0.08),
    )):
        if abs(lx) > ctx.sx * 0.4 or abs(ly) > ctx.sy * 0.38:
            continue
        wx, wy = _rot(lx, ly, ctx.yaw)
        _vis_box([0.064, 0.043, 0.004], (0.75, 0.78, 0.82, 1.0),
                 [ctx.x + wx, ctx.y + wy, deck_z + 0.012], ctx.yaw)
        slots.append([ctx.x + wx, ctx.y + wy, deck_z + 0.025])
    # gantry + pipette head
    _vis_box([ctx.sx * 0.4, 0.025, 0.025], (0.25, 0.45, 0.75, 1.0),
             [ctx.x, ctx.y, ctx.z + ctx.sz * 0.20], ctx.yaw)
    _vis_box([0.05, 0.05, 0.14], (0.20, 0.40, 0.70, 1.0),
             [ctx.x - ctx.sx * 0.08, ctx.y, ctx.z + ctx.sz * 0.05], ctx.yaw)
    # side pillars
    for s in (-1, 1):
        wx, wy = _rot(s * ctx.sx * 0.42, 0.0, ctx.yaw)
        _vis_box([0.03, ctx.sy * 0.4, ctx.sz * 0.45], (0.85, 0.86, 0.88, 0.5),
                 [ctx.x + wx, ctx.y + wy, ctx.z], ctx.yaw)
    return body, {
        "load_slots_xyz": slots,
        "deck_z": deck_z + 0.02,
        "approach": "deck_slots",
    }


def _build_enclosure(ctx: _Ctx):
    """Class II BSC (ESCO Airstream-class photo): sash, steel tray, grilles, HEPA, biohazard."""
    body = _shell(ctx, (0.93, 0.94, 0.95, 1.0))
    # Stainless work tray (load surface)
    work_z = ctx.z - ctx.sz / 2 + max(0.18, ctx.sz * 0.22)
    _vis_box([ctx.sx * 0.42, ctx.sy * 0.36, 0.015], (0.72, 0.74, 0.76, 1.0),
             [ctx.x, ctx.y - ctx.sy * 0.02, work_z], ctx.yaw)
    # Front air intake grille (must stay clear — real BSC constraint)
    px, py = ctx.front(0.01)
    _vis_box([ctx.sx * 0.40, 0.02, 0.025], (0.35, 0.36, 0.38, 1.0),
             [ctx.x + px, ctx.y + py, work_z], ctx.yaw)
    # Rear exhaust grille strip
    _vis_box([ctx.sx * 0.38, 0.015, 0.02], (0.40, 0.42, 0.45, 1.0),
             [ctx.x, ctx.y + ctx.sy * 0.30, work_z + 0.02], ctx.yaw)
    # Sash glass (partially raised — working height)
    _vis_box([ctx.sx * 0.40, 0.012, ctx.sz * 0.28], (0.55, 0.75, 0.90, 0.35),
             [ctx.x + px, ctx.y + py, ctx.z + ctx.sz * 0.08], ctx.yaw)
    # HEPA / blower headbox
    _vis_box([ctx.sx * 0.46, ctx.sy * 0.46, max(0.08, ctx.sz * 0.12)], (0.94, 0.95, 0.96, 1.0),
             [ctx.x, ctx.y, ctx.z + ctx.sz / 2 - 0.05], ctx.yaw)
    # Blue control fascia + LCD (Airstream-like)
    _vis_box([ctx.sx * 0.35, 0.02, 0.04], (0.12, 0.28, 0.55, 1.0),
             [ctx.x + px, ctx.y + py, ctx.z + ctx.sz * 0.28], ctx.yaw)
    _vis_box([0.06, 0.008, 0.025], (0.15, 0.55, 0.95, 1.0),
             [ctx.x + px, ctx.y + py, ctx.z + ctx.sz * 0.28], ctx.yaw)
    # Biohazard diamond
    _vis_box([0.04, 0.01, 0.04], (0.90, 0.75, 0.10, 1.0),
             [ctx.x + px + ctx.sx * 0.28, ctx.y + py, ctx.z + ctx.sz * 0.20], ctx.yaw)
    return body, {
        "load_slots_xyz": [[ctx.x, ctx.y - ctx.sy * 0.05, work_z + 0.025]],
        "deck_z": work_z + 0.025,
        "approach": "front_sash",
        "sash_open": True,
        "keep_clear_front_grille": True,
    }


def _build_cold_storage(ctx: _Ctx):
    """Fallback when not using hollow fridge_cabinet (bench-scale units)."""
    body = _shell(ctx, (0.92, 0.93, 0.95, 1.0))
    px, py = ctx.front(0.02)
    # door ajar
    _vis_box([ctx.sx * 0.02, ctx.sy * 0.35, ctx.sz * 0.42], (0.18, 0.42, 0.72, 1.0),
             [ctx.x + px - ctx.sx * 0.35, ctx.y + py - ctx.sy * 0.15, ctx.z], ctx.yaw)
    # shelves peeking
    for i, fz in enumerate((-0.25, 0.0, 0.25)):
        _vis_box([ctx.sx * 0.35, ctx.sy * 0.30, 0.01], (0.75, 0.78, 0.82, 1.0),
                 [ctx.x, ctx.y, ctx.z + ctx.sz * fz], ctx.yaw)
    _front_panel(ctx, w_frac=0.2, h_frac=0.1, z_off=ctx.sz * 0.35)
    return body, {"approach": "front_door", "door_open": True}


def _build_chamber(ctx: _Ctx):
    body = _shell(ctx, (0.90, 0.90, 0.88, 1.0))
    px, py = ctx.front(0.015)
    _vis_box([ctx.sx * 0.38, 0.015, ctx.sz * 0.40], (0.70, 0.72, 0.74, 1.0),
             [ctx.x + px, ctx.y + py, ctx.z], ctx.yaw)
    # glass window in door
    _vis_box([ctx.sx * 0.22, 0.02, ctx.sz * 0.22], (0.55, 0.72, 0.88, 0.4),
             [ctx.x + px, ctx.y + py, ctx.z + ctx.sz * 0.05], ctx.yaw)
    for fz in (-0.2, 0.05, 0.28):
        _vis_box([ctx.sx * 0.32, ctx.sy * 0.28, 0.01], (0.80, 0.78, 0.72, 1.0),
                 [ctx.x, ctx.y, ctx.z + ctx.sz * fz], ctx.yaw)
    _front_panel(ctx, z_off=ctx.sz * 0.32)
    return body, {"approach": "front_door", "door_open": False}


def _build_bath(ctx: _Ctx):
    body = _shell(ctx, (0.85, 0.86, 0.88, 1.0))
    # water well
    _vis_box([ctx.sx * 0.38, ctx.sy * 0.35, ctx.sz * 0.25], (0.35, 0.55, 0.85, 0.45),
             [ctx.x, ctx.y, ctx.z + ctx.sz * 0.05], ctx.yaw)
    # rack insert
    _vis_box([ctx.sx * 0.30, ctx.sy * 0.28, 0.01], (0.70, 0.72, 0.75, 1.0),
             [ctx.x, ctx.y, ctx.z + ctx.sz * 0.15], ctx.yaw)
    _front_panel(ctx)
    return body, {
        "load_slots_xyz": [[ctx.x, ctx.y, ctx.z + ctx.sz * 0.18]],
        "approach": "top_bath",
    }


def _build_hotplate(ctx: _Ctx):
    body = _shell(ctx, (0.25, 0.26, 0.28, 1.0))
    _vis_box([ctx.sx * 0.40, ctx.sy * 0.40, 0.012], (0.85, 0.55, 0.25, 1.0),
             [ctx.x, ctx.y, ctx.z + ctx.sz / 2 + 0.01], ctx.yaw)
    _front_panel(ctx, w_frac=0.5, h_frac=0.35)
    return body, {
        "load_slots_xyz": [[ctx.x, ctx.y, ctx.z + ctx.sz / 2 + 0.03]],
        "approach": "top_plate",
    }


def _build_shaker(ctx: _Ctx):
    body = _shell(ctx, (0.20, 0.22, 0.24, 1.0))
    # platform
    _vis_box([ctx.sx * 0.42, ctx.sy * 0.40, 0.015], (0.55, 0.58, 0.62, 1.0),
             [ctx.x, ctx.y, ctx.z + ctx.sz / 2 + 0.01], ctx.yaw)
    # flask clamps
    for lx, ly in ((-0.04, -0.03), (0.04, -0.03), (-0.04, 0.03), (0.04, 0.03)):
        if abs(lx) > ctx.sx * 0.4:
            continue
        wx, wy = _rot(lx, ly, ctx.yaw)
        _vis_cyl(0.012, 0.025, (0.70, 0.72, 0.75, 1.0),
                 [ctx.x + wx, ctx.y + wy, ctx.z + ctx.sz / 2 + 0.03], ctx.yaw)
    _front_panel(ctx)
    return body, {
        "load_slots_xyz": [[ctx.x, ctx.y, ctx.z + ctx.sz / 2 + 0.04]],
        "approach": "top_platform",
    }


def _build_heat_block(ctx: _Ctx):
    body = _shell(ctx, (0.88, 0.88, 0.90, 1.0))
    _vis_box([ctx.sx * 0.38, ctx.sy * 0.38, ctx.sz * 0.25], (0.45, 0.48, 0.52, 1.0),
             [ctx.x, ctx.y, ctx.z + ctx.sz * 0.15], ctx.yaw)
    rows = max(2, int(ctx.sy / 0.04))
    cols = max(3, int(ctx.sx / 0.035))
    for r in range(min(rows, 5)):
        for c in range(min(cols, 8)):
            lx = (c - (cols - 1) / 2) * 0.028
            ly = (r - (rows - 1) / 2) * 0.032
            wx, wy = _rot(lx, ly, ctx.yaw)
            _vis_cyl(0.006, 0.014, (0.18, 0.20, 0.22, 1.0),
                     [ctx.x + wx, ctx.y + wy, ctx.z + ctx.sz * 0.35])
    _front_panel(ctx)
    return body, {"approach": "top_block"}


def _build_pipette_station(ctx: _Ctx):
    body = _shell(ctx, (0.92, 0.93, 0.94, 1.0))
    # stand + pipette bodies
    for i, lx in enumerate((-0.04, 0.0, 0.04)):
        if abs(lx) > ctx.sx * 0.4:
            continue
        wx, wy = _rot(lx, 0.0, ctx.yaw)
        _vis_cyl(0.012, ctx.sz * 0.7, (0.25, 0.45, 0.85, 1.0),
                 [ctx.x + wx, ctx.y + wy, ctx.z + ctx.sz * 0.1], ctx.yaw)
        _vis_box([0.015, 0.015, 0.04], (0.90, 0.90, 0.92, 1.0),
                 [ctx.x + wx, ctx.y + wy, ctx.z + ctx.sz * 0.45], ctx.yaw)
    return body, {"approach": "side_grasp"}


def _build_imaging(ctx: _Ctx):
    blob = ctx.key.lower()
    # Automated electrophoresis / fragment QC (TapeStation, QIAxcel, …)
    if any(t in blob for t in (
        "tapestation", "tape_station", "qiaxcel", "femto", "proteoanalyzer",
        "fragment_analyzer", "bioanalyzer", "bluepippin",
    )):
        body = _shell(ctx, (0.92, 0.93, 0.95, 1.0))
        _feet(ctx)
        _front_panel(ctx, w_frac=0.45, h_frac=0.30)
        nest_z = ctx.z + ctx.sz / 2 + 0.01
        _vis_box([0.045, 0.008, 0.055], (0.45, 0.75, 0.50, 1.0),
                 [ctx.x + ctx.sx * 0.15, ctx.y - ctx.sy * 0.15, nest_z], ctx.yaw)
        _vis_box([0.064, 0.043, 0.006], (0.85, 0.88, 0.92, 1.0),
                 [ctx.x - ctx.sx * 0.15, ctx.y - ctx.sy * 0.10, nest_z], ctx.yaw)
        px, py = ctx.front(0.01)
        _vis_box([ctx.sx * 0.20, 0.006, 0.010], (0.15, 0.75, 0.35, 1.0),
                 [ctx.x + px, ctx.y + py, ctx.z + ctx.sz * 0.28], ctx.yaw)
        return body, {
            "load_slots_xyz": [
                [ctx.x - ctx.sx * 0.15, ctx.y - ctx.sy * 0.10, nest_z + 0.01],
                [ctx.x + ctx.sx * 0.15, ctx.y - ctx.sy * 0.15, nest_z + 0.01],
            ],
            "approach": "screentape_nest",
            "automated_electrophoresis": True,
        }
    body = _shell(ctx, (0.55, 0.56, 0.58, 1.0))
    # stage
    _vis_box([ctx.sx * 0.35, ctx.sy * 0.30, 0.02], (0.75, 0.76, 0.78, 1.0),
             [ctx.x, ctx.y, ctx.z - ctx.sz * 0.1], ctx.yaw)
    # head / camera
    _vis_cyl(min(ctx.sx, ctx.sy) * 0.15, ctx.sz * 0.25, (0.25, 0.26, 0.28, 1.0),
             [ctx.x, ctx.y, ctx.z + ctx.sz * 0.25], ctx.yaw)
    _front_panel(ctx, w_frac=0.35)
    return body, {
        "load_slots_xyz": [[ctx.x, ctx.y, ctx.z - ctx.sz * 0.1 + 0.03]],
        "approach": "stage",
    }


def _build_rack(ctx: _Ctx):
    body = _shell(ctx, (0.70, 0.72, 0.75, 1.0))
    n = max(3, int(ctx.sz / 0.35))
    for i in range(n):
        fz = -0.4 + i * (0.8 / max(n - 1, 1))
        _vis_box([ctx.sx * 0.42, ctx.sy * 0.42, 0.012], (0.80, 0.82, 0.84, 1.0),
                 [ctx.x, ctx.y, ctx.z + ctx.sz * fz], ctx.yaw)
    return body, {"approach": "shelf"}


def _build_sink(ctx: _Ctx):
    body = _shell(ctx, (0.88, 0.88, 0.90, 1.0))
    _vis_box([ctx.sx * 0.35, ctx.sy * 0.30, ctx.sz * 0.15], (0.55, 0.62, 0.70, 1.0),
             [ctx.x, ctx.y, ctx.z + ctx.sz * 0.1], ctx.yaw)
    _vis_cyl(0.02, 0.12, (0.70, 0.72, 0.75, 1.0),
             [ctx.x, ctx.y + ctx.sy * 0.15, ctx.z + ctx.sz * 0.35], ctx.yaw)
    return body, {"approach": "basin"}


def _build_automation(ctx: _Ctx):
    body = _shell(ctx, (0.75, 0.78, 0.82, 1.0))
    # conveyor / deck
    _vis_box([ctx.sx * 0.42, ctx.sy * 0.25, 0.03], (0.40, 0.42, 0.45, 1.0),
             [ctx.x, ctx.y, ctx.z + ctx.sz * 0.05], ctx.yaw)
    _front_panel(ctx)
    return body, {
        "load_slots_xyz": [[ctx.x, ctx.y, ctx.z + ctx.sz * 0.08]],
        "approach": "deck",
    }


def _build_benchtop(ctx: _Ctx):
    """Default: chassis + hinged lid ajar + front panel + SBS load cue."""
    body = _shell(ctx, (0.91, 0.92, 0.93, 1.0))
    _feet(ctx)
    _front_panel(ctx, w_frac=0.5, h_frac=0.28)
    # ajar lid (shows this is a loadable instrument, not a blank brick)
    _vis_box([ctx.sx * 0.38, ctx.sy * 0.20, 0.012], (0.25, 0.55, 0.75, 1.0),
             [ctx.x, ctx.y + ctx.sy * 0.20, ctx.z + ctx.sz / 2 + 0.04], ctx.yaw)
    # SBS load pocket on top
    _vis_box([0.064, 0.043, 0.006], (0.20, 0.22, 0.25, 1.0),
             [ctx.x, ctx.y - ctx.sy * 0.05, ctx.z + ctx.sz / 2 + 0.008], ctx.yaw)
    _vis_box([0.060, 0.040, 0.003], (0.85, 0.88, 0.92, 1.0),
             [ctx.x, ctx.y - ctx.sy * 0.05, ctx.z + ctx.sz / 2 + 0.014], ctx.yaw)
    px, py = ctx.front(0.01)
    _vis_box([ctx.sx * 0.22, 0.008, 0.014], (0.15, 0.55, 0.85, 1.0),
             [ctx.x + px, ctx.y + py, ctx.z + ctx.sz * 0.32], ctx.yaw)
    return body, {
        "load_slots_xyz": [[ctx.x, ctx.y - ctx.sy * 0.05, ctx.z + ctx.sz / 2 + 0.025]],
        "approach": "top_deck",
        "lid_open": True,
    }
