"""E3' SamplingCollisionPlanner — collision-aware 3rd ``planner_mod``.

Same public surface as ``motion.planner`` (injectable into RecoveryAgent /
Orchestrator). Paths are validated with PyBullet ``getClosestPoints`` against
world labware/clutter bodies; penetrating candidates are rejected. Plan time
is accumulated for p95 gates. No MoveIt 2 / ROS 2.
"""
from __future__ import annotations

import math
import time
from typing import Callable, Iterable, Sequence

import numpy as np
import pybullet as p

from ..config import LABWARE, SIM, WORKSPACE
from ..interfaces.messages import LabwarePose
from ..sim.world import World, FINGER_OPEN, FINGER_CLOSED
from .types import GraspResult

# Re-export load-bearing constants so call sites / tests can share them.
from .planner import (  # noqa: F401
    APPROACH_CLEARANCE,
    GRASP_XY_TOLERANCE,
    GRIPPER_LINKS,
    TRANSIT_HEIGHT,
    _attach,
    _down_orientation,
    _ik,
    _run,
    _set_gripper_collision,
    detach,
    ee_position,
    go_home,
    go_park,
    set_fingers,
)

StepHook = Callable[[], None] | None

PLANNER_ID = "sampling_collision"
PLANNER_LABEL = "SamplingCollisionPlanner (E3')"

# Contact distance < this counts as penetration (matches WP3 auditor spirit).
PENETRATION_EPS = 1e-4
# Joint-space samples along a candidate segment (inclusive endpoints).
PATH_SAMPLES = 8
# Cartesian via / lateral samples when the straight path penetrates.
MAX_VIA_SAMPLES = 24
MAX_LATERAL_M = 0.12
VIA_HEIGHT_BUMPS = (0.0, 0.08, 0.16, 0.24)


# --- plan-time / penetration metrics (episode-scoped) ------------------------
_METRICS: dict = {
    "plan_times_s": [],
    "rejected_paths": 0,
    "accepted_paths": 0,
    "penetration_queries": 0,
    "penetrations_found": 0,   # rejected during planning
    "execution_penetrations": 0,  # post-move audits; gate target = 0
}


def reset_metrics() -> None:
    _METRICS["plan_times_s"] = []
    _METRICS["rejected_paths"] = 0
    _METRICS["accepted_paths"] = 0
    _METRICS["penetration_queries"] = 0
    _METRICS["penetrations_found"] = 0
    _METRICS["execution_penetrations"] = 0


def snapshot_metrics() -> dict:
    times = list(_METRICS["plan_times_s"])
    p95 = None
    if times:
        p95 = float(np.percentile(np.asarray(times, dtype=float), 95))
    return {
        "planner_id": PLANNER_ID,
        "planner_label": PLANNER_LABEL,
        "plan_times_s": times,
        "plan_time_total_s": round(float(sum(times)), 4),
        "plan_time_p95_s": None if p95 is None else round(p95, 4),
        "rejected_paths": int(_METRICS["rejected_paths"]),
        "accepted_paths": int(_METRICS["accepted_paths"]),
        "penetration_queries": int(_METRICS["penetration_queries"]),
        "penetrations_found": int(_METRICS["penetrations_found"]),
        "execution_penetrations": int(_METRICS["execution_penetrations"]),
        "penetration_0": int(_METRICS["execution_penetrations"]) == 0,
    }


def _arm_q(world: World) -> list[float]:
    return [float(p.getJointState(world.robot, j)[0]) for j in world.arm_joints]


def _set_arm_q(world: World, q: Sequence[float]) -> None:
    for i, j in enumerate(world.arm_joints):
        p.resetJointState(world.robot, j, float(q[i]))


def obstacle_bodies(world: World, ignore: Iterable[int] = ()) -> list[int]:
    """Labware + clutter only (table/plane excluded — base is mounted on table)."""
    skip = {int(world.robot), int(world.table), int(world.plane)}
    skip.update(int(b) for b in ignore if b is not None)
    out: list[int] = []
    for bid in world.bodies.values():
        b = int(bid)
        if b not in skip:
            out.append(b)
    return out


