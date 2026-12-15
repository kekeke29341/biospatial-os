"""Cross-engine pipette geometry.

MuJoCo MJCF and the Isaac PhysX rig both read this module. Shaft axis is -Z
in the pipette body frame. Lengths are metres.

Two scenes are explicit, because their numbers already differ:

* ``L1`` — standalone shaft for the attach gate (no arm).
* ``ARM`` — electric P200, yellow tips, and liquid-deck tubes on the wetlab cell.
"""
from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np


@dataclass(frozen=True)
class L1RigGeom:
    """Standalone attach-gate rig. Matches ``sim_mujoco/pipette_rig.py``."""

    physics_hz: int = 1000
    shaft_z_m: float = 0.18
    shaft_radius_m: float = 0.008
    shaft_half_height_m: float = 0.07
    shaft_mass_kg: float = 0.08
    shaft_inertia: tuple[float, float, float] = (0.0002, 0.0002, 0.00005)
    nozzle_radius_m: float = 0.0035
    nozzle_half_height_m: float = 0.02
    nozzle_z_m: float = -0.10
    tip_radius_m: float = 0.004
    tip_half_height_m: float = 0.025
    tip_mass_kg: float = 0.001
    tip_inertia: tuple[float, float, float] = (2e-8, 2e-8, 1e-8)
    plunger_mass_kg: float = 0.005
    plunger_travel_m: float = 0.012
    plunger_first_stop_m: float = 0.008
    ejector_mass_kg: float = 0.004
    ejector_travel_m: float = 0.015
    seat_depth_target_m: float = 0.005
    liquid_radius_m: float = 0.0025
    liquid_half_height_m: float = 0.0005

    @property
    def tip_length_m(self) -> float:
        return 2.0 * self.tip_half_height_m

    def nozzle_world(self, shaft_xyz: tuple[float, float, float] | None = None) -> np.ndarray:
        origin = np.array(shaft_xyz if shaft_xyz is not None else (0.0, 0.0, self.shaft_z_m), dtype=float)
        return origin + np.array([0.0, 0.0, self.nozzle_z_m])

    def tip_center_world(
        self,
        *,
        depth_m: float,
        lateral_m: float,
        shaft_xyz: tuple[float, float, float] | None = None,
    ) -> np.ndarray:
        """Tip body origin for a commanded insert. Lateral is along +X."""
        nozzle = self.nozzle_world(shaft_xyz)
        return nozzle + np.array([lateral_m, 0.0, -float(depth_m) - self.tip_half_height_m])

    def tip_axis(self, tilt_deg: float) -> np.ndarray:
        """Tip local +Z after a rotation about Y (MuJoCo euler ``0 tilt 0``)."""
        tilt = math.radians(float(tilt_deg))
        return np.array([math.sin(tilt), 0.0, math.cos(tilt)], dtype=float)

    def tip_quat_wxyz(self, tilt_deg: float) -> np.ndarray:
        """Scalar-first quaternion for the same Y rotation (Isaac Sim convention)."""
        half = math.radians(float(tilt_deg)) * 0.5
        return np.array([math.cos(half), 0.0, math.sin(half), 0.0], dtype=float)

    def tip_mouth_world(
        self,
        *,
        depth_m: float,
        lateral_m: float,
        tilt_deg: float = 0.0,
        shaft_xyz: tuple[float, float, float] | None = None,
    ) -> np.ndarray:
        center = self.tip_center_world(
            depth_m=depth_m, lateral_m=lateral_m, shaft_xyz=shaft_xyz
        )
        return center + self.tip_axis(tilt_deg) * self.tip_half_height_m


L1 = L1RigGeom()


