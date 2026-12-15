"""Point-cloud cleaning: statistical outlier removal + RANSAC plane segmentation.

Dependency-free (numpy only) stand-ins for the PCL/Open3D operations named in the
spec. These remove refraction "flying pixels" and the bench plane so pose
estimation runs on the object cloud alone.
"""
from __future__ import annotations

import numpy as np


def voxel_downsample(points: np.ndarray, voxel: float = 0.003) -> np.ndarray:
    """Downsample by keeping one point per `voxel`-sized cell (centroid)."""
    if points.shape[0] == 0:
        return points
    keys = np.floor(points / voxel).astype(np.int64)
    _, idx = np.unique(keys, axis=0, return_index=True)
    return points[np.sort(idx)]


def _knn_mean_dist(points: np.ndarray, k: int, chunk: int = 512) -> np.ndarray:
    """Mean distance to the k nearest neighbours for each point (brute force)."""
    n = points.shape[0]
    out = np.empty(n, dtype=float)
    kk = min(k, max(1, n - 1))
    for start in range(0, n, chunk):
        end = min(start + chunk, n)
        # (m, n) pairwise squared distances for this chunk
        diff = points[start:end, None, :] - points[None, :, :]
        d2 = np.einsum("mnc,mnc->mn", diff, diff)
        d2.sort(axis=1)
        # column 0 is self (distance 0); take next kk
        out[start:end] = np.sqrt(d2[:, 1:kk + 1]).mean(axis=1)
    return out


def statistical_outlier_removal(points: np.ndarray, k: int = 16,
                                std_ratio: float = 2.0) -> np.ndarray:
    """Remove points whose mean k-NN distance is an outlier (SOR).

    Keeps points with mean neighbour distance <= global_mean + std_ratio * global_std.
    """
    n = points.shape[0]
    if n <= k + 1:
        return points
    md = _knn_mean_dist(points, k)
    thresh = md.mean() + std_ratio * md.std()
    return points[md <= thresh]


def fit_plane_ransac(points: np.ndarray, threshold: float = 0.005,
                     iterations: int = 200, rng: np.random.Generator | None = None):
    """RANSAC plane fit. Returns (plane (a,b,c,d), inlier_mask).

    Plane is normalised so (a,b,c) is a unit normal and a*x+b*y+c*z+d=0.
    """
    n = points.shape[0]
    if n < 3:
        return np.array([0.0, 0.0, 1.0, 0.0]), np.zeros(n, dtype=bool)
    rng = rng or np.random.default_rng(0)
    best_inliers = np.zeros(n, dtype=bool)
    best_count = 0
    best_plane = np.array([0.0, 0.0, 1.0, 0.0])
    for _ in range(iterations):
        idx = rng.choice(n, size=3, replace=False)
        p0, p1, p2 = points[idx]
        normal = np.cross(p1 - p0, p2 - p0)
        norm = np.linalg.norm(normal)
        if norm < 1e-9:
            continue
        normal = normal / norm
        d = -normal.dot(p0)
        dist = np.abs(points @ normal + d)
        inliers = dist < threshold
        count = int(inliers.sum())
        if count > best_count:
            best_count = count
            best_inliers = inliers
            best_plane = np.array([normal[0], normal[1], normal[2], d])
    return best_plane, best_inliers


def remove_dominant_plane(points: np.ndarray, threshold: float = 0.005,
                          rng: np.random.Generator | None = None) -> np.ndarray:
    """Remove the largest planar region (the bench) and return the remainder."""
    if points.shape[0] < 3:
        return points
    _, inliers = fit_plane_ransac(points, threshold=threshold, rng=rng)
    return points[~inliers]
