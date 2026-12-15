"""Embodiment Gym step APIs. Franka cases skip without MuJoCo or menagerie."""
from __future__ import annotations

from pathlib import Path

import numpy as np
import pytest

gymnasium = pytest.importorskip("gymnasium")

from biospatial_os.learning.robot_gym import list_robots, make_robot_env

ROOT = Path(__file__).resolve().parents[1]
PANDA_XML = ROOT / "third_party" / "mujoco_menagerie" / "franka_emika_panda" / "panda.xml"


def test_list_robots_covers_base_and_arm():
    assert list_robots() == ("amr_base", "franka_arm")


def test_unknown_robot_rejected():
    with pytest.raises(ValueError, match="unknown robot"):
        make_robot_env("no_such_robot")


def test_amr_clear_path_advances():
    env = make_robot_env("amr_base")
    obs, _ = env.reset(seed=0, options={"xy": [0.0, 0.0], "goal": [2.0, 0.0], "humans": []})
    assert obs.shape == env.observation_space.shape
    obs, reward, terminated, truncated, info = env.step(np.array([1.0, 0.0]))
    assert info["avoid_action"] == "proceed"
    assert info["xy"][0] > 0.0
    assert isinstance(reward, float)
    assert not truncated


def test_amr_stops_for_human_in_cone():
    env = make_robot_env("amr_base")
    env.reset(
        seed=0,
        options={"xy": [0.0, 0.0], "yaw": 0.0, "goal": [3.0, 0.0], "humans": [[1.2, 0.0]]},
    )
    _, _, _, _, info = env.step(np.array([1.0, 0.0]))
    assert info["avoid_action"] == "wait"
    assert np.allclose(info["xy"], [0.0, 0.0])


def test_amr_goal_already_in_radius_terminates():
    env = make_robot_env("amr_base", goal_radius=0.25)
    env.reset(seed=0, options={"xy": [0.0, 0.0], "goal": [0.1, 0.0], "humans": []})
    _, reward, terminated, truncated, info = env.step(np.zeros(2))
    assert terminated
    assert not truncated
    assert reward >= 1.0
    assert info["dist_m"] <= 0.25


def test_franka_joint_delta_moves_arm():
    pytest.importorskip("mujoco")
    if not PANDA_XML.exists():
        pytest.skip("menagerie panda missing")
    env = make_robot_env("franka_arm", n_physics=2)
    obs, info = env.reset(seed=0, options={"target": [0.45, 0.0, 0.40]})
    assert obs.shape == (13,)
    assert info["robot"] == "franka_arm"
    q0 = obs[:7].copy()
    action = np.zeros(8, dtype=np.float32)
    action[0] = 1.0
    obs2, reward, terminated, truncated, info = env.step(action)
    assert abs(float(obs2[0] - q0[0])) > 1e-3
    assert obs2.shape == env.observation_space.shape
    assert "err_m" in info
    assert isinstance(reward, float)
    assert not truncated
