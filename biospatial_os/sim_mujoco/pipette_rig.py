"""MuJoCo electric micropipette L1 mechanism + tip weld adjudication.

Rigid story:
  - pipette shaft (body)
  - plunger slide with two spring stages (first stop / blowout)
  - ejector slide
  - tip as free body; equality weld enabled when analytic ``seat_tip`` passes

Liquid µL is *not* simulated here — see ``labrules.pipette``. Gate L1 is tip
attach success under correct insertion vs failure under 2 mm / 5° miss.
"""
from __future__ import annotations

import math
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from typing import Any

import numpy as np

from biospatial_os.labrules.pipette import (
    P200,
    PipetteSpec,
    TipSeatReport,
    seat_tip,
)
from biospatial_os.labrules.pipette_gates import sample_l1_cases, score_l1_attach
from biospatial_os.labrules.pipette_geometry import L1, tip_pose_error

# Aliases so existing imports keep the standalone-rig numbers.
PHYSICS_HZ = L1.physics_hz
TIP_MASS_KG = L1.tip_mass_kg
PIPETTE_MASS_KG = L1.shaft_mass_kg
PLUNGER_MASS_KG = L1.plunger_mass_kg
EJECTOR_MASS_KG = L1.ejector_mass_kg
NOZZLE_Z = L1.nozzle_z_m
TIP_LENGTH = L1.tip_length_m
SEAT_DEPTH_TARGET = L1.seat_depth_target_m