def config_penetrates(
    world: World,
    q: Sequence[float] | None = None,
    *,
    ignore: Iterable[int] = (),
    eps: float = PENETRATION_EPS,
    record: bool = True,
) -> bool:
    """True if robot vs obstacle clearance < eps at joint config ``q`` (or current)."""
    obstacles = obstacle_bodies(world, ignore)
    if not obstacles:
        return False
    saved = None
    if q is not None:
        saved = _arm_q(world)
        _set_arm_q(world, q)
    try:
        if record:
            _METRICS["penetration_queries"] += 1
        for bid in obstacles:
            for c in p.getClosestPoints(world.robot, bid, distance=0.0):
                if float(c[8]) < eps:
                    if record:
                        _METRICS["penetrations_found"] += 1
                    return True
        return False
    finally:
        if saved is not None:
            _set_arm_q(world, saved)


def _lerp_q(a: Sequence[float], b: Sequence[float], t: float) -> list[float]:
    return [float(a[i] + (b[i] - a[i]) * t) for i in range(len(a))]


def _segment_clear(
    world: World,
    q0: Sequence[float],
    q1: Sequence[float],
    *,
    ignore: Iterable[int] = (),
    samples: int = PATH_SAMPLES,
) -> bool:
    n = max(2, int(samples))
    for i in range(n):
        t = i / (n - 1)
        if config_penetrates(world, _lerp_q(q0, q1, t), ignore=ignore):
            return False
    return True


def _ik_q(world: World, pos, orn) -> list[float] | None:
    try:
        q = _ik(world, pos, orn)
    except Exception:  # noqa: BLE001
        return None
    if q is None:
        return None
    return [float(q[i]) for i in range(len(world.arm_joints))]


def _candidate_waypoints(
    start_pos: np.ndarray,
    goal_pos: np.ndarray,
    rng: np.random.Generator,
) -> list[tuple[float, float, float]]:
    """Straight goal first, then higher vias and lateral samples."""
    gx, gy, gz = (float(goal_pos[0]), float(goal_pos[1]), float(goal_pos[2]))
    sx, sy, sz = (float(start_pos[0]), float(start_pos[1]), float(start_pos[2]))
    cands: list[tuple[float, float, float]] = [(gx, gy, gz)]
    mid = 0.5 * (start_pos + goal_pos)
    for bump in VIA_HEIGHT_BUMPS[1:]:
        cands.append((gx, gy, gz + bump))
        cands.append((float(mid[0]), float(mid[1]), max(float(mid[2]), gz) + bump))
    for _ in range(MAX_VIA_SAMPLES):
        ang = float(rng.uniform(0.0, 2.0 * math.pi))
        rad = float(rng.uniform(0.02, MAX_LATERAL_M))
        bump = float(rng.choice(VIA_HEIGHT_BUMPS))
        cands.append((gx + rad * math.cos(ang), gy + rad * math.sin(ang), gz + bump))
        cands.append((
            float(mid[0]) + 0.5 * rad * math.cos(ang),
            float(mid[1]) + 0.5 * rad * math.sin(ang),
            max(sz, gz) + bump + 0.05,
        ))
    # de-dupe while preserving order
    seen: set[tuple[float, float, float]] = set()
    uniq: list[tuple[float, float, float]] = []
    for c in cands:
        key = (round(c[0], 4), round(c[1], 4), round(c[2], 4))
        if key in seen:
            continue
        seen.add(key)
        uniq.append(c)
    return uniq


