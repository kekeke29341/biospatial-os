"""Insert policies for the manufacturing cell.

Mirrors `labrules.policy`: a generic nearest agent that only knows pose
tolerance, versus a clearance-aware agent that can refuse a bad pocket/part pair.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from .fixtures import FixtureSpec, PartSpec, PocketSpec
from .tolerance import InsertAttempt, evaluate_insert


REFUSE = -1


@dataclass(frozen=True)
class InsertPlan:
    policy: str
    pocket_index: int  # -1 = refuse
    predicted_ok: bool


def _clearance(pocket: PocketSpec, diameter_mm: float) -> float:
    return pocket.nominal_bore_mm - diameter_mm


def generic_nearest(fixture: FixtureSpec, free: list[int],
                    part: PartSpec, diameter_mm: float,
                    rng: np.random.Generator) -> InsertPlan:
    """Fill the lowest-index free pocket. No fixture knowledge."""
    del part, diameter_mm, rng
    if not free:
        return InsertPlan("generic_nearest", REFUSE, False)
    return InsertPlan("generic_nearest", int(free[0]), True)


def clearance_aware(fixture: FixtureSpec, free: list[int],
                    part: PartSpec, diameter_mm: float,
                    rng: np.random.Generator) -> InsertPlan:
    """Pick a free pocket whose predicted clearance is in-band; else refuse."""
    del rng, part
    ranked: list[tuple[float, int]] = []
    for idx in free:
        pocket = fixture.pockets[idx]
        c = _clearance(pocket, diameter_mm)
        if pocket.press_clearance_min_mm <= c <= pocket.press_clearance_max_mm:
            # Prefer mid-band clearance.
            mid = 0.5 * (pocket.press_clearance_min_mm + pocket.press_clearance_max_mm)
            ranked.append((abs(c - mid), idx))
    if not ranked:
        return InsertPlan("clearance_aware", REFUSE, False)
    ranked.sort()
    return InsertPlan("clearance_aware", ranked[0][1], True)


def simulate_placement(pocket: PocketSpec, part: PartSpec, diameter_mm: float,
                       rng: np.random.Generator,
                       pose_noise_mm: float = 0.8,
                       yaw_noise_deg: float = 1.5) -> InsertAttempt:
    """Synthetic residual after a competent but imperfect motion stack."""
    err_xy = float(np.abs(rng.normal(0.0, pose_noise_mm)))
    err_yaw = float(rng.normal(0.0, yaw_noise_deg))
    return InsertAttempt(
        pocket=pocket, part=part,
        err_xy_mm=err_xy, err_yaw_deg=err_yaw, diameter_mm=diameter_mm,
    )


POLICIES = {
    "generic_nearest": generic_nearest,
    "clearance_aware": clearance_aware,
}


def score_plan(plan: InsertPlan, fixture: FixtureSpec, part: PartSpec,
               diameter_mm: float, rng: np.random.Generator) -> dict:
    if plan.pocket_index == REFUSE:
        return {
            "refused": True,
            "pose_ok": True,
            "fixture_ok": False,
            "success": False,
            "reason": "refused",
            "err_xy_mm": 0.0,
            "clearance_mm": float("nan"),
        }
    pocket = fixture.pockets[plan.pocket_index]
    attempt = simulate_placement(pocket, part, diameter_mm, rng)
    report = evaluate_insert(attempt)
    return {
        "refused": False,
        "pose_ok": report.pose_ok,
        "fixture_ok": report.fixture_ok,
        "success": report.success,
        "reason": report.reason,
        "err_xy_mm": attempt.err_xy_mm,
        "clearance_mm": report.clearance_mm,
        "perched": report.perched,
    }
