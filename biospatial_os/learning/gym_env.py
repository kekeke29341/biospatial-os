"""Gymnasium adapters over the discrete lab / mfg decision envs (CL1).

Isaac is **not** required here. These wrappers let SB3 / RLlib train against the
same reward contract as `run_learning_cycle`. PhysX adjudication is a separate
bridge (`mfg/isaac_press.py`, `experiments/isaac_mfg_press_rig.py`).

Embodiment tuning (Franka joint deltas, AMR planar velocity) is a separate
entrypoint: ``biospatial_os.learning.robot_gym.make_robot_env``.
"""
from __future__ import annotations

from typing import Any

import numpy as np

from .envs.lab_placement import REFUSE as LAB_REFUSE
from .envs.lab_placement import LabPlacementEnv
from .envs.mfg_insert import MfgInsertEnv
from .envs.mfg_insert import REFUSE as MFG_REFUSE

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
            "gymnasium is required for CL1 wrappers. "
            "Install with: pip install -r requirements-learning.txt"
        ) from _IMPORT_ERROR


def _lab_obs_vec(env: LabPlacementEnv, obs: dict[str, Any]) -> np.ndarray:
    occ = np.array(obs["occ_pattern"], dtype=np.float32)
    return np.concatenate([
        np.array([obs["plate_i"], obs["mass_bin"], obs["n_free"]], dtype=np.float32),
        occ,
    ])


def _mfg_obs_vec(env: MfgInsertEnv, obs: dict[str, Any]) -> np.ndarray:
    occ = np.array(obs["occ_pattern"], dtype=np.float32)
    return np.concatenate([
        np.array([obs["part_i"], obs["diameter_bin"], obs["n_free"]], dtype=np.float32),
        occ,
    ])


class LabPlacementGym(gym.Env if gym else object):
    """Discrete buckets + refuse. Illegal / occupied slots are penalised by the env."""

    metadata = {"render_modes": []}

    def __init__(self, n_plates: int = 3, seed: int | None = None):
        require_gymnasium()
        super().__init__()
        self._env = LabPlacementEnv(n_plates=n_plates)
        self._n_buckets = self._env.spec.n_buckets
        # 0..n_buckets-1 = bucket, n_buckets = refuse
        self.action_space = spaces.Discrete(self._n_buckets + 1)
        self.observation_space = spaces.Box(
            low=-1e3, high=1e3, shape=(3 + self._n_buckets,), dtype=np.float32,
        )
        if seed is not None:
            self.reset(seed=seed)

    def reset(self, *, seed: int | None = None, options=None):
        super().reset(seed=seed)
        s = 0 if seed is None else int(seed)
        obs = self._env.reset(s)
        return _lab_obs_vec(self._env, obs), {}

    def step(self, action: int):
        action = int(action)
        mapped = LAB_REFUSE if action == self._n_buckets else action
        obs, reward, done, info = self._env.step(mapped)
        return _lab_obs_vec(self._env, obs), float(reward), done, False, info


class MfgInsertGym(gym.Env if gym else object):
    metadata = {"render_modes": []}

    def __init__(self, n_parts: int = 3, seed: int | None = None):
        require_gymnasium()
        super().__init__()
        self._env = MfgInsertEnv(n_parts=n_parts)
        self._n_pockets = len(self._env.fixture.pockets)
        self.action_space = spaces.Discrete(self._n_pockets + 1)
        self.observation_space = spaces.Box(
            low=-1e3, high=1e3, shape=(3 + self._n_pockets,), dtype=np.float32,
        )
        if seed is not None:
            self.reset(seed=seed)

    def reset(self, *, seed: int | None = None, options=None):
        super().reset(seed=seed)
        s = 0 if seed is None else int(seed)
        obs = self._env.reset(s)
        return _mfg_obs_vec(self._env, obs), {}

    def step(self, action: int):
        action = int(action)
        mapped = MFG_REFUSE if action == self._n_pockets else action
        obs, reward, done, info = self._env.step(mapped)
        return _mfg_obs_vec(self._env, obs), float(reward), done, False, info


def make_env(domain: str, **kwargs):
    require_gymnasium()
    if domain == "lab":
        return LabPlacementGym(**kwargs)
    if domain == "mfg":
        return MfgInsertGym(**kwargs)
    raise ValueError(f"unknown domain: {domain}")
