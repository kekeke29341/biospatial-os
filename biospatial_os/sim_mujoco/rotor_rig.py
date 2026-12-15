"""MuJoCo 4 twin of ``experiments/isaac_rotor_rig.py``.

Same mechanical story: housing on a spring/damper prismatic mount, rotor spun
by a velocity actuator, bucket loads bolted to the disc. Gate G1 is identical
— measured housing amplitude must track analytic |U| with Pearson r ≥ 0.95 and
slope within ±25% of theory.
"""
from __future__ import annotations

import math
import xml.etree.ElementTree as ET
from dataclasses import dataclass

import numpy as np

# Keep constants aligned with the Isaac rig so cross-engine slopes are comparable.
BENCH_Z = 0.30
HOUSING_SIZE = (0.30, 0.30, 0.20)
HOUSING_MASS = 5.0
ROTOR_RADIUS = 0.14
ROTOR_HEIGHT = 0.02
ROTOR_MASS = 1.5
BUCKET_RADIUS = 0.10
LOAD_SIZE = (0.06, 0.06, 0.02)
MOUNT_STIFFNESS = 70_000.0
MOUNT_DAMPING = 70.0
MOUNT_TRAVEL = 0.05
PHYSICS_HZ = 2000
SPINUP_S = 3.0
MEASURE_S = 2.0


def _box_size(sx: float, sy: float, sz: float) -> str:
    return f"{sx} {sy} {sz}"


