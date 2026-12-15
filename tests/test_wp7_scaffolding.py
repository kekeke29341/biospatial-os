"""WP7 scaffolding: metrics, color-seed detector, ChArUco + P2b synthetic."""
from __future__ import annotations

import numpy as np

from biospatial_os.perception.charuco_gt import synthetic_charuco_verify
from biospatial_os.perception.detect import ColorSeedMaskDetector, build_detector
from biospatial_os.perception.depth_bias import depth_bias_stats, synthesize_clear_matte_pair
from biospatial_os.perception.mask_metrics import holdout_split, mask_iou, per_class_iou


def test_mask_iou_identity():
    m = np.zeros((8, 8), dtype=bool)
    m[2:6, 2:6] = True
    assert mask_iou(m, m) == 1.0


def test_holdout_split_deterministic():
    ids = [f"p{i}" for i in range(20)]
    a1, b1 = holdout_split(ids, holdout_frac=0.25, seed=0)
    a2, b2 = holdout_split(ids, holdout_frac=0.25, seed=0)
    assert a1 == a2 and b1 == b2
    assert len(b1) == 5
    assert set(a1) | set(b1) == set(ids)
    assert set(a1).isdisjoint(b1)


def test_color_seed_detects_blob():
    rgb = np.zeros((64, 64, 3), dtype=np.uint8)
    rgb[20:40, 20:40] = (210, 170, 90)
    det = ColorSeedMaskDetector(class_names=["well_plate"], max_dist=40.0)
    out = det.detect(rgb)
    assert out and out[0].mask.any()
    gt = np.zeros((64, 64), dtype=bool)
    gt[20:40, 20:40] = True
    assert mask_iou(out[0].mask, gt) > 0.5


def test_build_detector_auto_fallback():
    det, status = build_detector("auto")
    assert status.name in ("grounding_dino_sam2", "color_seed_fallback")
    rgb = np.zeros((32, 32, 3), dtype=np.uint8)
    rgb[:] = (210, 170, 90)
    _ = det.detect(rgb)


def test_charuco_synthetic_rmse():
    pose = synthetic_charuco_verify(noise_px=0.2, seed=1)
    assert pose.n_corners >= 4
    assert pose.reproj_rmse_px < 1.0


def test_p2b_synthetic_recovers_bias():
    clear, matte, mask = synthesize_clear_matte_pair(bias_m=0.004, seed=2)
    st = depth_bias_stats(clear, matte, mask)
    assert st.n_pixels > 0
    # ~4 mm injected
    assert 2.0 < st.mean_mm < 6.0
    assert st.abs_p90_mm >= 3.0


def test_per_class_iou_missing_pred():
    gt = {"a": np.ones((4, 4), dtype=bool)}
    assert per_class_iou({}, gt)["a"] == 0.0
