"""Central configuration for BioSpatial OS (MVP).

Everything the demo can tune lives here: camera intrinsics/extrinsics, workspace
geometry, and the labware registry. In the target architecture these values come
from a calibration file and a device manifest; for the MVP they are constants.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

_REPO = Path(__file__).resolve().parents[1]
_PROXY = _REPO / "datasets" / "biospatial-labware" / "assets" / "proxies"


def _proxy(name: str) -> str | None:
    path = _PROXY / name
    return str(path) if path.exists() else None


# --- Camera -----------------------------------------------------------------
@dataclass(frozen=True)
class CameraConfig:
    """RGB-D camera parameters. `fov` is vertical field of view in degrees."""
    width: int = 640
    height: int = 480
    fov: float = 55.0
    near: float = 0.05
    far: float = 3.0

    @property
    def aspect(self) -> float:
        return self.width / self.height


# Top-down (bench overview) camera looks straight down at the workspace centre.
TOP_DOWN_CAMERA = CameraConfig()

# Eye-in-hand camera parameters (mounted near the gripper). Same intrinsics,
# extrinsics are computed dynamically from the end-effector pose at capture time.
EYE_IN_HAND_CAMERA = CameraConfig(width=320, height=240, fov=60.0, near=0.02, far=1.0)


# --- Workspace --------------------------------------------------------------
@dataclass(frozen=True)
class WorkspaceConfig:
    """Bench geometry in metres, in the world frame (z-up).

    The Franka Panda base is mounted on the bench top at (0, 0, table_height) so
    that labware placed on the same surface is comfortably within reach.
    """
    table_center: tuple[float, float, float] = (0.30, 0.0, 0.15)
    table_size: tuple[float, float, float] = (0.80, 0.90, 0.30)  # x, y, height
    table_height: float = 0.30  # top surface z (== arm base height)
    # Region on the table where labware may be randomly placed (x_min..x_max, y_min..y_max)
    place_region: tuple[float, float, float, float] = (0.30, 0.56, -0.20, 0.20)


WORKSPACE = WorkspaceConfig()


# --- Labware registry -------------------------------------------------------
@dataclass(frozen=True)
class LabwareSpec:
    """A piece of labware. `size` is the axis-aligned bounding box in metres.

    `mesh` optionally points to an STL/OBJ (biospatial-labware-mesh). When None,
    a primitive proxy of `shape` and `size` is used so the MVP runs with no assets.
    """
    key: str
    label: str
    shape: str  # "box" | "cylinder"
    size: tuple[float, float, float]
    color: tuple[float, float, float, float]
    mass: float = 0.05
    graspable: bool = True
    mesh: str | None = None
    category: str | None = None


# Canonical MVP bench registry (matches 7534b34 / 2026-09-05 gates).
# Proxy OBJ meshes are for suite/hero renders only — see LABWARE_VISUAL.
# Attaching large benchtop meshes here dropped pick-place success from
# 100% to ~40% (WP0, 2026-11-13); do not reattach without a new gate.
LABWARE: dict[str, LabwareSpec] = {
    "well_plate": LabwareSpec(
        key="well_plate", label="96-well plate", shape="box",
        size=(0.1277, 0.0855, 0.022), color=(0.85, 0.87, 0.90, 0.55), mass=0.06,
    ),
    "tube_rack": LabwareSpec(
        key="tube_rack", label="PCR tube rack", shape="box",
        size=(0.1277, 0.0855, 0.045), color=(0.20, 0.45, 0.85, 1.0), mass=0.08,
    ),
    "tip_rack": LabwareSpec(
        key="tip_rack", label="pipette tip rack", shape="box",
        size=(0.1277, 0.0855, 0.06), color=(0.95, 0.85, 0.30, 1.0), mass=0.05,
    ),
    "centrifuge": LabwareSpec(
        key="centrifuge", label="centrifuge", shape="cylinder",
        size=(0.11, 0.11, 0.12), color=(0.35, 0.35, 0.38, 1.0), mass=5.0,
        graspable=False,  # a destination, not a payload
    ),
}

# Named work stations a mobile robot can be sent to ("navigate" primitive).
# Must match sim.mobile_lab.STATION_BENCHES values.
STATION_NAMES: frozenset[str] = frozenset({
    "prep bench", "instrument bench", "imaging bench", "support bench",
})

# Optional visual meshes for suite/hero (not used by canonical build_world).
LABWARE_VISUAL: dict[str, str | None] = {
    "well_plate": _proxy("microplate_96_shallow.obj"),
    "tube_rack": _proxy("tube_rack_15ml_24.obj"),
    "tip_rack": _proxy("tip_rack_96.obj"),
    "centrifuge": _proxy("centrifuge_benchtop.obj"),
}


@dataclass
class SimConfig:
    """Top-level simulation knobs."""
    gravity: float = -9.81
    timestep: float = 1.0 / 240.0
    steps_per_action: int = 240  # ~1s of settling per motion waypoint
    # Inject synthetic depth noise on translucent labware to exercise the
    # BioDepth-Core / filter pipeline (mimics refraction/specular artifacts).
    simulate_transparency_noise: bool = True
    transparency_noise_std: float = 0.004  # metres
    transparency_dropout: float = 0.15     # fraction of translucent pixels dropped
    # Systematic depth bias over translucent mask (metres). Models refraction
    # offset / occlusion centroid shift for C2; 0.0 = off.
    depth_bias_m: float = 0.0
    seed: int = 7


SIM = SimConfig()

# Which labware keys are treated as translucent (noisy depth) by the noise model.
TRANSLUCENT_LABWARE: frozenset[str] = frozenset({"well_plate"})
