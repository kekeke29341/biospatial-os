"""Smoke test for the synthetic pose benchmark (small trial count for speed)."""


def test_model_icp_fixes_top_view_height_bias_when_unoccluded():
    from experiments.bench_pose_synthetic import run

    result = run(trials=4, seed=0)
    unoccluded = result["conditions"]["unoccluded"]["methods"]
    # PCA/centroid rides half a plate height above the true centre; ICP fixes z.
    assert unoccluded["pca"]["z_error_mm"]["median"] > 5.0
    assert unoccluded["model_icp"]["z_error_mm"]["median"] < 2.0
    assert unoccluded["model_icp"]["xy_error_mm"]["median"] < 5.0
    # Occlusion degrades the registration: this is why the pipeline parks the
    # arm out of the camera corridor before perceiving (look-then-move).
    occluded = result["conditions"]["occluded_0_30pct"]["methods"]
    assert occluded["model_icp"]["xy_error_mm"]["median"] > unoccluded["model_icp"]["xy_error_mm"]["median"]