def build_mjcf(
    *,
    tip_offset_xy: tuple[float, float] = (0.0, 0.0),
    tip_tilt_deg: float = 0.0,
    tip_start_depth_m: float = 0.0,
    weld_active: bool = False,
) -> str:
    """Author a standalone pipette + tip scene for attach/eject gates."""
    mujoco = ET.Element("mujoco", model="biospatial_pipette")
    ET.SubElement(mujoco, "compiler", angle="radian", inertiafromgeom="false")
    ET.SubElement(
        mujoco,
        "option",
        timestep=f"{1.0 / PHYSICS_HZ}",
        gravity="0 0 -9.81",
        integrator="implicitfast",
        cone="elliptic",
        impratio="10",
    )
    visual = ET.SubElement(mujoco, "visual")
    ET.SubElement(visual, "global", offwidth="1280", offheight="720")
    default = ET.SubElement(mujoco, "default")
    ET.SubElement(
        default,
        "geom",
        friction="0.8 0.1 0.01",
        solref="0.004 1",
        solimp="0.9 0.95 0.001",
    )

    asset = ET.SubElement(mujoco, "asset")
    ET.SubElement(asset, "material", name="shaft", rgba="0.85 0.25 0.20 1")
    ET.SubElement(asset, "material", name="plunger", rgba="0.15 0.15 0.18 1")
    ET.SubElement(asset, "material", name="ejector", rgba="0.55 0.55 0.58 1")
    ET.SubElement(asset, "material", name="tip", rgba="0.92 0.92 0.88 1")
    ET.SubElement(asset, "material", name="rack", rgba="0.95 0.85 0.25 1")

    world = ET.SubElement(mujoco, "worldbody")
    ET.SubElement(
        world,
        "geom",
        name="floor",
        type="plane",
        size="1 1 0.05",
        rgba="0.2 0.22 0.24 1",
    )
    ET.SubElement(world, "light", pos="0.2 0 0.8", dir="0 0 -1")

    # Tip rack pocket (visual + soft lateral stop); tip starts above/at cone.
    ET.SubElement(
        world,
        "geom",
        name="tip_rack",
        type="box",
        pos="0 0 0.02",
        size="0.04 0.04 0.02",
        material="rack",
        contype="1",
        conaffinity="1",
    )

    # Pipette shaft fixed in world for attach trials (robot is out of scope).
    shaft = ET.SubElement(world, "body", name="pipette", pos=f"0 0 {L1.shaft_z_m}")
    inertia = " ".join(str(v) for v in L1.shaft_inertia)
    ET.SubElement(
        shaft,
        "inertial",
        pos="0 0 0",
        mass=f"{PIPETTE_MASS_KG}",
        diaginertia=inertia,
    )
    # No freejoint — kinematic shaft; we teleport for trials.
    ET.SubElement(
        shaft,
        "geom",
        name="shaft_geom",
        type="cylinder",
        size=f"{L1.shaft_radius_m} {L1.shaft_half_height_m}",
        material="shaft",
        contype="0",
        conaffinity="0",
    )
    # Tapered nozzle (visual / contact proxy).
    ET.SubElement(
        shaft,
        "geom",
        name="nozzle",
        type="cylinder",
        size=f"{L1.nozzle_radius_m} {L1.nozzle_half_height_m}",
        pos=f"0 0 {NOZZLE_Z + L1.nozzle_half_height_m}",
        material="shaft",
        contype="1",
        conaffinity="1",
    )
    ET.SubElement(
        shaft,
        "site",
        name="nozzle_tip",
        pos=f"0 0 {NOZZLE_Z}",
        size="0.002",
        rgba="1 0 0 1",
    )

    # Plunger: slide along +Z; 0 = fully up, positive = pressed down.
    plunger = ET.SubElement(shaft, "body", name="plunger", pos="0 0 0.08")
    ET.SubElement(
        plunger,
        "inertial",
        pos="0 0 0",
        mass=f"{PLUNGER_MASS_KG}",
        diaginertia="1e-6 1e-6 1e-6",
    )
    # Two-stage feel: soft to first stop (0..0.008), stiffer toward blowout.
    ET.SubElement(
        plunger,
        "joint",
        name="plunger_slide",
        type="slide",
        axis="0 0 -1",
        limited="true",
        range=f"0 {L1.plunger_travel_m}",
        stiffness="40",
        damping="0.5",
        springref="0",
    )
    ET.SubElement(
        plunger,
        "geom",
        name="plunger_btn",
        type="cylinder",
        size="0.006 0.008",
        material="plunger",
        contype="0",
        conaffinity="0",
    )

    # Ejector button / sleeve (separate slide).
    ejector = ET.SubElement(shaft, "body", name="ejector", pos="0.012 0 0.05")
    ET.SubElement(
        ejector,
        "inertial",
        pos="0 0 0",
        mass=f"{EJECTOR_MASS_KG}",
        diaginertia="1e-6 1e-6 1e-6",
    )
    ET.SubElement(
        ejector,
        "joint",
        name="ejector_slide",
        type="slide",
        axis="0 0 -1",
        limited="true",
        range=f"0 {L1.ejector_travel_m}",
        stiffness="80",
        damping="0.8",
        springref="0",
    )
    ET.SubElement(
        ejector,
        "geom",
        name="ejector_btn",
        type="box",
        size="0.004 0.006 0.01",
        material="ejector",
        contype="0",
        conaffinity="0",
    )

    # Tip free body — placement relative to nozzle for the trial.
    # tip_start_depth_m: how far the nozzle has entered the tip (positive = deeper).
    tip_z = L1.shaft_z_m + NOZZLE_Z - tip_start_depth_m - TIP_LENGTH / 2.0
    tip_x, tip_y = tip_offset_xy
    # Tilt about Y.
    tilt = math.radians(tip_tilt_deg)
    tip = ET.SubElement(
        world,
        "body",
        name="tip",
        pos=f"{tip_x} {tip_y} {tip_z}",
        euler=f"0 {tilt} 0",
    )
    ET.SubElement(
        tip,
        "freejoint",
        name="tip_free",
    )
    ET.SubElement(
        tip,
        "inertial",
        pos="0 0 0",
        mass=f"{TIP_MASS_KG}",
        diaginertia="2e-8 2e-8 1e-8",
    )
    ET.SubElement(
        tip,
        "geom",
        name="tip_geom",
        type="cylinder",
        size=f"{L1.tip_radius_m} {L1.tip_half_height_m}",
        material="tip",
        contype="1",
        conaffinity="1",
        mass=f"{TIP_MASS_KG}",
    )
    # Decorative liquid column (alpha 0 until set_tip_liquid_visual).
    ET.SubElement(
        tip,
        "geom",
        name="tip_liquid",
        type="cylinder",
        size=f"{L1.liquid_radius_m} {L1.liquid_half_height_m}",
        pos="0 0 -0.005",
        rgba="0.25 0.55 0.95 0",
        contype="0",
        conaffinity="0",
    )
    ET.SubElement(
        tip,
        "site",
        name="tip_mouth",
        pos=f"0 0 {L1.tip_half_height_m}",
        size="0.002",
        rgba="0 1 0 1",
    )

    eq = ET.SubElement(mujoco, "equality")
    # Weld tip to pipette shaft; inactive until seating passes.
    weld = ET.SubElement(
        eq,
        "weld",
        name="weld_tip",
        body1="pipette",
        body2="tip",
        anchor=f"0 0 {NOZZLE_Z - TIP_LENGTH / 2.0}",
    )
    # MuJoCo 3+: active attribute; also toggled at runtime via eq_active.
    if not weld_active:
        weld.set("active", "false")

    actuator = ET.SubElement(mujoco, "actuator")
    ET.SubElement(
        actuator,
        "position",
        name="plunger_cmd",
        joint="plunger_slide",
        kp="200",
        ctrlrange=f"0 {L1.plunger_travel_m}",
    )
    ET.SubElement(
        actuator,
        "position",
        name="ejector_cmd",
        joint="ejector_slide",
        kp="300",
        ctrlrange=f"0 {L1.ejector_travel_m}",
    )

    sensor = ET.SubElement(mujoco, "sensor")
    ET.SubElement(sensor, "jointpos", name="plunger_pos", joint="plunger_slide")
    ET.SubElement(sensor, "jointpos", name="ejector_pos", joint="ejector_slide")

    return ET.tostring(mujoco, encoding="unicode")


