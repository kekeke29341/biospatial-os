"""BioRecovery-Agent (MVP) — verify grasps and retry failures.

After each grasp attempt the agent re-observes the scene (closed perception loop)
and checks whether the target actually lifted. On failure it re-estimates the
pose and retries with a *fused* estimate — the running mean of all observations
so far, which shrinks stochastic perception error by sqrt(attempts). Every
perception snap is taken with the arm parked out of the camera's line of sight
(look-then-move) so the arm cannot occlude the target. The Enterprise version
replaces the lift heuristic with a VLM re-evaluation of the gripper image and
plans smarter recovery motions; the verify -> retry contract is identical.
"""
from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np

from ..config import WORKSPACE
from ..interfaces.messages import LabwarePose


@dataclass
class GraspOutcome:
    success: bool
    attempts: int
    body: int | None
    constraint_id: int | None
    pose: LabwarePose | None
    last_xy_error: float


def fuse_poses(history: list[LabwarePose], gate: float = 0.015) -> LabwarePose:
    """Fuse repeated observations of one object: mean translation, circular-mean yaw.

    Independent snaps carry independent noise, so averaging attempt-over-attempt
    tightens the estimate (temporal fusion). A failed grasp can *move* the object
    (the closing fingers shove it), so only observations within `gate` metres
    (XY) of the newest one are fused — older, pre-bump observations are gated
    out instead of dragging the mean toward where the object used to be.
    Rotation is fused in yaw only — labware on a bench varies in yaw, not
    roll/pitch.
    """
    if len(history) == 1:
        return history[0]
    newest = np.asarray(history[-1].translation)
    history = [h for h in history
               if np.linalg.norm(np.asarray(h.translation)[:2] - newest[:2]) <= gate]
    t = np.mean([np.asarray(h.translation) for h in history], axis=0)
    sin_sum = sum(math.sin(h.euler[2]) for h in history)
    cos_sum = sum(math.cos(h.euler[2]) for h in history)
    yaw = math.atan2(sin_sum, cos_sum)
    c, s = math.cos(yaw), math.sin(yaw)
    R = np.array([[c, -s, 0.0], [s, c, 0.0], [0.0, 0.0, 1.0]])
    latest = history[-1]
    fused = LabwarePose.from_matrix(
        label=latest.label, R=R, t=t, frame_id=latest.frame_id,
        confidence=float(np.mean([h.confidence for h in history])), key=latest.key)
    return fused


class RecoveryAgent:
    def __init__(self, world, perception, top_cam, audit,
                 max_retries: int = 2, perturb_first: bool = False,
                 park_before_look: bool = True, planner_mod=None):
        if planner_mod is None:  # default backend; imported lazily so a
            from ..motion import planner as planner_mod  # PyBullet-free process can inject its own
        self.planner = planner_mod
        self.world = world
        self.perception = perception
        self.top_cam = top_cam
        self.audit = audit
        self.max_retries = max_retries
        self.perturb_first = perturb_first
        self.park_before_look = park_before_look

    def _lookup(self, label: str, hook=None) -> LabwarePose | None:
        if self.park_before_look:
            self.planner.go_park(self.world, hook=hook)
        poses = self.perception.perceive(self.top_cam.snap())
        for pose in poses:
            if pose.label == label:
                return pose
        return None

    def _observe_lift_height(self, label: str) -> float | None:
        """Re-observe the target's height *after* a grasp (closed perception loop).

        Uses the median z of the target's visible points rather than a model
        fit: a held object is mostly hidden behind the arm, and registering the
        remaining sliver to the full model is ill-posed, whereas the visible
        surface's height answers "did it lift?" directly. Returns None if
        perception loses the target (no ground-truth fallback: the agent may
        only decide from its own sensors).
        """
        return self.perception.observed_height(self.top_cam.snap(), label)

    def grasp_with_retry(self, target_label: str, hook=None) -> GraspOutcome:
        body = None
        last_pose = None
        last_err = float("nan")
        history: list[LabwarePose] = []
        alt_yaw = 0.0  # alternate approach orientation after a reach failure

        for attempt in range(self.max_retries + 1):
            pose = self._lookup(target_label, hook=hook)
            if pose is None:
                self.audit.log("perception_miss", target=target_label, attempt=attempt)
                self.planner.go_home(self.world, hook=hook)
                continue
            history.append(pose)
            pose = fuse_poses(history)  # retries grasp the fused (averaged) estimate
            last_pose = pose
            key = pose.key
            body = self.world.bodies.get(key) if key else None
            roll, pitch, yaw = pose.euler
            self.audit.log("pose_estimate", target=target_label, attempt=attempt,
                           translation=list(pose.translation),
                           rpy=[roll, pitch, yaw], confidence=pose.confidence,
                           fused_observations=len(history))

            # A scripted first-attempt miss to demonstrate the recovery loop.
            xy_offset, yaw_offset = (0.0, 0.0), alt_yaw
            if self.perturb_first and attempt == 0:
                xy_offset, yaw_offset = (0.045, 0.0), 0.6

            # Approach from the canonical rest fold: IK re-seeded from home is
            # deterministic, where a solve straight out of the park swing is not.
            self.planner.go_home(self.world, hook=hook)
            result = self.planner.execute_pick(self.world, pose, body,
                                          xy_offset=xy_offset, yaw_offset=yaw_offset,
                                          hook=hook)
            last_err = result.target_xy_error

            # `attached` is the gripper's own object-detected signal (a real
            # parallel gripper reports it from finger stall). Lift is confirmed
            # by the camera; if the camera loses the (occluded) payload, the
            # gripper signal alone decides — never the simulator's ground truth.
            z_obs = self._observe_lift_height(target_label)
            lifted = (z_obs > WORKSPACE.table_height + 0.08) if z_obs is not None else result.attached
            success = result.attached and lifted
            self.audit.log("grasp_attempt", target=target_label, attempt=attempt,
                           attached=result.attached, lifted=lifted,
                           lift_seen=z_obs is not None,
                           xy_error=result.target_xy_error,
                           ee_xy_error=result.ee_xy_error, success=success)

            if success:
                return GraspOutcome(True, attempt + 1, body, result.constraint_id,
                                    pose, result.target_xy_error)
            # A reach failure (EE never arrived at the commanded point) is usually
            # the hand fouling on tall neighbouring equipment — the constraint
            # grasp accepts any wrist yaw, so retry with the approach rotated 90
            # degrees to change the hand's footprint around the target.
            if not result.attached and result.ee_xy_error > 0.02:
                alt_yaw = math.pi / 2 if alt_yaw == 0.0 else 0.0
                self.audit.log("approach_reoriented", target=target_label,
                               attempt=attempt, next_yaw_offset=alt_yaw)
            # Clean up a partial grasp before retrying.
            self.planner.detach(self.world, result.constraint_id, body, hook=hook)
            self.planner.go_home(self.world, hook=hook)

        return GraspOutcome(False, self.max_retries + 1, body, None,
                            last_pose, last_err)
