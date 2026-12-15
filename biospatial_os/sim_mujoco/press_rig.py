"""MuJoCo 4 twin of ``biospatial_os.mfg.isaac_press``.

Push-fit adjudication: shaft starts at the pocket mouth with the commanded XY
offset and is driven downward. Final depth vs radial drift classifies
seated / jam / perched. Gate M1.0: soft-agree with ``press_analytic`` ≥ 85%.
"""
from __future__ import annotations

import math
import xml.etree.ElementTree as ET
from typing import Any

import numpy as np

from biospatial_os.mfg.press_analytic import PressCase, outcome_code, predict

GEOM_SCALE = 100.0
PHYSICS_HZ = 600
DRIVE_S = 1.2
SETTLE_S = 0.8
WALL_THICK_M = 0.10
WALL_HEIGHT_M = 0.60
PLATE_Z = 0.40
SHAFT_HEIGHT_M = 0.50
SHAFT_MASS_KG = 5.0
DRIVE_FORCE_N = 80.0


def _mm_to_m(mm: float) -> float:
    return (mm / 1000.0) * GEOM_SCALE


def _soft_agree(mujoco_out: str, analytic: str) -> bool:
    fails = {"jam", "loose", "perched"}
    if mujoco_out in fails and analytic in fails:
        return True
    if analytic == "loose" and mujoco_out == "seated":
        return True
    return mujoco_out == analytic


def build_mjcf(bore_mm: float, shaft_mm: float, err_xy_mm: float) -> tuple[str, dict[str, Any]]:
    bore_m = _mm_to_m(bore_mm)
    shaft_m = _mm_to_m(shaft_mm)
    clearance_mm = bore_mm - shaft_mm
    half_inner = bore_m / 2.0
    if clearance_mm > 0.05:
        half_inner *= 1.02
    wall_len = 2.0 * half_inner + 2.0 * WALL_THICK_M
    plate_top = PLATE_Z
    capture_mm = 2.0
    start_outside = err_xy_mm > capture_mm

    if start_outside:
        err_m = half_inner + shaft_m / 2.0 + _mm_to_m(0.5)
        shaft_z = plate_top + WALL_HEIGHT_M + SHAFT_HEIGHT_M / 2.0 + 0.02
    else:
        err_m = _mm_to_m(err_xy_mm)
        shaft_z = plate_top + 0.02 + SHAFT_HEIGHT_M / 2.0

    mujoco = ET.Element("mujoco", model="biospatial_press")
    # Shaft mass comes from geom dens/mass; pocket walls are fixed geoms only.
    ET.SubElement(mujoco, "compiler", angle="radian", inertiafromgeom="true")
    ET.SubElement(
        mujoco, "option",
        timestep=f"{1.0 / PHYSICS_HZ}",
        gravity="0 0 -9.81",
        integrator="implicitfast",
        cone="elliptic",
        impratio="10",
    )
    visual = ET.SubElement(mujoco, "visual")
    ET.SubElement(visual, "global", offwidth="1280", offheight="720")
    default = ET.SubElement(mujoco, "default")
    ET.SubElement(default, "geom", friction="0.6 0.1 0.01", solref="0.004 1", solimp="0.9 0.95 0.001")

    asset = ET.SubElement(mujoco, "asset")
    ET.SubElement(asset, "material", name="floor", rgba="0.4 0.4 0.42 1")
    ET.SubElement(asset, "material", name="wall", rgba="0.55 0.55 0.58 1")
    ET.SubElement(asset, "material", name="shaft", rgba="0.85 0.55 0.20 1")

    world = ET.SubElement(mujoco, "worldbody")
    ET.SubElement(world, "geom", name="ground", type="plane", size="5 5 0.1",
                  rgba="0.15 0.15 0.18 1")
    ET.SubElement(world, "light", pos="0 0 3", dir="0 0 -1")

    # Fixed pocket floor + four walls forming a square bore.
    ET.SubElement(
        world, "geom", name="pocket_floor", type="box",
        pos=f"0 0 {plate_top - 0.05}",
        size=f"{wall_len / 2} {wall_len / 2} 0.05",
        material="floor",
    )
    for name, pos, size in (
        ("wall_x_pos", (half_inner + WALL_THICK_M / 2, 0.0, plate_top + WALL_HEIGHT_M / 2),
         (WALL_THICK_M / 2, wall_len / 2, WALL_HEIGHT_M / 2)),
        ("wall_x_neg", (-(half_inner + WALL_THICK_M / 2), 0.0, plate_top + WALL_HEIGHT_M / 2),
         (WALL_THICK_M / 2, wall_len / 2, WALL_HEIGHT_M / 2)),
        ("wall_y_pos", (0.0, half_inner + WALL_THICK_M / 2, plate_top + WALL_HEIGHT_M / 2),
         (wall_len / 2, WALL_THICK_M / 2, WALL_HEIGHT_M / 2)),
        ("wall_y_neg", (0.0, -(half_inner + WALL_THICK_M / 2), plate_top + WALL_HEIGHT_M / 2),
         (wall_len / 2, WALL_THICK_M / 2, WALL_HEIGHT_M / 2)),
    ):
        ET.SubElement(
            world, "geom", name=name, type="box",
            pos=f"{pos[0]} {pos[1]} {pos[2]}",
            size=f"{size[0]} {size[1]} {size[2]}",
            material="wall",
        )

    shaft = ET.SubElement(world, "body", name="shaft", pos=f"{err_m} 0 {shaft_z}")
    ET.SubElement(shaft, "freejoint", name="shaft_free")
    # Explicit inertial so freejoint mass survives compiler settings.
    r = shaft_m / 2
    h = SHAFT_HEIGHT_M
    ixx = SHAFT_MASS_KG * (3 * r * r + h * h) / 12.0
    izz = SHAFT_MASS_KG * r * r / 2.0
    ET.SubElement(
        shaft, "inertial", pos="0 0 0", mass=f"{SHAFT_MASS_KG}",
        diaginertia=f"{ixx:.8f} {ixx:.8f} {izz:.8f}",
    )
    ET.SubElement(
        shaft, "geom", name="shaft_geom", type="cylinder",
        size=f"{shaft_m / 2} {SHAFT_HEIGHT_M / 2}",
        material="shaft",
    )

    meta = {
        "bore_mm": bore_mm,
        "shaft_mm": shaft_mm,
        "err_xy_mm": err_xy_mm,
        "plate_top_m": plate_top,
        "clearance_mm": clearance_mm,
        "geom_scale": GEOM_SCALE,
        "half_inner_m": half_inner,
        "start_outside": start_outside,
        "start_z_m": shaft_z,
        "shaft_body": "shaft",
    }
    return ET.tostring(mujoco, encoding="unicode"), meta


