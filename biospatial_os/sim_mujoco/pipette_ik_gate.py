"""Gate: IK tip-pick success vs intentional lateral miss (electric wetlab cell)."""
from __future__ import annotations

from typing import Any

import numpy as np

from biospatial_os.labrules.pipette_gates import (
    IK_BAD_LATERAL_JITTER_M,
    IK_BAD_LATERAL_M,
    IK_GOOD_DEPTH_M,
    IK_GOOD_LATERAL_MAX_M,
    IK_INSERT_DEPTH_M,
    IK_SHALLOW_DEPTH_M,
    ik_thresholds,
    passes_ik,
)
from biospatial_os.sim_mujoco.lab_arm import LabArmSim


def run_ik_tip_attach_gate(
    *,
    n_good: int = 20,
    n_bad: int = 20,
    seed: int = 0,
) -> dict[str, Any]:
    """Good press-on ≥95% seat; ≥2.5 mm lateral miss false-seat ≤5%."""
    rng = np.random.default_rng(seed)
    good_ok = 0
    bad_false = 0
    shallow_false = 0
    n_shallow = max(n_bad // 2, 1)

    for i in range(n_good):
        sim = LabArmSim.create(electric_pipette=True)
        tip_i = int(i % 4)
        depth = float(rng.uniform(*IK_GOOD_DEPTH_M))
        out = sim.pick_tip_p200_ik(
            tip_i,
            insert_depth_m=depth,
            lateral_offset_m=float(rng.uniform(0.0, IK_GOOD_LATERAL_MAX_M)),
            grasp_first=True,
        )
        if out.get("ok"):
            good_ok += 1

    for i in range(n_bad):
        sim = LabArmSim.create(electric_pipette=True)
        tip_i = int(i % 4)
        out = sim.pick_tip_p200_ik(
            tip_i,
            insert_depth_m=IK_INSERT_DEPTH_M,
            lateral_offset_m=IK_BAD_LATERAL_M + float(rng.uniform(0.0, IK_BAD_LATERAL_JITTER_M)),
            grasp_first=True,
        )
        if out.get("ok"):
            bad_false += 1

    for i in range(n_shallow):
        sim = LabArmSim.create(electric_pipette=True)
        out = sim.pick_tip_p200_ik(
            int(i % 4),
            insert_depth_m=IK_SHALLOW_DEPTH_M,  # below tip_min_depth
            lateral_offset_m=0.0,
            grasp_first=True,
        )
        if out.get("ok"):
            shallow_false += 1

    good_rate = good_ok / max(n_good, 1)
    bad_rate = bad_false / max(n_bad, 1)
    shallow_rate = shallow_false / max(n_shallow, 1)
    return {
        "gate": "pipette_ik_tip_attach",
        "pass": passes_ik(good_rate, bad_rate, shallow_rate),
        "n_good": n_good,
        "n_bad": n_bad,
        "n_shallow": n_shallow,
        "good_seat_rate": good_rate,
        "bad_false_seat_rate": bad_rate,
        "shallow_false_seat_rate": shallow_rate,
        "thresholds": ik_thresholds(),
    }
