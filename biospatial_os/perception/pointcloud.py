"""Depth buffer <-> metric point cloud conversion.

PyBullet's `getCameraImage` returns a *non-linear* depth buffer in [0, 1] and the
view/projection matrices as flat length-16 tuples in column-major (OpenGL) order.
Rather than linearising depth with near/far by hand, we invert the full
`projection @ view` transform: NDC -> world. This is exact and the forward
`project_point` uses the identical pixel/NDC convention, so `deproject` and
`project_point` round-trip (verified in tests/test_pointcloud.py).
"""
from __future__ import annotations

import numpy as np


def _mats(view_matrix, proj_matrix) -> tuple[np.ndarray, np.ndarray]:
    """Reshape PyBullet's column-major flat matrices to 4x4 (order='F')."""
    view = np.asarray(view_matrix, dtype=float).reshape(4, 4, order="F")
    proj = np.asarray(proj_matrix, dtype=float).reshape(4, 4, order="F")
    return view, proj


def project_point(world_xyz, view_matrix, proj_matrix, width: int, height: int):
    """Project a world point to (u, v, depth_buffer).

    Returns pixel column `u`, row `v` (floats, sub-pixel) and the non-linear
    depth-buffer value in [0, 1]. Inverse of `deproject`.
    """
    view, proj = _mats(view_matrix, proj_matrix)
    p = np.array([world_xyz[0], world_xyz[1], world_xyz[2], 1.0], dtype=float)
    clip = proj @ (view @ p)
    ndc = clip[:3] / clip[3]
    u = (ndc[0] + 1.0) * 0.5 * width - 0.5
    v = (1.0 - ndc[1]) * 0.5 * height - 0.5
    d = (ndc[2] + 1.0) * 0.5
    return float(u), float(v), float(d)


def deproject(depth_buffer: np.ndarray, view_matrix, proj_matrix,
              mask: np.ndarray | None = None) -> np.ndarray:
    """Convert a depth buffer to an (N, 3) array of world-frame points.

    If `mask` (H x W, truthy) is given, only those pixels are returned.
    Points at the far plane (depth_buffer >= 1 - eps) are dropped as "no return".
    """
    depth = np.asarray(depth_buffer, dtype=float)
    h, w = depth.shape
    view, proj = _mats(view_matrix, proj_matrix)
    tran_pix_world = np.linalg.inv(proj @ view)

    if mask is None:
        sel = depth < (1.0 - 1e-6)
    else:
        sel = np.asarray(mask, dtype=bool) & (depth < (1.0 - 1e-6))

    ys, xs = np.nonzero(sel)
    if ys.size == 0:
        return np.empty((0, 3), dtype=float)

    d = depth[ys, xs]
    ndc_x = (2.0 * (xs + 0.5) / w) - 1.0
    ndc_y = 1.0 - (2.0 * (ys + 0.5) / h)
    ndc_z = 2.0 * d - 1.0
    ones = np.ones_like(ndc_x)
    ndc = np.stack([ndc_x, ndc_y, ndc_z, ones], axis=0)  # (4, N)

    world_h = tran_pix_world @ ndc  # (4, N)
    world = (world_h[:3] / world_h[3]).T  # (N, 3)
    return world


def deproject_organized(depth_buffer: np.ndarray, view_matrix, proj_matrix) -> np.ndarray:
    """Return a full (H, W, 3) organized point cloud (world frame).

    Far-plane pixels are set to NaN. Useful for keeping pixel adjacency.
    """
    depth = np.asarray(depth_buffer, dtype=float)
    h, w = depth.shape
    view, proj = _mats(view_matrix, proj_matrix)
    tran_pix_world = np.linalg.inv(proj @ view)

    xs, ys = np.meshgrid(np.arange(w), np.arange(h))
    ndc_x = (2.0 * (xs + 0.5) / w) - 1.0
    ndc_y = 1.0 - (2.0 * (ys + 0.5) / h)
    ndc_z = 2.0 * depth - 1.0
    ones = np.ones_like(ndc_x)
    ndc = np.stack([ndc_x, ndc_y, ndc_z, ones], axis=0).reshape(4, -1)

    world_h = tran_pix_world @ ndc
    world = (world_h[:3] / world_h[3]).T.reshape(h, w, 3)
    world[depth >= (1.0 - 1e-6)] = np.nan
    return world