def tip_pose_error(
    nozzle_xyz,
    tip_mouth_xyz,
    tip_z_axis,
) -> dict[str, float]:
    """Depth, lateral, and tilt of a tip mouth relative to a nozzle point.

    Same reduction ``pipette_rig.measure_tip_pose`` used before this module
    existed: lateral is the XY miss, depth is the absolute Z separation, tilt
    is the angle between the tip axis and world +Z.
    """
    nozzle = np.asarray(nozzle_xyz, dtype=float).reshape(3)
    mouth = np.asarray(tip_mouth_xyz, dtype=float).reshape(3)
    axis = np.asarray(tip_z_axis, dtype=float).reshape(3)
    delta = nozzle - mouth
    lateral = float(math.hypot(delta[0], delta[1]))
    depth = float(-delta[2]) if delta[2] < 0.0 else float(delta[2])
    nrm = float(np.linalg.norm(axis))
    z = float(axis[2] / nrm) if nrm > 0.0 else 1.0
    cosang = float(np.clip(abs(z), -1.0, 1.0))
    angle_deg = float(math.degrees(math.acos(cosang)))
    return {
        "depth_m": depth,
        "lateral_m": lateral,
        "angle_deg": angle_deg,
        "nozzle_z": float(nozzle[2]),
        "tip_mouth_z": float(mouth[2]),
    }


@dataclass(frozen=True)
class DeckTube:
    name: str
    x: float
    y: float
    z: float
    rgba: str
    role: str  # source | dest | waste


@dataclass(frozen=True)
class ArmCellGeom:
    """Electric P200 on the wetlab Franka cell. Lengths match the MJCF fragment."""

    shaft_pos: tuple[float, float, float] = (0.12, 0.22, 0.15)
    shaft_radius_m: float = 0.007
    shaft_half_height_m: float = 0.10
    shaft_mass_kg: float = 0.07
    nozzle_radius_m: float = 0.0035
    nozzle_half_height_m: float = 0.02
    nozzle_geom_z_m: float = -0.11
    nozzle_site_z_m: float = -0.13
    grasp_z_m: float = 0.05
    plunger_z_m: float = 0.09
    plunger_radius_m: float = 0.006
    plunger_half_height_m: float = 0.008
    plunger_mass_kg: float = 0.005
    plunger_travel_m: float = 0.012
    ejector_pos: tuple[float, float, float] = (0.012, 0.0, 0.05)
    ejector_size_m: tuple[float, float, float] = (0.004, 0.006, 0.01)
    ejector_mass_kg: float = 0.004
    ejector_travel_m: float = 0.015
    tip_radius_m: float = 0.004
    tip_half_height_m: float = 0.022
    tip_mass_kg: float = 0.001
    tube_radius_m: float = 0.012
    tube_half_height_m: float = 0.025
    tube_mouth_z_m: float = 0.028
    tube_bottom_z_m: float = 0.008
    deck_plate_pos: tuple[float, float, float] = (0.48, 0.04, 0.01)
    deck_plate_half_m: tuple[float, float, float] = (0.14, 0.08, 0.008)


ARM = ArmCellGeom()

ARM_TIP_ORIGINS: tuple[tuple[float, float, float], ...] = (
    (0.53, 0.10, 0.07),
    (0.57, 0.10, 0.07),
    (0.53, 0.14, 0.07),
    (0.57, 0.14, 0.07),
)

ARM_DECK_TUBES: tuple[DeckTube, ...] = (
    DeckTube("well_A1", 0.40, 0.08, 0.05, "0.15 0.45 0.85 1", "source"),
    DeckTube("well_B1", 0.48, 0.08, 0.05, "0.85 0.85 0.80 1", "dest"),
    DeckTube("well_B2", 0.56, 0.08, 0.05, "0.85 0.85 0.80 1", "dest"),
    DeckTube("well_B3", 0.40, 0.00, 0.05, "0.85 0.85 0.80 1", "dest"),
    DeckTube("well_C1", 0.48, 0.00, 0.05, "0.70 0.85 0.70 1", "dest"),
    DeckTube("well_C2", 0.56, 0.00, 0.05, "0.70 0.85 0.70 1", "dest"),
    DeckTube("well_D1", 0.40, -0.04, 0.05, "0.55 0.75 0.90 1", "dest"),
    DeckTube("well_waste", 0.62, 0.22, 0.05, "0.92 0.55 0.12 1", "waste"),
)
