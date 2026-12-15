"""Round-trip test for depth <-> world deprojection.

`project_point` and `deproject` must be mutual inverses for any invertible
camera matrices. We build a realistic look-at + perspective camera (no PyBullet),
deproject a chosen pixel/depth to a world point, then project it back and expect
the original pixel and depth.
"""
import math

import numpy as np
import pytest

from biospatial_os.perception.pointcloud import deproject, project_point


def look_at(eye, center, up):
    eye, center, up = map(lambda v: np.asarray(v, float), (eye, center, up))
    f = center - eye
    f /= np.linalg.norm(f)
    s = np.cross(f, up)
    s /= np.linalg.norm(s)
    u = np.cross(s, f)
    M = np.eye(4)
    M[0, :3], M[1, :3], M[2, :3] = s, u, -f
    M[0, 3] = -s.dot(eye)
    M[1, 3] = -u.dot(eye)
    M[2, 3] = f.dot(eye)
    return M


def perspective(fovy_deg, aspect, near, far):
    f = 1.0 / math.tan(math.radians(fovy_deg) / 2.0)
    M = np.zeros((4, 4))
    M[0, 0] = f / aspect
    M[1, 1] = f
    M[2, 2] = (far + near) / (near - far)
    M[2, 3] = 2 * far * near / (near - far)
    M[3, 2] = -1.0
    return M


def _flat(M):  # column-major flat, matching PyBullet's convention
    return tuple(M.flatten(order="F"))


def test_deproject_project_roundtrip():
    W, H = 64, 48
    view = look_at([0.4, -0.3, 0.9], [0.4, 0.0, 0.3], [0, 0, 1])
    proj = perspective(55.0, W / H, 0.05, 3.0)
    vflat, pflat = _flat(view), _flat(proj)

    xs, ys, d = 30, 20, 0.6
    depth = np.ones((H, W), dtype=float)
    depth[ys, xs] = d
    mask = np.zeros((H, W), dtype=bool)
    mask[ys, xs] = True

    pts = deproject(depth, vflat, pflat, mask=mask)
    assert pts.shape == (1, 3)

    u, v, dd = project_point(pts[0], vflat, pflat, W, H)
    assert u == pytest.approx(xs, abs=1e-6)
    assert v == pytest.approx(ys, abs=1e-6)
    assert dd == pytest.approx(d, abs=1e-6)


def test_far_plane_pixels_dropped():
    W, H = 16, 16
    view = look_at([0, 0, 1], [0, 0, 0], [0, 1, 0])
    proj = perspective(60.0, 1.0, 0.05, 3.0)
    depth = np.ones((H, W), dtype=float)  # all at far plane -> no returns
    pts = deproject(depth, _flat(view), _flat(proj))
    assert pts.shape[0] == 0
