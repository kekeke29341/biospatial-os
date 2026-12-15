"""AMR pedestrian avoidance: stop-and-wait + lateral refuge.

Policy (conservative, wet-lab):
1. If any human is closer than ``inflate`` (radii + min_clearance) to the
   current base, take an emergency lateral step away (REFUGE / DETOUR).
2. Else if a human is inside the forward stop cone, WAIT — unless that would
   leave the base inside an approaching human's disk, in which case REFUGE.
3. Else if the intended next pose violates clearance, try lateral offsets
   (±detour, ±2·detour); else WAIT.
4. Otherwise PROCEED.

Yields to humans; does not weave aggressively through a crowd.
"""
from __future__ import annotations

import math
from dataclasses import dataclass
from enum import Enum

import numpy as np


class AvoidAction(str, Enum):
    PROCEED = "proceed"
    WAIT = "wait"
    DETOUR = "detour"


@dataclass(frozen=True)
class AvoidanceDecision:
    action: AvoidAction
    xy: np.ndarray
    reason: str
    nearest_human_m: float
    humans_in_cone: int


@dataclass(frozen=True)
class AvoidanceParams:
    stop_distance_m: float = 1.40
    min_clearance_m: float = 0.55
    cone_half_angle_rad: float = math.radians(65)
    detour_m: float = 0.55
    robot_radius_m: float = 0.28


def _nearest_human(
    xy: np.ndarray, humans: list[np.ndarray],
) -> tuple[float, np.ndarray | None]:
    if not humans:
        return float("inf"), None
    best_d = float("inf")
    best_h: np.ndarray | None = None
    for h in humans:
        d = float(np.linalg.norm(h - xy))
        if d < best_d:
            best_d, best_h = d, h
    return best_d, best_h


def _in_forward_cone(
    robot_xy: np.ndarray,
    yaw: float,
    human_xy: np.ndarray,
    *,
    stop_distance_m: float,
    half_angle: float,
) -> bool:
    d = human_xy - robot_xy
    dist = float(np.linalg.norm(d))
    if dist > stop_distance_m or dist < 1e-6:
        return False
    heading = np.array([math.cos(yaw), math.sin(yaw)], dtype=float)
    cosang = float(np.dot(heading, d / dist))
    return cosang >= math.cos(half_angle)


def _clearance_ok(
    xy: np.ndarray,
    humans: list[np.ndarray],
    *,
    need: float,
) -> bool:
    d, _ = _nearest_human(xy, humans)
    return d >= need


def _lateral_refuge(
    robot_xy: np.ndarray,
    yaw: float,
    intended_xy: np.ndarray,
    humans: list[np.ndarray],
    nearest_h: np.ndarray,
    params: AvoidanceParams,
    need: float,
) -> np.ndarray | None:
    """Pick a lateral offset that restores clearance from all humans."""
    travel = intended_xy - robot_xy
    if float(np.linalg.norm(travel)) < 1e-6:
        travel = np.array([math.cos(yaw), math.sin(yaw)], dtype=float)
    else:
        travel = travel / float(np.linalg.norm(travel))
    lateral = np.array([-travel[1], travel[0]], dtype=float)
    # Prefer side that increases distance from nearest human
    away = robot_xy - nearest_h
    if float(np.linalg.norm(away)) > 1e-9:
        away = away / float(np.linalg.norm(away))
        prefer = 1.0 if float(np.dot(lateral, away)) >= 0.0 else -1.0
    else:
        prefer = 1.0
    for scale in (1.0, 1.5, 2.0, 2.5):
        for sign in (prefer, -prefer):
            candidate = robot_xy + sign * scale * params.detour_m * lateral
            # Also try from intended pose (slide while advancing slowly)
            cand2 = intended_xy + sign * scale * params.detour_m * lateral
            for c in (candidate, cand2):
                if _clearance_ok(c, humans, need=need):
                    mid = 0.5 * (robot_xy + c)
                    if _clearance_ok(mid, humans, need=need * 0.85):
                        return c
    return None