def plan_collision_free_q(
    world: World,
    pos,
    orn,
    *,
    ignore: Iterable[int] = (),
    seed: int | None = None,
) -> list[list[float]] | None:
    """Return a joint-space waypoint list from current Q to a clear IK at ``pos``.

    Rejects any segment that penetrates. Returns None if no sample is clear.
    """
    t0 = time.perf_counter()
    q_start = _arm_q(world)
    start_pos = ee_position(world)
    rng = world.rng if seed is None else np.random.default_rng(seed)
    try:
        for goal in _candidate_waypoints(start_pos, np.asarray(pos, dtype=float), rng):
            q_goal = _ik_q(world, goal, orn)
            if q_goal is None:
                continue
            # Goal itself must be clear (except ignored bodies).
            if config_penetrates(world, q_goal, ignore=ignore):
                _METRICS["rejected_paths"] += 1
                continue
            # Try direct segment, then a high via at mid-XY.
            if _segment_clear(world, q_start, q_goal, ignore=ignore):
                _METRICS["accepted_paths"] += 1
                return [q_goal]
            via_pos = (
                0.5 * (float(start_pos[0]) + goal[0]),
                0.5 * (float(start_pos[1]) + goal[1]),
                max(float(start_pos[2]), goal[2]) + 0.12,
            )
            q_via = _ik_q(world, via_pos, orn)
            if q_via is None or config_penetrates(world, q_via, ignore=ignore):
                _METRICS["rejected_paths"] += 1
                continue
            if (
                _segment_clear(world, q_start, q_via, ignore=ignore)
                and _segment_clear(world, q_via, q_goal, ignore=ignore)
            ):
                _METRICS["accepted_paths"] += 1
                return [q_via, q_goal]
            _METRICS["rejected_paths"] += 1
        return None
    finally:
        _METRICS["plan_times_s"].append(time.perf_counter() - t0)


def _drive_q(world: World, q: Sequence[float], steps: int, hook: StepHook) -> None:
    for i, j in enumerate(world.arm_joints):
        p.setJointMotorControl2(
            world.robot, j, p.POSITION_CONTROL,
            targetPosition=float(q[i]), force=240, maxVelocity=2.0,
        )
    _run(steps, hook)


def _audit_execution(world: World, ignore: Iterable[int] = ()) -> None:
    if config_penetrates(world, None, ignore=ignore, record=False):
        _METRICS["execution_penetrations"] += 1


def move_to(
    world: World,
    pos,
    orn,
    steps: int | None = None,
    hook: StepHook = None,
    settle_tol: float = 0.005,
    max_rounds: int = 4,
    ignore_bodies: Iterable[int] = (),
    require_clear: bool = True,
) -> bool:
    """Collision-checked closed-loop move. Returns False if no clear path exists."""
    n = steps if steps is not None else SIM.steps_per_action
    ignore = tuple(ignore_bodies)
    path = plan_collision_free_q(world, pos, orn, ignore=ignore)
    if path is None:
        if require_clear:
            return False
        # Explicit escape hatch (tests only): fall back to single-shot IK drive.
        q = _ik_q(world, pos, orn)
        if q is None:
            return False
        path = [q]

    for q in path:
        _drive_q(world, q, n, hook)

    # Closed-loop settle (same contract as default planner), still rejecting
    # penetrating re-solves when require_clear.
    for _ in range(max_rounds - 1):
        err = float(np.linalg.norm(ee_position(world) - np.asarray(pos, dtype=float)))
        if err <= settle_tol:
            break
        q = _ik_q(world, pos, orn)
        if q is None:
            break
        if require_clear and config_penetrates(world, q, ignore=ignore):
            break
        t0 = time.perf_counter()
        clear = (not require_clear) or _segment_clear(
            world, _arm_q(world), q, ignore=ignore,
        )
        _METRICS["plan_times_s"].append(time.perf_counter() - t0)
        if not clear:
            break
        _drive_q(world, q, n, hook)

    _audit_execution(world, ignore=ignore)
    return True