def build_mjcf(
    load_masses_g: list[float],
    rpm: float,
    *,
    mount_stiffness: float | None = None,
    mount_damping: float | None = None,
) -> str:
    """Author an MJCF string for one loaded rotor at the requested spin rate.

    ``mount_stiffness`` / ``mount_damping`` default to the G1 constants. Pass a
    softer pair only for *visual* demos — gate measurements must keep defaults.
    """
    housing_z = BENCH_Z + HOUSING_SIZE[2] / 2.0
    rotor_z = housing_z + HOUSING_SIZE[2] / 2.0 + 0.03
    load_z = ROTOR_HEIGHT / 2.0 + LOAD_SIZE[2] / 2.0 + 0.001
    omega = rpm * 2.0 * math.pi / 60.0
    k = MOUNT_STIFFNESS if mount_stiffness is None else mount_stiffness
    c = MOUNT_DAMPING if mount_damping is None else mount_damping

    mujoco = ET.Element("mujoco", model="biospatial_rotor")
    # Explicit <inertial> owns mass — geom density must not rewrite the load CoM.
    ET.SubElement(mujoco, "compiler", angle="radian", inertiafromgeom="false")
    ET.SubElement(
        mujoco, "option",
        timestep=f"{1.0 / PHYSICS_HZ}",
        gravity="0 0 -9.81",
        integrator="implicitfast",
    )
    visual = ET.SubElement(mujoco, "visual")
    ET.SubElement(visual, "global", offwidth="1280", offheight="720")
    default = ET.SubElement(mujoco, "default")
    ET.SubElement(default, "geom", contype="0", conaffinity="0", friction="1 0.5 0.01")
    ET.SubElement(default, "joint", damping="0.0")

    asset = ET.SubElement(mujoco, "asset")
    ET.SubElement(asset, "texture", name="grid", type="2d", builtin="checker",
                  width="512", height="512", rgb1=".2 .3 .4", rgb2=".3 .4 .5")
    ET.SubElement(asset, "material", name="grid", texture="grid", texrepeat="4 4",
                  reflectance=".1")
    ET.SubElement(asset, "material", name="housing", rgba="0.35 0.35 0.38 1")
    ET.SubElement(asset, "material", name="rotor", rgba="0.75 0.76 0.80 1")
    ET.SubElement(asset, "material", name="load", rgba="0.85 0.55 0.20 1")

    world = ET.SubElement(mujoco, "worldbody")
    ET.SubElement(world, "geom", name="floor", type="plane", size="2 2 0.05",
                  material="grid")
    ET.SubElement(world, "light", pos="0 0 2", dir="0 0 -1", diffuse="0.8 0.8 0.8")

    # World-anchored slide for the housing (1-DoF X spring/damper mount).
    housing = ET.SubElement(
        world, "body", name="housing",
        pos=f"0 0 {housing_z}",
    )
    ET.SubElement(
        housing, "inertial",
        pos="0 0 0", mass=f"{HOUSING_MASS}",
        diaginertia="0.08 0.08 0.08",
    )
    ET.SubElement(
        housing, "joint", name="mount", type="slide", axis="1 0 0",
        limited="true", range=f"{-MOUNT_TRAVEL} {MOUNT_TRAVEL}",
        stiffness=f"{k}", damping=f"{c}",
    )
    ET.SubElement(
        housing, "geom", name="housing_geom", type="box",
        size=_box_size(HOUSING_SIZE[0] / 2, HOUSING_SIZE[1] / 2, HOUSING_SIZE[2] / 2),
        material="housing",
    )

    rotor = ET.SubElement(
        housing, "body", name="rotor",
        pos=f"0 0 {rotor_z - housing_z}",
    )
    ET.SubElement(
        rotor, "inertial",
        pos="0 0 0", mass=f"{ROTOR_MASS}",
        diaginertia="0.015 0.015 0.03",
    )
    ET.SubElement(rotor, "joint", name="spindle", type="hinge", axis="0 0 1")
    ET.SubElement(
        rotor, "geom", name="rotor_geom", type="cylinder",
        size=f"{ROTOR_RADIUS} {ROTOR_HEIGHT / 2}", material="rotor",
    )

    n = len(load_masses_g)
    for i, mass_g in enumerate(load_masses_g):
        if mass_g <= 0.0:
            continue
        theta = 2.0 * math.pi * i / n
        x = BUCKET_RADIUS * math.cos(theta)
        y = BUCKET_RADIUS * math.sin(theta)
        load = ET.SubElement(
            rotor, "body", name=f"load_{i}",
            pos=f"{x} {y} {load_z}",
        )
        mass_kg = mass_g / 1000.0
        # Compact inertia for a small cuboid so composite CoM stays solver-faithful.
        hx, hy, hz = LOAD_SIZE[0] / 2, LOAD_SIZE[1] / 2, LOAD_SIZE[2] / 2
        ixx = mass_kg * (hy * hy + hz * hz) / 3.0
        iyy = mass_kg * (hx * hx + hz * hz) / 3.0
        izz = mass_kg * (hx * hx + hy * hy) / 3.0
        ET.SubElement(
            load, "inertial", pos="0 0 0", mass=f"{mass_kg}",
            diaginertia=f"{ixx:.8f} {iyy:.8f} {izz:.8f}",
        )
        ET.SubElement(
            load, "geom", name=f"load_{i}_geom", type="box",
            size=_box_size(hx, hy, hz), material="load",
        )

    actuator = ET.SubElement(mujoco, "actuator")
    # Velocity servo holding spin rate against imbalance.
    ET.SubElement(
        actuator, "velocity", name="spindle_drive", joint="spindle",
        kv="5", ctrlrange=f"{-omega * 2} {omega * 2}",
    )

    sensor = ET.SubElement(mujoco, "sensor")
    ET.SubElement(sensor, "jointpos", name="mount_x", joint="mount")
    ET.SubElement(sensor, "jointvel", name="spindle_w", joint="spindle")

    return ET.tostring(mujoco, encoding="unicode")


@dataclass
class RotorHandles:
    model: object
    data: object
    mount_adr: int
    spindle_adr: int
    total_mass: float
    rpm: float


def build_rig(
    load_masses_g: list[float],
    rpm: float,
    *,
    mount_stiffness: float | None = None,
    mount_damping: float | None = None,
) -> RotorHandles:
    import mujoco

    xml = build_mjcf(
        load_masses_g, rpm,
        mount_stiffness=mount_stiffness, mount_damping=mount_damping,
    )
    model = mujoco.MjModel.from_xml_string(xml)
    data = mujoco.MjData(model)
    mount_adr = model.sensor("mount_x").adr
    spindle_adr = model.sensor("spindle_w").adr
    total_mass = HOUSING_MASS + ROTOR_MASS + sum(m for m in load_masses_g if m > 0) / 1000.0
    # Seed the velocity actuator.
    omega = rpm * 2.0 * math.pi / 60.0
    data.ctrl[0] = omega
    mujoco.mj_forward(model, data)
    return RotorHandles(model, data, mount_adr, spindle_adr, total_mass, rpm)


