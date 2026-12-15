"""Frozen pipette gate numbers shared by MuJoCo and Isaac.

A simulator reports a pose or a liquid outcome. This module decides pass/fail
and emits the JSON fields already written to ``pipette_gates.json``.
"""
from __future__ import annotations

from typing import Any

import numpy as np

from biospatial_os.labrules.pipette import PipetteSpec, seat_tip
from biospatial_os.labrules.pipette_geometry import tip_pose_error

# L1 attach, L2 ISO, L3 audit, and the IK tip-pick gate.
ATTACH_GOOD_MIN = 0.95
ATTACH_BAD_MAX = 0.05
ISO_GOOD_MIN = 0.95
ISO_DIRECTION_MIN = 0.95
AUDIT_DETECT_MIN = 0.95
AUDIT_FALSE_POS_MAX = 0.05

# IK sampler (electric wetlab cell). Lateral miss starts at 2.5 mm.
IK_GOOD_DEPTH_M = (0.0045, 0.0065)
IK_GOOD_LATERAL_MAX_M = 0.0008
IK_BAD_LATERAL_M = 0.0025
IK_BAD_LATERAL_JITTER_M = 0.001
IK_INSERT_DEPTH_M = 0.005
IK_SHALLOW_DEPTH_M = 0.001

# L1 sampler extras beyond the spec's own seat limits.
L1_GOOD_DEPTH_EXTRA_M = 0.003
L1_GOOD_FRACTION = 0.4
L1_BAD_LATERAL_EXTRA_M = 0.002
L1_BAD_LATERAL_JITTER_M = 0.002
L1_BAD_ANGLE_EXTRA_DEG = 5.0
L1_BAD_ANGLE_JITTER_DEG = 5.0


def l1_thresholds() -> dict[str, float]:
    return {"good_min": ATTACH_GOOD_MIN, "bad_max": ATTACH_BAD_MAX}


def l2_thresholds() -> dict[str, float]:
    return {
        "good_within_iso_min": ISO_GOOD_MIN,
        "known_direction_min": ISO_DIRECTION_MIN,
    }


def l3_thresholds() -> dict[str, float]:
    return {"detect_min": AUDIT_DETECT_MIN, "false_pos_max": AUDIT_FALSE_POS_MAX}


def ik_thresholds() -> dict[str, float]:
    return {"good_min": ATTACH_GOOD_MIN, "bad_max": ATTACH_BAD_MAX}


def passes_l1(good_rate: float, bad_false_rate: float) -> bool:
    return good_rate >= ATTACH_GOOD_MIN and bad_false_rate <= ATTACH_BAD_MAX


def passes_l2(good_rate: float, shallow_rate: float, fast_rate: float) -> bool:
    return (
        good_rate >= ISO_GOOD_MIN
        and shallow_rate >= ISO_DIRECTION_MIN
        and fast_rate >= ISO_DIRECTION_MIN
    )


def passes_l3(detect_rate: float, false_pos_rate: float) -> bool:
    return detect_rate >= AUDIT_DETECT_MIN and false_pos_rate <= AUDIT_FALSE_POS_MAX


def passes_ik(good_rate: float, bad_rate: float, shallow_rate: float) -> bool:
    return (
        good_rate >= ATTACH_GOOD_MIN
        and bad_rate <= ATTACH_BAD_MAX
        and shallow_rate <= ATTACH_BAD_MAX
    )


def adjudicate_tip_pose(spec: PipetteSpec, nozzle_xyz, tip_mouth_xyz, tip_z_axis) -> dict[str, Any]:
    """Seat verdict from a measured nozzle / mouth / axis. No simulator types."""
    err = tip_pose_error(nozzle_xyz, tip_mouth_xyz, tip_z_axis)
    report = seat_tip(
        spec,
        depth_m=err["depth_m"],
        angle_deg=err["angle_deg"],
        lateral_m=err["lateral_m"],
    )
    return {
        "seated": report.seated,
        "outcome": report.outcome,
        "depth_m": report.depth_m,
        "angle_deg": report.angle_deg,
        "lateral_m": report.lateral_m,
        "reason": report.reason,
        "nozzle_z": err["nozzle_z"],
        "tip_mouth_z": err["tip_mouth_z"],
    }


def sample_l1_cases(
    rng: np.random.Generator,
    spec: PipetteSpec,
    *,
    n_good: int,
    n_bad_lateral: int,
    n_bad_angle: int,
) -> list[dict[str, Any]]:
    """Commanded inserts for the L1 attach gate. RNG order matches the MuJoCo sweep."""
    cases: list[dict[str, Any]] = []
    for _ in range(n_good):
        cases.append({
            "kind": "good",
            "depth_m": float(rng.uniform(
                spec.tip_min_depth_m, spec.tip_min_depth_m + L1_GOOD_DEPTH_EXTRA_M
            )),
            "angle_deg": float(rng.uniform(0.0, spec.tip_max_angle_deg * L1_GOOD_FRACTION)),
            "lateral_m": float(rng.uniform(0.0, spec.tip_max_lateral_m * L1_GOOD_FRACTION)),
        })
    for _ in range(n_bad_lateral):
        cases.append({
            "kind": "bad_lateral",
            "depth_m": float(rng.uniform(
                spec.tip_min_depth_m, spec.tip_min_depth_m + L1_GOOD_DEPTH_EXTRA_M
            )),
            "angle_deg": 0.0,
            "lateral_m": float(
                spec.tip_max_lateral_m
                + L1_BAD_LATERAL_EXTRA_M
                + rng.uniform(0.0, L1_BAD_LATERAL_JITTER_M)
            ),
        })
    for _ in range(n_bad_angle):
        cases.append({
            "kind": "bad_angle",
            "depth_m": float(rng.uniform(
                spec.tip_min_depth_m, spec.tip_min_depth_m + L1_GOOD_DEPTH_EXTRA_M
            )),
            "angle_deg": float(
                spec.tip_max_angle_deg
                + L1_BAD_ANGLE_EXTRA_DEG
                + rng.uniform(0.0, L1_BAD_ANGLE_JITTER_DEG)
            ),
            "lateral_m": 0.0,
        })
    return cases


def score_l1_attach(
    results: list[dict[str, Any]],
    *,
    n_good: int | None = None,
    n_bad: int | None = None,
) -> dict[str, Any]:
    """L1 JSON. Each result needs ``kind`` (good / bad_lateral / bad_angle) and ``seated``."""
    good = [r for r in results if r.get("kind") == "good"]
    bad_l = [r for r in results if r.get("kind") == "bad_lateral"]
    bad_a = [r for r in results if r.get("kind") == "bad_angle"]
    n_g = n_good if n_good is not None else len(good)
    n_bl = len(bad_l)
    n_ba = len(bad_a)
    good_rate = sum(1 for t in good if t.get("seated")) / max(len(good), 1)
    bad_l_false = sum(1 for t in bad_l if t.get("seated")) / max(len(bad_l), 1)
    bad_a_false = sum(1 for t in bad_a if t.get("seated")) / max(len(bad_a), 1)
    bad_false = sum(1 for t in bad_l + bad_a if t.get("seated")) / max(len(bad_l) + len(bad_a), 1)
    return {
        "gate": "pipette_L1_attach",
        "pass": passes_l1(good_rate, bad_false),
        "n_good": n_g,
        "n_bad": n_bad if n_bad is not None else n_bl + n_ba,
        "good_seat_rate": good_rate,
        "bad_lateral_false_seat": bad_l_false,
        "bad_angle_false_seat": bad_a_false,
        "bad_false_seat_rate": bad_false,
        "thresholds": l1_thresholds(),
    }
