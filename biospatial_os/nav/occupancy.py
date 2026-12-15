"""2-D occupancy grid for a mobile base, built from obstacle bounding boxes.

Simulator-agnostic: the core takes axis-aligned boxes ``(min_xyz, max_xyz)``;
``from_pybullet`` is a thin adapter that reads every body's AABB. Only geometry
that intersects the robot's height band counts (floor paint and ceiling lights
do not), and the grid is inflated by the robot's footprint radius so that the
planner can treat the robot as a point.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable, Sequence

import numpy as np

Box = tuple[Sequence[float], Sequence[float]]


@dataclass
class OccupancyGrid:
    origin: tuple[float, float]   # world xy of cell (0, 0)'s lower-left corner
    resolution: float             # metres per cell
    occ: np.ndarray               # bool [nx, ny]; True = blocked

    @property
    def shape(self) -> tuple[int, int]:
        return self.occ.shape  # type: ignore[return-value]

    def world_to_cell(self, xy) -> tuple[int, int]:
        x, y = float(xy[0]), float(xy[1])
        return (int(np.floor((x - self.origin[0]) / self.resolution)),
                int(np.floor((y - self.origin[1]) / self.resolution)))

    def cell_to_world(self, cell) -> np.ndarray:
        i, j = cell
        return np.array([self.origin[0] + (i + 0.5) * self.resolution,
                         self.origin[1] + (j + 0.5) * self.resolution])

    def in_bounds(self, cell) -> bool:
        i, j = cell
        return 0 <= i < self.occ.shape[0] and 0 <= j < self.occ.shape[1]

    def is_free_cell(self, cell) -> bool:
        return self.in_bounds(cell) and not bool(self.occ[cell])

    def is_free(self, xy) -> bool:
        return self.is_free_cell(self.world_to_cell(xy))

    def segment_free(self, a, b) -> bool:
        """True if every cell sampled along a->b (half-cell spacing) is free."""
        a = np.asarray(a, dtype=float)
        b = np.asarray(b, dtype=float)
        n = max(2, int(np.ceil(np.linalg.norm(b - a) / (0.5 * self.resolution))) + 1)
        for t in np.linspace(0.0, 1.0, n):
            if not self.is_free(a + t * (b - a)):
                return False
        return True

    def distance_field(self) -> np.ndarray:
        """Approximate metric distance (m) from each cell to the nearest blocked
        cell (two-pass chamfer transform; no scipy dependency)."""
        INF = 1e9
        d = np.where(self.occ, 0.0, INF)
        nx, ny = d.shape
        s2 = np.sqrt(2.0)
        for i in range(nx):            # forward pass
            for j in range(ny):
                v = d[i, j]
                if v == 0.0:
                    continue
                if i > 0:
                    v = min(v, d[i - 1, j] + 1)
                    if j > 0:
                        v = min(v, d[i - 1, j - 1] + s2)
                    if j < ny - 1:
                        v = min(v, d[i - 1, j + 1] + s2)
                if j > 0:
                    v = min(v, d[i, j - 1] + 1)
                d[i, j] = v
        for i in range(nx - 1, -1, -1):  # backward pass
            for j in range(ny - 1, -1, -1):
                v = d[i, j]
                if v == 0.0:
                    continue
                if i < nx - 1:
                    v = min(v, d[i + 1, j] + 1)
                    if j > 0:
                        v = min(v, d[i + 1, j - 1] + s2)
                    if j < ny - 1:
                        v = min(v, d[i + 1, j + 1] + s2)
                if j < ny - 1:
                    v = min(v, d[i, j + 1] + 1)
                d[i, j] = v
        return d * self.resolution

    def inflated(self, radius: float) -> "OccupancyGrid":
        """Grid with every obstacle grown by ``radius`` metres (disk dilation)."""
        r = int(np.ceil(radius / self.resolution))
        occ = self.occ.copy()
        if r <= 0:
            return OccupancyGrid(self.origin, self.resolution, occ)
        src = self.occ
        nx, ny = src.shape
        for di in range(-r, r + 1):
            for dj in range(-r, r + 1):
                if di * di + dj * dj > r * r:
                    continue
                i0, i1 = max(0, di), min(nx, nx + di)
                j0, j1 = max(0, dj), min(ny, ny + dj)
                occ[i0:i1, j0:j1] |= src[i0 - di:i1 - di, j0 - dj:j1 - dj]
        return OccupancyGrid(self.origin, self.resolution, occ)


def from_boxes(
    boxes: Iterable[Box],
    bounds: tuple[float, float, float, float],
    resolution: float = 0.05,
    z_band: tuple[float, float] = (0.05, 1.90),
) -> OccupancyGrid:
    """Rasterise boxes whose z-extent overlaps ``z_band`` into a grid covering
    ``bounds = (x_min, x_max, y_min, y_max)``. Cells outside the bounds are
    off-map (treated as blocked by ``is_free``)."""
    x0, x1, y0, y1 = bounds
    nx = int(np.ceil((x1 - x0) / resolution))
    ny = int(np.ceil((y1 - y0) / resolution))
    occ = np.zeros((nx, ny), dtype=bool)
    for lo, hi in boxes:
        if hi[2] < z_band[0] or lo[2] > z_band[1]:
            continue
        i0 = int(np.floor((lo[0] - x0) / resolution))
        i1 = int(np.ceil((hi[0] - x0) / resolution))
        j0 = int(np.floor((lo[1] - y0) / resolution))
        j1 = int(np.ceil((hi[1] - y0) / resolution))
        i0, i1 = max(0, i0), min(nx, i1)
        j0, j1 = max(0, j0), min(ny, j1)
        if i0 < i1 and j0 < j1:
            occ[i0:i1, j0:j1] = True
    return OccupancyGrid((x0, y0), resolution, occ)


def body_boxes_pybullet(exclude: set[int] | None = None) -> list[Box]:
    """AABBs (base + every link) of all bodies in the connected PyBullet client."""
    import pybullet as p

    exclude = exclude or set()
    boxes: list[Box] = []
    for k in range(p.getNumBodies()):
        bid = p.getBodyUniqueId(k)
        if bid in exclude:
            continue
        for link in range(-1, p.getNumJoints(bid)):
            lo, hi = p.getAABB(bid, link)
            if hi[0] - lo[0] <= 0 and hi[1] - lo[1] <= 0:
                continue  # visual-only / empty link
            boxes.append((lo, hi))
    return boxes


def from_pybullet(
    bounds: tuple[float, float, float, float],
    exclude: set[int] | None = None,
    resolution: float = 0.05,
    z_band: tuple[float, float] = (0.05, 1.90),
) -> OccupancyGrid:
    return from_boxes(body_boxes_pybullet(exclude), bounds, resolution, z_band)
