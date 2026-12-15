"""Fixture adjudication — manufacturing twin of `labrules.rotor`.

A pose-tolerance pass is not a seated part. Clearance outside
``[press_clearance_min, press_clearance_max]`` fails the fixture even when XY
error is well inside the vision gate — the same *pose-pass / physics-fail*
pattern IIV-Bench prices for centrifuges.
"""
from __future__ import annotations

from dataclasses import dataclass

from .fixtures import PartSpec, PocketSpec


@dataclass(frozen=True)
class InsertAttempt:
    pocket: PocketSpec
    part: PartSpec
    # Placement residual after the motion stack (mm / deg).
    err_xy_mm: float
    err_yaw_deg: float
    # Realised part diameter for this unit (within part tol).
    diameter_mm: float


@dataclass(frozen=True)
class InsertReport:
    pose_ok: bool
    fixture_ok: bool
    clearance_mm: float
    perched: bool  # outside capture radius — looks "placed", will fall
    reason: str

    @property
    def success(self) -> bool:
        return self.pose_ok and self.fixture_ok and not self.perched


def evaluate_insert(attempt: InsertAttempt) -> InsertReport:
    p = attempt.pocket
    pose_ok = (
        attempt.err_xy_mm <= p.pose_tol_xy_mm
        and abs(attempt.err_yaw_deg) <= p.pose_tol_yaw_deg
    )
    perched = attempt.err_xy_mm > p.capture_radius_mm
    clearance = p.nominal_bore_mm - attempt.diameter_mm
    if perched:
        return InsertReport(
            pose_ok=pose_ok, fixture_ok=False, clearance_mm=clearance,
            perched=True, reason="perched_outside_capture",
        )
    if clearance < p.press_clearance_min_mm:
        return InsertReport(
            pose_ok=pose_ok, fixture_ok=False, clearance_mm=clearance,
            perched=False, reason="press_jam",
        )
    if clearance > p.press_clearance_max_mm:
        return InsertReport(
            pose_ok=pose_ok, fixture_ok=False, clearance_mm=clearance,
            perched=False, reason="loose_fit",
        )
    return InsertReport(
        pose_ok=pose_ok, fixture_ok=True, clearance_mm=clearance,
        perched=False, reason="seated",
    )