def measure_amplitude(handles: RotorHandles) -> dict:
    import mujoco

    model, data = handles.model, handles.data
    omega = handles.rpm * 2.0 * math.pi / 60.0
    for _ in range(int(SPINUP_S * PHYSICS_HZ)):
        mujoco.mj_step(model, data)

    n = int(MEASURE_S * PHYSICS_HZ)
    xs = np.empty(n, dtype=float)
    spin_rate = np.empty(n, dtype=float)
    for i in range(n):
        mujoco.mj_step(model, data)
        xs[i] = float(np.asarray(data.sensordata[handles.mount_adr]).reshape(-1)[0])
        spin_rate[i] = float(np.asarray(data.sensordata[handles.spindle_adr]).reshape(-1)[0])

    t = np.arange(n) / PHYSICS_HZ
    xs_ac = xs - xs.mean()
    phasor = np.dot(xs_ac, np.exp(-1j * omega * t))
    return {
        "amp_dft_mm": float(2.0 * abs(phasor) / n * 1000.0),
        "amp_p2p_mm": float((xs.max() - xs.min()) * 1000.0),
        "mean_x_mm": float(xs.mean() * 1000.0),
        "measured_rpm": float(np.mean(spin_rate) * 60.0 / (2.0 * math.pi)),
    }


def theory_amplitude_mm(u_kg_m: float, total_mass: float, omega: float) -> float:
    num = u_kg_m * omega * omega
    den = math.hypot(MOUNT_STIFFNESS - total_mass * omega * omega,
                     MOUNT_DAMPING * omega)
    return 1000.0 * num / den


def sweep(deltas_g: list[float], rpm: float = 600.0,
          base_mass_g: float = 100.0) -> dict:
    omega = rpm * 2.0 * math.pi / 60.0
    rows = []
    for delta in deltas_g:
        masses = [base_mass_g + delta, 0.0, base_mass_g, 0.0]
        handles = build_rig(masses, rpm)
        meas = measure_amplitude(handles)
        u_g_mm = delta * BUCKET_RADIUS * 1000.0
        u_kg_m = u_g_mm * 1.0e-6
        rows.append({
            "delta_g": delta,
            "equiv_g": delta,
            "u_g_mm": u_g_mm,
            "total_mass_kg": round(handles.total_mass, 4),
            "theory_amp_mm": round(theory_amplitude_mm(u_kg_m, handles.total_mass, omega), 6),
            **{k: round(v, 6) for k, v in meas.items()},
        })

    x = np.array([r["u_g_mm"] for r in rows])
    y = np.array([r["amp_dft_mm"] for r in rows])
    th = np.array([r["theory_amp_mm"] for r in rows])
    pearson = float(np.corrcoef(x, y)[0, 1]) if len(rows) >= 2 else float("nan")
    slope = float(np.polyfit(x, y, 1)[0]) if len(rows) >= 2 else float("nan")
    slope_theory = float(np.polyfit(x, th, 1)[0]) if len(rows) >= 2 else float("nan")
    ratio = slope / slope_theory if slope_theory else float("nan")
    return {
        "engine": "mujoco4",
        "rpm": rpm,
        "omega_rad_s": omega,
        "mount_stiffness_n_m": MOUNT_STIFFNESS,
        "mount_damping_ns_m": MOUNT_DAMPING,
        "physics_hz": PHYSICS_HZ,
        "points": rows,
        "pearson_r": pearson,
        "slope_mm_per_g_mm": slope,
        "slope_theory_mm_per_g_mm": slope_theory,
        "slope_ratio": ratio,
        "gate_g1_pass": bool(
            pearson >= 0.95 and len(rows) >= 6 and slope_theory
            and abs(ratio - 1.0) <= 0.25
        ),
    }


def write_demo_xml(path: str, load_masses_g: list[float] | None = None,
                   rpm: float = 600.0) -> str:
    """Write a Studio-openable MJCF for the unbalanced demo load."""
    from pathlib import Path
    masses = load_masses_g or [220.0, 0.0, 100.0, 0.0]
    xml = build_mjcf(masses, rpm)
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(xml, encoding="utf-8")
    return str(p)
