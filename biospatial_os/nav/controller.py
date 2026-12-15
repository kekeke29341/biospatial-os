"""Path-tracking controller for a holonomic (omni-wheel) base.

Pure pursuit on the waypoint polyline with velocity / acceleration / yaw-rate
limits. The output is a world-frame velocity command ``(vx, vy, wz)``; the
simulator adapter integrates it against physics (the base can be blocked).
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field

import numpy as np


def wrap(a: float) -> float:
    return (a + math.pi) % (2 * math.pi) - math.pi


@dataclass(frozen=True)
class ControllerParams:
    v_max: float = 0.6            # m/s (typical indoor AMR near people)
    a_max: float = 0.8            # m/s^2
    w_max: float = 1.2            # rad/s
    lookahead: float = 0.45       # m
    goal_tol_xy: float = 0.015    # m
    goal_tol_yaw: float = math.radians(1.5)
    slow_radius: float = 0.6      # start decelerating this close to the goal
    face_travel: bool = True      # turn toward the direction of travel in transit


@dataclass
class PathFollower:
    path: list[np.ndarray]
    goal_yaw: float
    params: ControllerParams = field(default_factory=ControllerParams)
    _v: np.ndarray = field(default_factory=lambda: np.zeros(2))
    _seg: int = 0

    def _carrot(self, xy: np.ndarray) -> np.ndarray:
        """Point ``lookahead`` ahead of the projection of xy on the path."""
        pts = self.path
        if len(pts) < 2:          # start == goal (already docked): no segment
            return pts[-1]
        # advance the active segment while we are past its end
        while self._seg < len(pts) - 2:
            a, b = pts[self._seg], pts[self._seg + 1]
            ab = b - a
            t = float(np.dot(xy - a, ab) / max(float(np.dot(ab, ab)), 1e-12))
            if t < 1.0:
                break
            self._seg += 1
        a, b = pts[self._seg], pts[self._seg + 1]
        ab = b - a
        L = float(np.linalg.norm(ab))
        t = float(np.clip(np.dot(xy - a, ab) / max(L * L, 1e-12), 0.0, 1.0))
        remaining = self.params.lookahead
        pos = a + t * ab
        seg = self._seg
        left = L * (1.0 - t)
        while remaining > left and seg < len(pts) - 2:
            remaining -= left
            seg += 1
            pos = pts[seg]
            left = float(np.linalg.norm(pts[seg + 1] - pts[seg]))
        if remaining <= left and left > 1e-9:
            d = (pts[seg + 1] - pts[seg]) / left
            pos = pos + d * remaining
        else:
            pos = pts[-1]
        return pos

    def done(self, xy, yaw) -> bool:
        goal = self.path[-1]
        return (float(np.linalg.norm(np.asarray(xy) - goal)) <= self.params.goal_tol_xy
                and abs(wrap(yaw - self.goal_yaw)) <= self.params.goal_tol_yaw)

    def command(self, xy, yaw: float, dt: float) -> tuple[float, float, float]:
        P = self.params
        xy = np.asarray(xy, dtype=float)[:2]
        goal = self.path[-1]
        to_goal = goal - xy
        dist_goal = float(np.linalg.norm(to_goal))
        carrot = self._carrot(xy) if dist_goal > P.goal_tol_xy else goal
        d = carrot - xy
        n = float(np.linalg.norm(d))
        # Speed profile: decelerate so we can stop at the goal (v^2 = 2 a s),
        # never above v_max; a final proportional term for the last centimetres.
        v_des = min(P.v_max, math.sqrt(2 * P.a_max * 0.7 * dist_goal), 2.0 * dist_goal)
        v_cmd = (d / n * v_des) if n > 1e-9 else np.zeros(2)
        dv = v_cmd - self._v
        dv_n = float(np.linalg.norm(dv))
        if dv_n > P.a_max * dt:
            dv = dv / dv_n * P.a_max * dt
        self._v = self._v + dv

        if P.face_travel and dist_goal > P.slow_radius and n > 1e-6:
            yaw_des = math.atan2(d[1], d[0])
        else:
            yaw_des = self.goal_yaw
        e = wrap(yaw_des - yaw)
        wz = float(np.clip(2.5 * e, -P.w_max, P.w_max))
        return float(self._v[0]), float(self._v[1]), wz

    def reset_velocity(self) -> None:
        self._v = np.zeros(2)