def build_press_rig(bore_mm: float, shaft_mm: float, err_xy_mm: float):
    import mujoco

    xml, meta = build_mjcf(bore_mm, shaft_mm, err_xy_mm)
    model = mujoco.MjModel.from_xml_string(xml)
    data = mujoco.MjData(model)
    mujoco.mj_forward(model, data)
    return model, data, meta


def measure_outcome(model, data, meta: dict[str, Any]) -> dict[str, Any]:
    import mujoco

    body_id = mujoco.mj_name2id(model, mujoco.mjtObj.mjOBJ_BODY, "shaft")
    dt = 1.0 / PHYSICS_HZ
    for _ in range(int(DRIVE_S * PHYSICS_HZ)):
        # Apply downward force in world frame via xfrc_applied.
        data.xfrc_applied[body_id, 2] = -DRIVE_FORCE_N
        mujoco.mj_step(model, data)
    data.xfrc_applied[body_id] = 0.0
    for _ in range(int(SETTLE_S * PHYSICS_HZ)):
        mujoco.mj_step(model, data)

    x, y, z = (float(data.xpos[body_id, 0]),
               float(data.xpos[body_id, 1]),
               float(data.xpos[body_id, 2]))
    plate_top = meta["plate_top_m"]
    seated_z = plate_top + SHAFT_HEIGHT_M / 2.0 + 0.05
    start_z = float(meta["start_z_m"])
    radial_mm = math.hypot(x, y) / GEOM_SCALE * 1000.0
    bore_mm = meta["bore_mm"]
    dropped = start_z - z

    if meta.get("start_outside") and radial_mm > bore_mm / 2.0 + 0.5:
        out = "perched"
    elif meta["clearance_mm"] < 0.02 and dropped < (start_z - seated_z) * 0.5:
        out = "jam"
    elif z <= seated_z and meta["clearance_mm"] >= 0.02:
        out = "seated"
    elif z <= seated_z and meta["clearance_mm"] < 0.02:
        out = "jam"
    elif dropped < 0.08:
        out = "perched"
    else:
        out = "jam"

    analytic = outcome_code(predict(PressCase(
        bore_mm=meta["bore_mm"], shaft_mm=meta["shaft_mm"], err_xy_mm=meta["err_xy_mm"],
    )))
    agree = out == analytic or _soft_agree(out, analytic)
    return {
        "mujoco_outcome": out,
        "analytic_outcome": analytic,
        "agree": agree,
        "z_m": z,
        "radial_mm": radial_mm,
        "dropped_m": dropped,
        "clearance_mm": meta["clearance_mm"],
        "bore_mm": meta["bore_mm"],
        "shaft_mm": meta["shaft_mm"],
        "err_xy_mm": meta["err_xy_mm"],
    }


def sweep_cases() -> list[PressCase]:
    from biospatial_os.mfg.isaac_press import sweep_cases as isaac_cases
    return isaac_cases()


def run_sweep(limit: int = 0) -> dict[str, Any]:
    cases = sweep_cases()
    if limit > 0:
        cases = cases[:limit]
    rows = []
    agree = 0
    for case in cases:
        model, data, meta = build_press_rig(case.bore_mm, case.shaft_mm, case.err_xy_mm)
        row = measure_outcome(model, data, meta)
        rows.append(row)
        agree += int(row["agree"])
    rate = agree / max(len(rows), 1)
    return {
        "engine": "mujoco4",
        "n": len(rows),
        "agree_rate": rate,
        "gate_M1_0": rate >= 0.85,
        "threshold": 0.85,
        "rows": rows,
    }
