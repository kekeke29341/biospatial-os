"""Manufacturing fixture / part registry (vertical v0).

Analogous to `config.LABWARE`, but the adjudicator is **fixture physics**:
press-fit interference and positional tolerance, not centrifuge imbalance.

Numbers are representative of a light-assembly cell (snap-fit housing + shaft),
not a specific customer line. Replace with customer CAD/tolerance stack-ups
when a pilot SOW lands.
"""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class PartSpec:
    key: str
    label: str
    diameter_mm: float
    diameter_tol_mm: float
    mass_g: float


@dataclass(frozen=True)
class PocketSpec:
    """One insert site on a fixture plate."""
    index: int
    x_mm: float
    y_mm: float
    nominal_bore_mm: float
    # Pose gate (what a generic vision+IK stack optimises for).
    pose_tol_xy_mm: float = 1.5
    pose_tol_yaw_deg: float = 3.0
    # Fixture gate (what the press / snap actually requires).
    press_clearance_min_mm: float = 0.02   # too tight → jam
    press_clearance_max_mm: float = 0.35   # too loose → fall-out
    capture_radius_mm: float = 2.0         # chamfer lead-in


@dataclass(frozen=True)
class FixtureSpec:
    key: str
    label: str
    pockets: tuple[PocketSpec, ...]


# 2x2 light-assembly fixture — manufacturing twin of the 4-bucket rotor.
CELL_2X2 = FixtureSpec(
    key="cell_2x2",
    label="2x2 snap-fit housing cell",
    pockets=(
        PocketSpec(0, 0.0, 0.0, nominal_bore_mm=10.00),
        PocketSpec(1, 40.0, 0.0, nominal_bore_mm=10.00),
        PocketSpec(2, 0.0, 40.0, nominal_bore_mm=10.05),  # slightly worn bore
        PocketSpec(3, 40.0, 40.0, nominal_bore_mm=9.90),  # tight pocket
    ),
)

PART_CATALOG: dict[str, PartSpec] = {
    "shaft_nominal": PartSpec("shaft_nominal", "Ø10 shaft, nominal", 10.00, 0.05, 45.0),
    "shaft_oversize": PartSpec("shaft_oversize", "Ø10 shaft, oversize lot", 10.12, 0.04, 46.0),
    "shaft_undersize": PartSpec("shaft_undersize", "Ø10 shaft, undersize lot", 9.55, 0.05, 43.0),
}

PART_SHARES = {
    "shaft_nominal": 0.60,
    "shaft_oversize": 0.20,
    "shaft_undersize": 0.20,
}