@dataclass
class PipetteHandles:
    model: Any
    data: Any
    spec: PipetteSpec
    tip_welded: bool = False


def build_rig(
    *,
    spec: PipetteSpec | None = None,
    tip_offset_xy: tuple[float, float] = (0.0, 0.0),
    tip_tilt_deg: float = 0.0,
    tip_start_depth_m: float = 0.0,
    weld_active: bool = False,
) -> PipetteHandles:
    import mujoco

    xml = build_mjcf(
        tip_offset_xy=tip_offset_xy,
        tip_tilt_deg=tip_tilt_deg,
        tip_start_depth_m=tip_start_depth_m,
        weld_active=weld_active,
    )
    model = mujoco.MjModel.from_xml_string(xml)
    data = mujoco.MjData(model)
    mujoco.mj_forward(model, data)
    return PipetteHandles(
        model=model,
        data=data,
        spec=spec or P200,
        tip_welded=weld_active,
    )


def _eq_index(model: Any, name: str) -> int:
    import mujoco

    for i in range(model.neq):
        en = mujoco.mj_id2name(model, mujoco.mjtObj.mjOBJ_EQUALITY, i) or ""
        if en == name:
            return i
    return -1


def set_weld(handles: PipetteHandles, active: bool) -> bool:
    import mujoco

    i = _eq_index(handles.model, "weld_tip")
    if i < 0:
        return False
    handles.model.eq_active0[i] = 1 if active else 0
    handles.data.eq_active[i] = 1 if active else 0
    handles.tip_welded = bool(active)
    mujoco.mj_forward(handles.model, handles.data)
    return True


def measure_tip_pose(handles: PipetteHandles) -> dict[str, float]:
    """Depth / angle / lateral of tip mouth relative to nozzle site."""
    import mujoco

    mid_n = mujoco.mj_name2id(handles.model, mujoco.mjtObj.mjOBJ_SITE, "nozzle_tip")
    mid_t = mujoco.mj_name2id(handles.model, mujoco.mjtObj.mjOBJ_SITE, "tip_mouth")
    n = handles.data.site_xpos[mid_n].copy()
    t = handles.data.site_xpos[mid_t].copy()
    bid = mujoco.mj_name2id(handles.model, mujoco.mjtObj.mjOBJ_BODY, "tip")
    # xmat is 3x3 row-major; column 2 is local Z in world.
    z_axis = handles.data.xmat[bid].reshape(3, 3)[:, 2]
    return tip_pose_error(n, t, z_axis)


def try_attach(
    handles: PipetteHandles,
    *,
    depth_m: float | None = None,
    angle_deg: float | None = None,
    lateral_m: float | None = None,
) -> TipSeatReport:
    """Analytic seat on measured (or overridden) pose; enable weld if seated."""
    pose = measure_tip_pose(handles)
    d = pose["depth_m"] if depth_m is None else float(depth_m)
    a = pose["angle_deg"] if angle_deg is None else float(angle_deg)
    lat = pose["lateral_m"] if lateral_m is None else float(lateral_m)
    report = seat_tip(handles.spec, depth_m=d, angle_deg=a, lateral_m=lat)
    set_weld(handles, report.seated)
    return report


def eject(handles: PipetteHandles) -> bool:
    """Fire ejector command briefly and release tip weld."""
    import mujoco

    ok = set_weld(handles, False)
    # Drive ejector to end of travel.
    handles.data.ctrl[1] = L1.ejector_travel_m
    for _ in range(int(0.2 * PHYSICS_HZ)):
        mujoco.mj_step(handles.model, handles.data)
    handles.data.ctrl[1] = 0.0
    return ok


def set_plunger(handles: PipetteHandles, frac: float) -> None:
    """Map 0..1 first-stop, >1 blowout onto plunger slide ctrl."""
    import mujoco

    first = handles.spec.first_stop_stroke_m
    blow = handles.spec.blowout_stroke_m(handles.spec.vmax_ul)
    f = float(frac)
    pos = first * f if f <= 1.0 else first + (blow - first) * min(f - 1.0, 1.0)
    handles.data.ctrl[0] = float(np.clip(pos, 0.0, blow))
    for _ in range(int(0.15 * PHYSICS_HZ)):
        mujoco.mj_step(handles.model, handles.data)


