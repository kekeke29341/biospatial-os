"""Point-cloud cleaning tests: SOR and RANSAC plane removal."""
import numpy as np

from biospatial_os.perception.filters import (
    statistical_outlier_removal,
    remove_dominant_plane,
    fit_plane_ransac,
    voxel_downsample,
)


def test_sor_removes_flying_pixels():
    rng = np.random.default_rng(0)
    cluster = rng.normal(0.0, 0.005, size=(500, 3))          # tight blob
    outliers = rng.uniform(-0.3, 0.3, size=(25, 3))          # refraction "flying pixels"
    pts = np.vstack([cluster, outliers])

    kept = statistical_outlier_removal(pts, k=16, std_ratio=1.5)
    # most outliers removed, most cluster points kept
    assert kept.shape[0] < pts.shape[0]
    assert kept.shape[0] >= 480
    assert np.linalg.norm(kept, axis=1).max() < 0.1


def test_ransac_finds_and_removes_bench_plane():
    rng = np.random.default_rng(1)
    plane = np.column_stack([
        rng.uniform(-0.3, 0.3, 800),
        rng.uniform(-0.3, 0.3, 800),
        rng.normal(0.30, 0.001, 800),  # bench top at z=0.30
    ])
    obj = np.column_stack([
        rng.uniform(-0.05, 0.05, 200),
        rng.uniform(-0.05, 0.05, 200),
        rng.uniform(0.32, 0.36, 200),  # object above the bench
    ])
    pts = np.vstack([plane, obj])

    (a, b, c, d), inliers = fit_plane_ransac(pts, threshold=0.004,
                                             rng=np.random.default_rng(2))
    assert abs(abs(c) - 1.0) < 0.05          # plane normal ~ +/- z
    assert inliers.sum() >= 700              # captured the bench

    remainder = remove_dominant_plane(pts, threshold=0.004,
                                      rng=np.random.default_rng(3))
    assert remainder.shape[0] < pts.shape[0]
    assert (remainder[:, 2] > 0.31).mean() > 0.8   # what's left is the object


def test_voxel_downsample_reduces_count():
    rng = np.random.default_rng(4)
    pts = rng.uniform(0, 0.01, size=(1000, 3))  # dense 1cm cube
    ds = voxel_downsample(pts, voxel=0.005)
    assert ds.shape[0] <= pts.shape[0]
    assert ds.shape[0] <= 8 + 1  # at most ~2^3 occupied cells
