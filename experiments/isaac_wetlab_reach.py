"""Reach two registered points in the populated Isaac wet-lab cell.

The cell now carries the MuJoCo arm-cell labware (plates, consumables,
stand pipettes, tips, deck tubes). Targets are the welded P200 grasp and a point 6 cm above the settled
well_plate_0 origin (clear of the clutter on the deck).

    .venv-isaac\\Scripts\\python.exe experiments\\isaac_wetlab_reach.py

Gates, declared before the run:
- every authored body is still above the floor (z > -5 cm)
- the four well plates stay within 2 cm (XY) of the depenetrated spawn
- TCP within 2 cm of the P200 grasp, of a point 6 cm above well_plate_0
  and well_plate_2, and of a point 5 cm above tip_p200_0
- no body drifts more than 2 cm in XY from the depenetrated spawn
"""
from __future__ import annotations

import json
import os
import sys
import time
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "docs" / "benchmarks" / "2026-11-16" / "isaac_wetlab_reach"
GATE_M = 0.02


def main() -> int:
    from biospatial_os.sim_isaac.app import boot

    boot(headless=True)

    import numpy as np

    from biospatial_os.motion.isaac_planner import _down_R, _goto_joints, ee_position, move_to
    from biospatial_os.sim_isaac.wetlab_cell import (
        PLATE_GRASP_Z,
        RESOLVED_CENTERS,
        WETLAB_HOME,
        build_wetlab_cell,
        grasp_point,
    )

    OUT.mkdir(parents=True, exist_ok=True)
    t0 = time.perf_counter()
    world = build_wetlab_cell()
    settled = {}
    min_z = 1.0e9
    for key in world.objects:
        pos, _ = world.get_pose(key)
        if pos is None or not np.all(np.isfinite(pos)):
            raise RuntimeError(f"{key} has no finite pose")
        settled[key] = [float(v) for v in pos]
        min_z = min(min_z, float(pos[2]))
    floor_ok = min_z > -0.05

    def _reach(key: str, z_offset: float) -> dict:
        target = grasp_point(world, key, z_offset)
        above = target + np.array([0.0, 0.0, 0.18])
        move_to(world, above, _down_R(0.0), steps=60, max_rounds=3)
        move_to(world, target, _down_R(0.0), steps=80, max_rounds=4)
        end = ee_position(world)
        gap = float(np.linalg.norm(end - target))
        print(f"{key} gap_cm {gap * 100:.2f}", flush=True)
        return {
            "target_m": [float(v) for v in target],
            "ee_end_m": [float(v) for v in end],
            "gap_m": gap,
            "passed": gap <= GATE_M,
        }

    start = ee_position(world)
    drift = {}
    for key, resolved in RESOLVED_CENTERS.items():
        pos = np.array(settled[key][:2])
        drift[key] = float(np.linalg.norm(pos - np.array(resolved[:2])))
    plate_drift_ok = all(drift[f"well_plate_{i}"] <= 0.02 for i in range(4))
    loose_worst = max(drift, key=drift.get) if drift else None
    loose_ok = bool(drift) and drift[loose_worst] <= GATE_M
    pipette = _reach("pipette_p200", 0.05)
    _goto_joints(world, WETLAB_HOME, steps=80)
    plate0 = _reach("well_plate_0", PLATE_GRASP_Z + 0.05)
    _goto_joints(world, WETLAB_HOME, steps=80)
    plate2 = _reach("well_plate_2", PLATE_GRASP_Z + 0.05)
    _goto_joints(world, WETLAB_HOME, steps=80)
    tip = _reach("tip_p200_0", 0.05)
    passed = bool(
        floor_ok and plate_drift_ok and loose_ok and pipette["passed"] and plate0["passed"]
        and plate2["passed"] and tip["passed"]
    )
    report = {
        "scene": "sim_isaac.wetlab_cell",
        "source": "MuJoCo lab_arm bodies, dynamic overlaps separated by 2 mm before spawn",
        "n_bodies": len(settled),
        "min_z_m": min_z,
        "floor_ok": floor_ok,
        "plate_xy_drift_m": {f"well_plate_{i}": drift[f"well_plate_{i}"] for i in range(4)},
        "plate_drift_ok": plate_drift_ok,
        "max_xy_drift_m": drift[loose_worst] if loose_worst else None,
        "loose_xy_worst": loose_worst,
        "loose_drift_ok": loose_ok,
        "gate_m": GATE_M,
        "passed": passed,
        "ee_start_m": [float(v) for v in start],
        "pipette": pipette,
        "well_plate_0": plate0,
        "well_plate_2": plate2,
        "tip_p200_0": tip,
        "settled_m": settled,
        "seconds": round(time.perf_counter() - t0, 1),
    }
    (OUT / "report.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({
        "passed": passed,
        "n_bodies": len(settled),
        "plate_drift_ok": plate_drift_ok,
        "max_xy_drift_m": report["max_xy_drift_m"],
        "loose_xy_worst": loose_worst,
    }), flush=True)
    world.disconnect()
    return 0 if passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
