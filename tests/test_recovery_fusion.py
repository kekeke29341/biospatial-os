"""Temporal pose-fusion tests for the recovery agent (no PyBullet)."""
import math

import numpy as np

from biospatial_os.interfaces.messages import LabwarePose
from biospatial_os.recovery.agent import fuse_poses


def _pose(x, y, yaw=0.0, z=0.31):
    c, s = math.cos(yaw), math.sin(yaw)
    R = np.array([[c, -s, 0.0], [s, c, 0.0], [0.0, 0.0, 1.0]])
    return LabwarePose.from_matrix(label="96-well plate", R=R,
                                   t=np.array([x, y, z]), key="well_plate")


def test_single_observation_passes_through():
    p = _pose(0.45, 0.10, yaw=0.3)
    assert fuse_poses([p]) is p


def test_fusion_averages_consistent_observations():
    # three noisy snaps of a stationary object
    obs = [_pose(0.450, 0.100), _pose(0.454, 0.104), _pose(0.446, 0.096)]
    fused = fuse_poses(obs)
    assert abs(fused.translation[0] - 0.450) < 1e-9
    assert abs(fused.translation[1] - 0.100) < 1e-9


def test_fusion_averages_yaw_circularly():
    obs = [_pose(0.45, 0.10, yaw=math.pi - 0.05),
           _pose(0.45, 0.10, yaw=-math.pi + 0.05)]  # wraps around +/-pi
    fused = fuse_poses(obs)
    yaw = fused.euler[2]
    assert abs(abs(yaw) - math.pi) < 1e-6  # mean is at the wrap point, not 0


def test_fusion_gates_out_pre_bump_observations():
    """A failed grasp can shove the object; older observations of the pre-bump
    position must not drag the fused estimate away from where it is now."""
    pre_bump = _pose(0.450, 0.100)
    post_bump = _pose(0.430, 0.100)  # shoved 20 mm, > 15 mm gate
    fused = fuse_poses([pre_bump, post_bump])
    assert abs(fused.translation[0] - 0.430) < 1e-9

    # but observations consistent with the newest one are still averaged
    fused2 = fuse_poses([pre_bump, post_bump, _pose(0.434, 0.100)])
    assert abs(fused2.translation[0] - 0.432) < 1e-9
