"""Analytic press/insert model — the manufacturing twin of rotor imbalance math.

Given bore diameter, shaft diameter, and XY placement error, predict whether
PhysX (or a real press) will seat, jam, or leave the part perched. Used as the
cheap adjudicator in the learning cycle; Isaac PhysX must track it (gate M1.0).
"""
from __future__ import annotations

from dataclasses import dataclass

from .fixtures import PocketSpec
from .tolerance import InsertAttempt, InsertReport, evaluate_insert


@dataclass(frozen=True)
class PressCase:
    bore_mm: float
    shaft_mm: float
    err_xy_mm: float
    capture_radius_mm: float = 2.0
    press_clearance_min_mm: float = 0.02
    press_clearance_max_mm: float = 0.35
    pose_tol_xy_mm: float = 1.5


def predict(case: PressCase) -> InsertReport:
    pocket = PocketSpec(
        index=0, x_mm=0.0, y_mm=0.0,
        nominal_bore_mm=case.bore_mm,
        pose_tol_xy_mm=case.pose_tol_xy_mm,
        press_clearance_min_mm=case.press_clearance_min_mm,
        press_clearance_max_mm=case.press_clearance_max_mm,
        capture_radius_mm=case.capture_radius_mm,
    )
    # PartSpec is only carried for labelling; diameter is taken from the attempt.
    from .fixtures import PartSpec
    part = PartSpec("case", "case", case.shaft_mm, 0.0, 1.0)
    return evaluate_insert(InsertAttempt(
        pocket=pocket, part=part,
        err_xy_mm=case.err_xy_mm, err_yaw_deg=0.0, diameter_mm=case.shaft_mm,
    ))


def outcome_code(report: InsertReport) -> str:
    if report.perched:
        return "perched"
    if report.reason == "press_jam":
        return "jam"
    if report.reason == "loose_fit":
        return "loose"
    if report.success:
        return "seated"
    return report.reason
