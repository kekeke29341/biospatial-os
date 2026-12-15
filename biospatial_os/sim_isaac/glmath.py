"""OpenGL-convention camera matrices (numpy re-implementation of PyBullet's).

`perception.pointcloud` deprojects by inverting `proj @ view` built from
column-major flat matrices exactly as PyBullet emits them; these builders
produce byte-identical layouts so the Isaac backend feeds the same pipeline.
Verified against pybullet.computeViewMatrix / computeProjectionMatrixFOV in
tests/test_glmath.py.
"""
from __future__ import annotations

import math

import numpy as np


def compute_view_matrix(eye, target, up) -> tuple[float, ...]:
    """gluLookAt view matrix as a column-major flat 16-tuple."""
    eye = np.asarray(eye, dtype=float)
    f = np.asarray(target, dtype=float) - eye
    f = f / np.linalg.norm(f)
    up = np.asarray(up, dtype=float)
    s = np.cross(f, up)
    s = s / np.linalg.norm(s)
    u = np.cross(s, f)
    return (
        s[0], u[0], -f[0], 0.0,
        s[1], u[1], -f[1], 0.0,
        s[2], u[2], -f[2], 0.0,
        -float(np.dot(s, eye)), -float(np.dot(u, eye)), float(np.dot(f, eye)), 1.0,
    )


def compute_projection_matrix_fov(fov_deg: float, aspect: float,
                                  near: float, far: float) -> tuple[float, ...]:
    """Perspective projection (vertical FOV) as a column-major flat 16-tuple."""
    t = 1.0 / math.tan(math.radians(fov_deg) / 2.0)
    return (
        t / aspect, 0.0, 0.0, 0.0,
        0.0, t, 0.0, 0.0,
        0.0, 0.0, (far + near) / (near - far), -1.0,
        0.0, 0.0, 2.0 * far * near / (near - far), 0.0,
    )


def camera_basis(eye, target, up) -> np.ndarray:
    """Rotation matrix (world<-camera) for a USD camera at `eye` looking at
    `target`: columns are (right, true-up, -forward) since USD cameras look
    down their local -Z with +Y up."""
    eye = np.asarray(eye, dtype=float)
    f = np.asarray(target, dtype=float) - eye
    f = f / np.linalg.norm(f)
    s = np.cross(f, np.asarray(up, dtype=float))
    s = s / np.linalg.norm(s)
    u = np.cross(s, f)
    return np.stack([s, u, -f], axis=1)
