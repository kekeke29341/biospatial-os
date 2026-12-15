"""Choose where a mobile manipulator should park to work on a target.

Given the target's xy (e.g. a plate on a bench) the robot needs a base pose
``(x, y, yaw)`` such that

* the base footprint is collision-free (checked on the inflated grid),
* the arm's mount point is at a comfortable reach distance from the target,
* the base faces the target (arm mount is ahead of the base centre),
* the pose is reachable from the robot's current position (checked by the
  caller by planning to it; candidates come back best-first).
"""
from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np

from .occupancy import OccupancyGrid


@dataclass(frozen=True)
class BaseGeometry:
    half_length: float = 0.22     # base footprint half-size along heading (m)
    half_width: float = 0.22
    mount_offset: float = 0.12    # arm base ahead of base centre (m)
    margin: float = 0.04          # extra safety added to the footprint radius
    rear_extent: float = 0.36     # tucked elbow reaches this far behind the centre

    @property
    def radius(self) -> float:
        return math.hypot(self.half_length, self.half_width) + self.margin


def footprint_free(raw_grid: OccupancyGrid, x: float, y: float, yaw: float,
                   geom: BaseGeometry = BaseGeometry()) -> bool:
    """Oriented-rectangle footprint check on the *un-inflated* grid.

    The circular radius used for path planning is conservative for a square
    base facing a bench head-on: it keeps the centre ``radius`` (0.35 m) from
    the edge where the bumper needs only ``half_length + margin`` (0.26 m).
    Docking uses this exact check so the arm is not robbed of ~10 cm reach.
    """
    m = geom.margin
    step = raw_grid.resolution * 0.5
    a, b = np.meshgrid(np.arange(-geom.rear_extent - m, geom.half_length + m + 1e-9, step),
                       np.arange(-geom.half_width - m, geom.half_width + m + 1e-9, step))
    c, s = math.cos(yaw), math.sin(yaw)
    px = x + a * c - b * s
    py = y + a * s + b * c
    i = np.floor((px - raw_grid.origin[0]) / raw_grid.resolution).astype(int)
    j = np.floor((py - raw_grid.origin[1]) / raw_grid.resolution).astype(int)
    nx, ny = raw_grid.occ.shape
    if i.min() < 0 or j.min() < 0 or i.max() >= nx or j.max() >= ny:
        return False
    return not bool(raw_grid.occ[i, j].any())


@dataclass(frozen=True)
class DockPose:
    x: float
    y: float
    yaw: float
    reach: float          # arm-mount -> target horizontal distance (m)
    clearance: float      # distance-field clearance at the base centre (m)
    score: float

    @property
    def xy(self) -> np.ndarray:
        return np.array([self.x, self.y])


def dock_candidates(
    target_xy,
    free_grid: OccupancyGrid,
    clearance: np.ndarray,
    geom: BaseGeometry = BaseGeometry(),
    reach_range: tuple[float, float] = (0.30, 0.70),
    reach_pref: float = 0.42,
    n_angles: int = 72,
    raw_grid: OccupancyGrid | None = None,
) -> list[DockPose]:
    """Collision-free base poses around ``target_xy``, best first.

    ``free_grid`` must already be inflated by ``geom.radius``; ``clearance`` is
    the distance field of the *un-inflated* grid (used only for scoring). With
    ``raw_grid`` the pose is checked with the oriented footprint rectangle
    (``footprint_free``) instead of the circle — such a pose may lie inside
    the circle-inflated obstacle band and is reached by a straight final
    approach (``Navigator.dock_at``).
    """
    t = np.asarray(target_xy, dtype=float)[:2]
    out: list[DockPose] = []
    reaches = np.arange(reach_range[0], reach_range[1] + 1e-9, 0.02)
    for k in range(n_angles):
        th = 2 * math.pi * k / n_angles
        u = np.array([math.cos(th), math.sin(th)])  # target -> robot direction
        yaw = math.atan2(-u[1], -u[0])
        for d in reaches:
            centre = t + (d + geom.mount_offset) * u
            if raw_grid is not None:
                if not footprint_free(raw_grid, centre[0], centre[1], yaw, geom):
                    continue
            elif not free_grid.is_free(centre):
                continue
            cell = free_grid.world_to_cell(centre)
            clr = float(clearance[cell])
            score = abs(d - reach_pref) * 4.0 - min(clr, 0.6)
            out.append(DockPose(float(centre[0]), float(centre[1]), yaw,
                                float(d), clr, float(score)))
            break  # closest feasible reach along this bearing only
    out.sort(key=lambda dp: dp.score)
    return out
