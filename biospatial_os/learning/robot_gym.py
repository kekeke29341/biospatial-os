"""Step APIs for tuning one robot at a time.

CL1 (``gym_env.py``) stays the discrete placement / insert contract.
These envs are the embodiment entrance: a Franka joint-delta action on the
MuJoCo wet-lab arm, and a planar velocity action on the AMR base. The base
command is filtered by ``nav.pedestrian_avoidance`` before the pose updates.

A later full-room publish can host one policy per id from ``list_robots``.
"""
from __future__ import annotations

import math
from typing import Any

import numpy as np

from biospatial_os.nav.pedestrian_avoidance import (
    AvoidanceParams,
    decide_avoidance,
    human_collision,
)

try:
    import gymnasium as gym
    from gymnasium import spaces
except ImportError as exc:  # pragma: no cover - optional dep
    gym = None
    spaces = None
    _IMPORT_ERROR = exc
else:
    _IMPORT_ERROR = None


def require_gymnasium():
    if gym is None:
        raise ImportError(
            "gymnasium is required for robot envs. "
            "Install with: pip install -r requirements-learning.txt"
        ) from _IMPORT_ERROR


# Matches LabArmSim electric-pipette home (wetlab_home keyframe arm prefix).
_ARM_HOME = np.array([0.0, 0.2, 0.0, -1.5, 0.0, 1.5, 0.0], dtype=float)

ROBOT_IDS = ("amr_base", "franka_arm")


def list_robots() -> tuple[str, ...]:
    return ROBOT_IDS


def _arm_joint_limits(sim: Any) -> tuple[np.ndarray, np.ndarray]:
    lo = np.full(7, -2.8973, dtype=float)
    hi = np.full(7, 2.8973, dtype=float)
    for i, adr in enumerate(sim.arm_qpos_addrs[:7]):
        matches = np.where(sim.model.jnt_qposadr == adr)[0]
        if len(matches) == 0:
            continue
        j = int(matches[0])
        if int(sim.model.jnt_limited[j]):
            lo[i] = float(sim.model.jnt_range[j, 0])
            hi[i] = float(sim.model.jnt_range[j, 1])
    return lo, hi


def _reset_arm_keyframe(sim: Any) -> None:
    import mujoco

    kid = -1
    for ki in range(sim.model.nkey):
        name = mujoco.mj_id2name(sim.model, mujoco.mjtObj.mjOBJ_KEY, ki) or ""
        if name == "wetlab_home":
            kid = ki
            break
    if kid >= 0:
        mujoco.mj_resetDataKeyframe(sim.model, sim.data, kid)
    sim.detach()
    sim.penetration_frames = 0
    sim.set_arm_qpos(_ARM_HOME)
    sim.open_gripper()
    mujoco.mj_forward(sim.model, sim.data)


class AmrBaseGym(gym.Env if gym else object):
    """Holonomic base. Action is world-frame velocity in [-1, 1] (× max_speed).

    Executed XY is whatever ``decide_avoidance`` allows, so a policy cannot
    drive through a person who is inside the stop cone.
    """

    metadata = {"render_modes": []}
    robot_id = "amr_base"

    def __init__(
        self,
        *,
        max_speed: float = 0.8,
        dt: float = 0.2,
        bounds: float = 5.0,
        goal_radius: float = 0.25,
        horizon: int = 80,
        params: AvoidanceParams | None = None,
    ):
        require_gymnasium()
        super().__init__()
        self.max_speed = float(max_speed)
        self.dt = float(dt)
        self.bounds = float(bounds)
        self.goal_radius = float(goal_radius)
        self.horizon = int(horizon)
        self.params = params or AvoidanceParams()
        # xy, sin/cos yaw, goal relative, nearest human relative
        self.action_space = spaces.Box(-1.0, 1.0, shape=(2,), dtype=np.float32)
        self.observation_space = spaces.Box(
            low=-1e3, high=1e3, shape=(8,), dtype=np.float32,
        )
        self.xy = np.zeros(2, dtype=float)
        self.yaw = 0.0
        self.goal = np.array([1.0, 0.0], dtype=float)
        self.humans: list[np.ndarray] = []
        self._steps = 0

    def reset(self, *, seed: int | None = None, options: dict[str, Any] | None = None):
        super().reset(seed=seed)
        options = options or {}
        rng = np.random.default_rng(0 if seed is None else int(seed))
        if "xy" in options:
            self.xy = np.asarray(options["xy"], dtype=float)[:2].copy()
        else:
            self.xy = np.zeros(2, dtype=float)
        self.yaw = float(options.get("yaw", 0.0))
        if "goal" in options:
            self.goal = np.asarray(options["goal"], dtype=float)[:2].copy()
        else:
            ang = float(rng.uniform(-math.pi, math.pi))
            radius = float(rng.uniform(1.0, 3.0))
            self.goal = np.array([radius * math.cos(ang), radius * math.sin(ang)])
        if "humans" in options:
            self.humans = [np.asarray(h, dtype=float)[:2].copy() for h in options["humans"]]
        else:
            self.humans = []
        self._steps = 0
        return self._obs(), {}

    def _nearest_human_rel(self) -> np.ndarray:
        if not self.humans:
            return np.array([self.bounds, 0.0], dtype=float)
        best = min(self.humans, key=lambda h: float(np.linalg.norm(h - self.xy)))
        return best - self.xy

    def _obs(self) -> np.ndarray:
        rel_goal = self.goal - self.xy
        rel_h = self._nearest_human_rel()
        return np.array(
            [
                self.xy[0], self.xy[1],
                math.sin(self.yaw), math.cos(self.yaw),
                rel_goal[0], rel_goal[1],
                rel_h[0], rel_h[1],
            ],
            dtype=np.float32,
        )

    def step(self, action):
        action = np.asarray(action, dtype=float).ravel()
        cmd = np.clip(action[:2], -1.0, 1.0) * self.max_speed
        speed = float(np.linalg.norm(cmd))
        yaw_cmd = math.atan2(cmd[1], cmd[0]) if speed > 1e-4 else self.yaw
        intended = self.xy + cmd * self.dt
        decision = decide_avoidance(
            self.xy, yaw_cmd, intended, self.humans, self.params,
        )
        prev = float(np.linalg.norm(self.goal - self.xy))
        self.xy = np.clip(np.asarray(decision.xy, dtype=float)[:2], -self.bounds, self.bounds)
        self.yaw = yaw_cmd
        dist = float(np.linalg.norm(self.goal - self.xy))
        collided = human_collision(
            self.xy, self.humans, robot_radius_m=self.params.robot_radius_m,
        )
        reward = (prev - dist) - (1.0 if collided else 0.0)
        self._steps += 1
        terminated = dist <= self.goal_radius
        if terminated:
            reward += 1.0
        truncated = self._steps >= self.horizon and not terminated
        info = {
            "robot": self.robot_id,
            "avoid_action": decision.action.value,
            "avoid_reason": decision.reason,
            "xy": self.xy.copy(),
            "dist_m": dist,
            "collided": collided,
        }
        return self._obs(), float(reward), terminated, truncated, info