def decide_avoidance(
    robot_xy: np.ndarray,
    yaw: float,
    intended_xy: np.ndarray,
    humans: list[np.ndarray],
    params: AvoidanceParams | None = None,
) -> AvoidanceDecision:
    """Return next base XY and action given current pose, intent, and humans."""
    params = params or AvoidanceParams()
    robot_xy = np.asarray(robot_xy, dtype=float)[:2].copy()
    intended_xy = np.asarray(intended_xy, dtype=float)[:2].copy()
    humans = [np.asarray(h, dtype=float)[:2].copy() for h in humans]

    need = params.min_clearance_m + params.robot_radius_m  # ≈ 0.83 m centre-to-centre
    soft = params.robot_radius_m + 0.18 + 0.05  # disk contact + ε (ped radius)

    nearest_now, nearest_h = _nearest_human(robot_xy, humans)
    in_cone = sum(
        1 for h in humans
        if _in_forward_cone(
            robot_xy, yaw, h,
            stop_distance_m=params.stop_distance_m,
            half_angle=params.cone_half_angle_rad,
        )
    )

    # Emergency: already too close (human walked into us while we waited).
    if nearest_h is not None and nearest_now < need:
        refuge = _lateral_refuge(
            robot_xy, yaw, intended_xy, humans, nearest_h, params, need,
        )
        if refuge is not None:
            return AvoidanceDecision(
                AvoidAction.DETOUR, refuge, "emergency_refuge",
                _nearest_human(refuge, humans)[0], in_cone,
            )
        # Last resort: step directly away from nearest human
        away = robot_xy - nearest_h
        nrm = float(np.linalg.norm(away))
        if nrm < 1e-9:
            away = np.array([-math.sin(yaw), math.cos(yaw)], dtype=float)
            nrm = 1.0
        step = robot_xy + (away / nrm) * params.detour_m
        return AvoidanceDecision(
            AvoidAction.DETOUR, step, "emergency_away",
            _nearest_human(step, humans)[0], in_cone,
        )

    if in_cone > 0:
        # Prefer holding if still clear; if soft-close, refuge instead of freeze.
        if nearest_h is not None and nearest_now < need * 1.15:
            refuge = _lateral_refuge(
                robot_xy, yaw, intended_xy, humans, nearest_h, params, need,
            )
            if refuge is not None:
                return AvoidanceDecision(
                    AvoidAction.DETOUR, refuge, "cone_refuge",
                    _nearest_human(refuge, humans)[0], in_cone,
                )
        return AvoidanceDecision(
            AvoidAction.WAIT, robot_xy.copy(), "human_in_forward_cone",
            nearest_now, in_cone,
        )

    nearest_intent, _ = _nearest_human(intended_xy, humans)
    if nearest_intent >= need:
        return AvoidanceDecision(
            AvoidAction.PROCEED, intended_xy.copy(), "clear",
            nearest_intent, 0,
        )

    if nearest_h is not None:
        refuge = _lateral_refuge(
            robot_xy, yaw, intended_xy, humans, nearest_h, params, need,
        )
        if refuge is not None:
            return AvoidanceDecision(
                AvoidAction.DETOUR, refuge, "intent_detour",
                _nearest_human(refuge, humans)[0], 0,
            )

    return AvoidanceDecision(
        AvoidAction.WAIT, robot_xy.copy(), "no_clear_detour",
        nearest_intent, in_cone,
    )


def human_collision(
    robot_xy: np.ndarray,
    humans: list[np.ndarray],
    *,
    robot_radius_m: float = 0.28,
    human_radius_m: float = 0.22,
) -> bool:
    """True if base disk overlaps any human disk."""
    thresh = robot_radius_m + human_radius_m
    robot_xy = np.asarray(robot_xy, dtype=float)[:2]
    for h in humans:
        if float(np.linalg.norm(np.asarray(h, dtype=float)[:2] - robot_xy)) < thresh:
            return True
    return False
