"""CL1 Gymnasium wrappers — skipped when gymnasium is not installed."""
from __future__ import annotations

import pytest

gymnasium = pytest.importorskip("gymnasium")

from biospatial_os.learning.gym_env import LabPlacementGym, MfgInsertGym, make_env


def test_lab_gym_episode_runs():
    env = LabPlacementGym(n_plates=3, seed=0)
    obs, info = env.reset(seed=1)
    assert obs.shape == env.observation_space.shape
    done = False
    steps = 0
    while not done and steps < 10:
        obs, reward, done, truncated, info = env.step(env.action_space.sample())
        steps += 1
    assert done


def test_mfg_gym_episode_runs():
    env = make_env("mfg", n_parts=3, seed=2)
    obs, _ = env.reset(seed=3)
    assert obs.shape == env.observation_space.shape
    for _ in range(3):
        obs, reward, done, truncated, info = env.step(0)
        if done:
            break
    assert isinstance(reward, float)


def test_refuse_action_is_last_index():
    env = MfgInsertGym(n_parts=1, seed=0)
    obs, _ = env.reset(seed=4)
    refuse = env.action_space.n - 1
    obs, reward, done, truncated, info = env.step(refuse)
    assert done
    assert info.get("refused") or info.get("reason") == "refused"
