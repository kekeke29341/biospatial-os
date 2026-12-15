"""Unit tests for pedestrian avoidance policy (no PyBullet required)."""
from __future__ import annotations

import math

import numpy as np

from biospatial_os.nav.pedestrian_avoidance import (
    AvoidAction,
    AvoidanceParams,
    decide_avoidance,
    human_collision,
)


def test_clear_path_proceeds():
    robot = np.array([0.0, 0.0])
    intended = np.array([1.0, 0.0])
    humans = [np.array([5.0, 5.0])]
    d = decide_avoidance(robot, 0.0, intended, humans)
    assert d.action == AvoidAction.PROCEED
    assert np.allclose(d.xy, intended)


def test_human_ahead_waits():
    robot = np.array([0.0, 0.0])
    intended = np.array([0.5, 0.0])
    humans = [np.array([1.15, 0.0])]  # ahead in cone, outside inflate → wait
    d = decide_avoidance(robot, 0.0, intended, humans)
    assert d.action == AvoidAction.WAIT
    assert np.allclose(d.xy, robot)


def test_side_human_may_detour_or_proceed():
    params = AvoidanceParams()
    robot = np.array([0.0, 0.0])
    intended = np.array([1.0, 0.0])
    # human near the intended point — expect wait or detour, not proceed into them
    humans = [np.array([1.0, 0.15])]
    d = decide_avoidance(robot, 0.0, intended, humans, params)
    assert d.action in {AvoidAction.WAIT, AvoidAction.DETOUR}
    assert not human_collision(d.xy, humans, robot_radius_m=params.robot_radius_m)


def test_too_close_takes_refuge():
    params = AvoidanceParams()
    robot = np.array([0.0, 0.0])
    intended = np.array([0.3, 0.0])
    humans = [np.array([0.45, 0.0])]  # inside inflate → emergency detour
    d = decide_avoidance(robot, 0.0, intended, humans, params)
    assert d.action == AvoidAction.DETOUR
    assert not human_collision(d.xy, humans, robot_radius_m=params.robot_radius_m)


def test_collision_disk():
    assert human_collision(np.array([0.0, 0.0]), [np.array([0.3, 0.0])])
    assert not human_collision(np.array([0.0, 0.0]), [np.array([2.0, 0.0])])