def set_tip_liquid_visual(handles: PipetteHandles, volume_ul: float, capacity_ul: float = 220.0) -> None:
    """Scale a decorative tip-fill geom by filled fraction (visual only, no fluid).

    Requires a geom named ``tip_liquid`` (added by ``build_mjcf``). Zero volume
    makes the geom tiny so it disappears visually.
    """
    import mujoco

    gid = mujoco.mj_name2id(handles.model, mujoco.mjtObj.mjOBJ_GEOM, "tip_liquid")
    if gid < 0:
        return
    frac = float(np.clip(volume_ul / max(capacity_ul, 1e-6), 0.0, 1.0))
    # size = (radius, half-height); keep radius, scale height.
    handles.model.geom_size[gid, 0] = L1.liquid_radius_m
    handles.model.geom_size[gid, 1] = max(0.0005, 0.018 * frac)
    handles.model.geom_rgba[gid, 3] = 0.55 if frac > 1e-6 else 0.0
    mujoco.mj_forward(handles.model, handles.data)


def run_attach_trial(
    *,
    depth_m: float,
    angle_deg: float = 0.0,
    lateral_m: float = 0.0,
    spec: PipetteSpec | None = None,
) -> dict[str, Any]:
    """One L1 trial: build scene with commanded insertion, adjudicate seat."""
    # Place tip so commanded depth/angle/lateral match the analytic inputs.
    # tip_offset_xy ≈ lateral; tip_tilt_deg ≈ angle; tip_start_depth_m ≈ depth.
    handles = build_rig(
        spec=spec or P200,
        tip_offset_xy=(lateral_m, 0.0),
        tip_tilt_deg=angle_deg,
        tip_start_depth_m=depth_m,
        weld_active=False,
    )
    # Use commanded values for the gate (pose measure can be noisy at t=0).
    report = try_attach(
        handles,
        depth_m=depth_m,
        angle_deg=angle_deg,
        lateral_m=lateral_m,
    )
    return {
        "seated": report.seated,
        "outcome": report.outcome,
        "depth_m": report.depth_m,
        "angle_deg": report.angle_deg,
        "lateral_m": report.lateral_m,
        "weld_active": handles.tip_welded,
        "reason": report.reason,
    }


def run_tip_rack_episode(
    *,
    n_tips: int = 8,
    miss_every: int = 0,
    seed: int = 0,
    spec: PipetteSpec | None = None,
) -> dict[str, Any]:
    """Pick tips from a virtual rack: good depth each time; optional injected miss.

    ``miss_every=k`` forces a 2.5 mm lateral miss on every k-th tip (k>0).
    """
    rng = np.random.default_rng(seed)
    sp = spec or P200
    results: list[dict[str, Any]] = []
    for i in range(n_tips):
        depth = float(rng.uniform(sp.tip_min_depth_m, sp.tip_min_depth_m + 0.002))
        if miss_every > 0 and (i + 1) % miss_every == 0:
            lat = sp.tip_max_lateral_m + 0.0025
            ang = 0.0
        else:
            lat = float(rng.uniform(0.0, sp.tip_max_lateral_m * 0.3))
            ang = float(rng.uniform(0.0, sp.tip_max_angle_deg * 0.3))
        results.append(
            run_attach_trial(depth_m=depth, angle_deg=ang, lateral_m=lat, spec=sp)
        )
    seated = sum(1 for r in results if r["seated"])
    return {
        "n_tips": n_tips,
        "seated": seated,
        "seat_rate": seated / max(n_tips, 1),
        "results": results,
    }


def sweep_attach_gate(
    *,
    n_good: int = 100,
    n_bad_lateral: int = 50,
    n_bad_angle: int = 50,
    seed: int = 0,
    spec: PipetteSpec | None = None,
) -> dict[str, Any]:
    """L1 gate: correct insert ≥95% seat; 2 mm or 5° miss ≤5% false seat."""
    rng = np.random.default_rng(seed)
    sp = spec or P200
    cases = sample_l1_cases(
        rng, sp, n_good=n_good, n_bad_lateral=n_bad_lateral, n_bad_angle=n_bad_angle
    )
    results = []
    for case in cases:
        trial = run_attach_trial(
            depth_m=case["depth_m"],
            angle_deg=case["angle_deg"],
            lateral_m=case["lateral_m"],
            spec=sp,
        )
        trial["kind"] = case["kind"]
        results.append(trial)
    return score_l1_attach(results, n_good=n_good, n_bad=n_bad_lateral + n_bad_angle)