class FrankaArmGym(gym.Env if gym else object):
    """Fixed-base Franka on the wet-lab cell.

    Action[:7] is a joint delta in [-1, 1] × ``max_dq`` radians.
    Action[7] opens the gripper above 0.25 and closes it below -0.25.
    Observation is arm q, EE position, and target minus EE.
    """

    metadata = {"render_modes": []}
    robot_id = "franka_arm"

    def __init__(
        self,
        *,
        max_dq: float = 0.08,
        success_m: float = 0.02,
        horizon: int = 40,
        n_physics: int = 2,
    ):
        require_gymnasium()
        super().__init__()
        from biospatial_os.sim_mujoco.lab_arm import LabArmSim

        self._sim = LabArmSim.create()
        self.max_dq = float(max_dq)
        self.success_m = float(success_m)
        self.horizon = int(horizon)
        self.n_physics = int(n_physics)
        self._lo, self._hi = _arm_joint_limits(self._sim)
        self._target = np.array([0.45, 0.0, 0.35], dtype=float)
        self._steps = 0
        self.action_space = spaces.Box(-1.0, 1.0, shape=(8,), dtype=np.float32)
        self.observation_space = spaces.Box(
            low=-1e3, high=1e3, shape=(13,), dtype=np.float32,
        )

    def _q(self) -> np.ndarray:
        return np.array(
            [self._sim.data.qpos[a] for a in self._sim.arm_qpos_addrs[:7]],
            dtype=float,
        )

    def _obs(self) -> np.ndarray:
        ee = self._sim.ee_pos()
        rel = self._target - ee
        return np.concatenate([self._q(), ee, rel]).astype(np.float32)

    def reset(self, *, seed: int | None = None, options: dict[str, Any] | None = None):
        super().reset(seed=seed)
        options = options or {}
        _reset_arm_keyframe(self._sim)
        if "target" in options:
            self._target = np.asarray(options["target"], dtype=float)[:3].copy()
        else:
            rng = np.random.default_rng(0 if seed is None else int(seed))
            self._target = np.array(
                [
                    rng.uniform(0.30, 0.55),
                    rng.uniform(-0.20, 0.20),
                    rng.uniform(0.20, 0.50),
                ],
                dtype=float,
            )
        self._steps = 0
        return self._obs(), {"robot": self.robot_id, "target": self._target.copy()}

    def step(self, action):
        action = np.asarray(action, dtype=float).ravel()
        delta = np.clip(action[:7], -1.0, 1.0) * self.max_dq
        q = np.clip(self._q() + delta, self._lo, self._hi)
        self._sim.set_arm_qpos(q)
        if action.size > 7:
            grip = float(action[7])
            if grip > 0.25:
                self._sim.open_gripper()
            elif grip < -0.25:
                self._sim.close_gripper(grasp=True)
        before = int(self._sim.penetration_frames)
        self._sim.step(self.n_physics, audit_pen=True)
        pen_new = int(self._sim.penetration_frames) - before
        ee = self._sim.ee_pos()
        dist = float(np.linalg.norm(self._target - ee))
        reward = -dist - 0.05 * pen_new
        self._steps += 1
        terminated = dist <= self.success_m
        if terminated:
            reward += 1.0
        truncated = self._steps >= self.horizon and not terminated
        info = {
            "robot": self.robot_id,
            "err_m": dist,
            "penetration_frames": int(self._sim.penetration_frames),
            "q": self._q().copy(),
        }
        return self._obs(), float(reward), terminated, truncated, info


def make_robot_env(robot: str, **kwargs):
    """Build the step env for one robot id (``list_robots``)."""
    require_gymnasium()
    if robot == "amr_base":
        return AmrBaseGym(**kwargs)
    if robot == "franka_arm":
        return FrankaArmGym(**kwargs)
    known = ", ".join(ROBOT_IDS)
    raise ValueError(f"unknown robot: {robot}. known: {known}")