def execute_pick(
    world: World,
    pose: LabwarePose,
    body: int,
    xy_offset=(0.0, 0.0),
    yaw_offset: float = 0.0,
    hook: StepHook = None,
) -> GraspResult:
    """Approach / grasp / lift with collision-checked paths; reject if blocked."""
    _, _, yaw = pose.euler
    grasp_yaw = ((yaw + yaw_offset + math.pi / 2) % math.pi) - math.pi / 2
    orn = _down_orientation(grasp_yaw)

    cx, cy, cz = pose.translation
    tx, ty = cx + xy_offset[0], cy + xy_offset[1]
    top = WORKSPACE.table_height
    pre = (tx, ty, top + APPROACH_CLEARANCE)
    half_h = LABWARE[pose.key].size[2] / 2.0 if pose.key in LABWARE else 0.0
    grasp = (tx, ty, cz + half_h + 0.01)

    # Ignore the grasp target so the final approach may touch it; other clutter
    # must stay clear.
    ignore_others: tuple[int, ...] = ()
    ignore_with_target = (int(body),) if body is not None else ()

    set_fingers(world, FINGER_OPEN, steps=30, hook=hook)
    if not move_to(world, pre, orn, hook=hook, ignore_bodies=ignore_others):
        return GraspResult(attached=False, constraint_id=None,
                           target_xy_error=float("nan"), ee_xy_error=float("nan"))
    if not move_to(world, grasp, orn, hook=hook, ignore_bodies=ignore_with_target):
        # Retreat if possible; still a miss.
        move_to(world, pre, orn, hook=hook, ignore_bodies=ignore_others,
                require_clear=False)
        obj_pos = np.asarray(p.getBasePositionAndOrientation(body)[0])
        xy_err = float(np.linalg.norm(np.array([tx, ty]) - obj_pos[:2]))
        ee = ee_position(world)
        return GraspResult(
            attached=False, constraint_id=None, target_xy_error=xy_err,
            ee_xy_error=float(np.linalg.norm(ee[:2] - np.array([tx, ty]))),
        )

    obj_pos = np.asarray(p.getBasePositionAndOrientation(body)[0])
    xy_err = float(np.linalg.norm(np.array([tx, ty]) - obj_pos[:2]))
    ee = ee_position(world)
    ee_xy_err = float(np.linalg.norm(ee[:2] - np.array([tx, ty])))
    reached = bool(ee_xy_err <= 0.02 and abs(float(ee[2]) - grasp[2]) <= 0.03)

    set_fingers(world, FINGER_CLOSED, steps=60, hook=hook)

    constraint_id = None
    attached = bool(xy_err <= GRASP_XY_TOLERANCE and reached)
    if attached:
        constraint_id = _attach(world, body)
    # Lift while ignoring the held payload.
    ignore_lift = ignore_with_target if attached else ignore_others
    move_to(world, pre, orn, hook=hook, ignore_bodies=ignore_lift,
            require_clear=not attached)
    return GraspResult(attached=attached, constraint_id=constraint_id,
                       target_xy_error=xy_err, ee_xy_error=ee_xy_err)


def execute_place(
    world: World,
    dest_pose: LabwarePose,
    body: int,
    constraint_id: int | None,
    release_z: float | None = None,
    hook: StepHook = None,
) -> None:
    dx, dy, _ = dest_pose.translation
    top = WORKSPACE.table_height
    transit = (dx, dy, TRANSIT_HEIGHT)
    over = (dx, dy, top + APPROACH_CLEARANCE + 0.05)
    orn = _down_orientation(0.0)
    ignore = (int(body),) if body is not None else ()

    move_to(world, transit, orn, hook=hook, ignore_bodies=ignore)
    move_to(world, over, orn, hook=hook, ignore_bodies=ignore)
    if release_z is not None:
        move_to(
            world, (dx, dy, max(release_z, top + 0.02)), orn, hook=hook,
            ignore_bodies=ignore,
        )
    if constraint_id is not None:
        p.removeConstraint(constraint_id)
    p.changeDynamics(body, -1, activationState=p.ACTIVATION_STATE_WAKE_UP)
    set_fingers(world, FINGER_OPEN, steps=60, hook=hook)
    move_to(world, (dx, dy, TRANSIT_HEIGHT), orn, hook=hook, ignore_bodies=ignore)
    _set_gripper_collision(world, body, True)
