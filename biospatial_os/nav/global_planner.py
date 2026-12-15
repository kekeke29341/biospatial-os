"""Global path planning on an inflated occupancy grid.

A* over the 8-connected grid with a clearance cost (cells close to obstacles
are more expensive, so routes keep to the middle of aisles), followed by a
line-of-sight shortcut pass that turns the staircase into a few straight
segments the base controller can track.
"""
from __future__ import annotations

import heapq
import math

import numpy as np

from .occupancy import OccupancyGrid


class NoPathError(RuntimeError):
    pass


_NEIGHBOURS = [(-1, 0, 1.0), (1, 0, 1.0), (0, -1, 1.0), (0, 1, 1.0),
               (-1, -1, math.sqrt(2)), (-1, 1, math.sqrt(2)),
               (1, -1, math.sqrt(2)), (1, 1, math.sqrt(2))]


def _nearest_free(grid: OccupancyGrid, cell, max_r: int = 10):
    if grid.is_free_cell(cell):
        return cell
    i, j = cell
    for r in range(1, max_r + 1):
        best = None
        for di in range(-r, r + 1):
            for dj in range(-r, r + 1):
                if max(abs(di), abs(dj)) != r:
                    continue
                c = (i + di, j + dj)
                if grid.is_free_cell(c):
                    d = di * di + dj * dj
                    if best is None or d < best[0]:
                        best = (d, c)
        if best is not None:
            return best[1]
    return None


def astar(grid: OccupancyGrid, start_xy, goal_xy, *,
          clearance: np.ndarray | None = None,
          clearance_weight: float = 2.0,
          clearance_soft_m: float = 0.5,
          snap_start: bool = True) -> list[np.ndarray]:
    """Cell-centre path from start to goal (world xy). Raises NoPathError.

    ``clearance`` is the grid's distance field (m) of the *un-inflated* map;
    cells with less than ``clearance_soft_m`` clearance pay up to
    ``clearance_weight`` extra cost per step.
    """
    s = grid.world_to_cell(start_xy)
    g = grid.world_to_cell(goal_xy)
    if snap_start:
        # The base may sit just inside the inflation margin (e.g. docked at a
        # bench); allow it to leave by snapping to the nearest free cell.
        s2 = _nearest_free(grid, s)
        if s2 is None:
            raise NoPathError(f"start {tuple(start_xy)} is enclosed")
        s = s2
    if not grid.is_free_cell(g):
        raise NoPathError(f"goal {tuple(goal_xy)} is not free")

    def h(c):
        return math.hypot(c[0] - g[0], c[1] - g[1])

    def extra(c):
        if clearance is None:
            return 0.0
        d = float(clearance[c])
        if d >= clearance_soft_m:
            return 0.0
        return clearance_weight * (1.0 - d / clearance_soft_m)

    open_heap: list[tuple[float, float, tuple[int, int]]] = [(h(s), 0.0, s)]
    came: dict[tuple[int, int], tuple[int, int]] = {}
    best_g = {s: 0.0}
    closed: set[tuple[int, int]] = set()
    while open_heap:
        _, gc, c = heapq.heappop(open_heap)
        if c in closed:
            continue
        if c == g:
            break
        closed.add(c)
        for di, dj, w in _NEIGHBOURS:
            n = (c[0] + di, c[1] + dj)
            if not grid.is_free_cell(n) or n in closed:
                continue
            if di and dj and not (grid.is_free_cell((c[0] + di, c[1]))
                                  and grid.is_free_cell((c[0], c[1] + dj))):
                continue  # no corner cutting
            ng = gc + w * (1.0 + extra(n))
            if ng < best_g.get(n, float("inf")):
                best_g[n] = ng
                came[n] = c
                heapq.heappush(open_heap, (ng + h(n), ng, n))
    else:
        raise NoPathError(f"no path {tuple(start_xy)} -> {tuple(goal_xy)}")

    cells = [g]
    while cells[-1] != s:
        cells.append(came[cells[-1]])
    cells.reverse()
    return [grid.cell_to_world(c) for c in cells]


def shortcut(grid: OccupancyGrid, pts: list[np.ndarray]) -> list[np.ndarray]:
    """Greedy line-of-sight simplification (keeps endpoints)."""
    if len(pts) <= 2:
        return list(pts)
    out = [pts[0]]
    i = 0
    while i < len(pts) - 1:
        j = len(pts) - 1
        while j > i + 1 and not grid.segment_free(pts[i], pts[j]):
            j -= 1
        out.append(pts[j])
        i = j
    return out


def plan_path(grid: OccupancyGrid, start_xy, goal_xy, *,
              clearance: np.ndarray | None = None) -> list[np.ndarray]:
    """Waypoints from the actual start to the exact goal (world xy)."""
    raw = astar(grid, start_xy, goal_xy, clearance=clearance)
    pts = shortcut(grid, raw)
    pts[0] = np.asarray(start_xy, dtype=float)[:2]
    pts[-1] = np.asarray(goal_xy, dtype=float)[:2]
    return pts


def path_length(pts: list[np.ndarray]) -> float:
    return float(sum(np.linalg.norm(np.asarray(b) - np.asarray(a))
                     for a, b in zip(pts, pts[1:])))
