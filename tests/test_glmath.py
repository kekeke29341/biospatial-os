"""The Isaac backend's numpy camera matrices must match PyBullet's exactly —
the whole deprojection pipeline is written against that layout."""
import numpy as np
import pytest

pybullet = pytest.importorskip("pybullet")

from biospatial_os.sim_isaac.glmath import (  # noqa: E402
    compute_projection_matrix_fov,
    compute_view_matrix,
)


def test_view_matrix_matches_pybullet():
    eye, target, up = (0.3, 0.1, 1.1), (0.3, 0.0, 0.3), (0.0, 1.0, 0.0)
    ours = compute_view_matrix(eye, target, up)
    theirs = pybullet.computeViewMatrix(list(eye), list(target), list(up))
    assert np.allclose(ours, theirs, atol=1e-6)


def test_projection_matrix_matches_pybullet():
    ours = compute_projection_matrix_fov(55.0, 640 / 480, 0.05, 3.0)
    theirs = pybullet.computeProjectionMatrixFOV(55.0, 640 / 480, 0.05, 3.0)
    assert np.allclose(ours, theirs, atol=1e-6)


def test_oblique_view_matches_pybullet():
    eye, target, up = (1.05, -0.65, 0.95), (0.3, 0.0, 0.35), (0.0, 0.0, 1.0)
    ours = compute_view_matrix(eye, target, up)
    theirs = pybullet.computeViewMatrix(list(eye), list(target), list(up))
    assert np.allclose(ours, theirs, atol=1e-6)
