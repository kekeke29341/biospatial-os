"""Synthetic 6DoF pose benchmark: PCA coarse pose vs model-based ICP refinement.

Simulates a top-down RGB-D view of a 96-well plate: only the top surface and
upper side walls are visible, with depth noise, random occlusion and flying
pixels.  The observation goes through the same voxel downsample and
statistical outlier removal as ``SpatialPerception.perceive`` before pose
estimation.

    python experiments/bench_pose_synthetic.py --trials 40
"""
from __future__ import annotations

import argparse
import json
import math
import sys
import time
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from biospatial_os.config import LABWARE  # noqa: E402
from biospatial_os.perception.filters import (  # noqa: E402
    statistical_outlier_removal,
    voxel_downsample,
)
from biospatial_os.perception.models import sample_model_points  # noqa: E402
from biospatial_os.perception.pose import PoseEstimator  # noqa: E402


def _rot_z(yaw: float) -> np.ndarray:
    c, s = math.cos(yaw), math.sin(yaw)
    return np.array([[c, -s, 0.0], [s, c, 0.0], [0.0, 0.0, 1.0]])


def _yaw_error_deg(R: np.ndarray, R_true: np.ndarray) -> float:
    yaw = math.atan2(R[1, 0], R[0, 0])
    yaw_true = math.atan2(R_true[1, 0], R_true[0, 0])
    diff = (yaw - yaw_true + math.pi / 2.0) % math.pi - math.pi / 2.0  # box has 180-deg symmetry
    return abs(math.degrees(diff))


def _simulate_observation(rng: np.random.Generator, spec, model_points: np.ndarray, *, max_occlusion: float = 0.30):
    yaw = float(rng.uniform(-math.pi, math.pi))
    t_true = np.array(
        [rng.uniform(0.30, 0.56), rng.uniform(-0.20, 0.20), 0.30 + spec.size[2] / 2.0]
    )
    R_true = _rot_z(yaw)
    # Dense surface sample of the object in its own frame.
    dense = sample_model_points(spec, n=3000, rng=rng)
    local_z = dense[:, 2]
    # Top-down visibility: top face plus the upper 15 % of total height
    # (the top 30 % of the half-height, local_z >= 0.7 * half_height).
    visible = local_z >= (spec.size[2] / 2.0) * 0.7
    pts_local = dense[visible]
    world = (R_true @ pts_local.T).T + t_true
    # Depth noise (1.5 mm) and random occlusion (remove up to 30 % of points).
    world = world + rng.normal(0.0, 0.0015, size=world.shape)
    occl = float(rng.uniform(0.0, max_occlusion)) if max_occlusion > 0 else 0.0
    if occl > 0:
        # Occluder: one half-plane chosen by a random direction.
        direction = rng.normal(size=2)
        direction /= np.linalg.norm(direction)
        projected = (world[:, :2] - t_true[:2]) @ direction
        cutoff = np.quantile(projected, occl)
        world = world[projected >= cutoff]
    # Flying pixels.
    n_outliers = int(0.03 * world.shape[0])
    outliers = t_true + rng.uniform(-0.25, 0.25, size=(n_outliers, 3))
    world = np.vstack([world, outliers])
    return world, R_true, t_true


def _metrics(R: np.ndarray, t: np.ndarray, R_true: np.ndarray, t_true: np.ndarray) -> dict:
    pos_err = float(np.linalg.norm(t - t_true))
    xy_err = float(np.linalg.norm(t[:2] - t_true[:2]))
    z_err = float(abs(t[2] - t_true[2]))
    yaw_err = _yaw_error_deg(R, R_true)
    return {"pos_error_mm": pos_err * 1000, "xy_error_mm": xy_err * 1000,
            "z_error_mm": z_err * 1000, "yaw_error_deg": yaw_err}


def _summarize(rows: list[dict]) -> dict:
    out = {}
    for key in ("pos_error_mm", "xy_error_mm", "z_error_mm", "yaw_error_deg"):
        values = np.array([row[key] for row in rows])
        out[key] = {
            "median": float(np.median(values)),
            "p90": float(np.quantile(values, 0.90)),
            "mean": float(values.mean()),
        }
    ok = np.array([
        (row["xy_error_mm"] <= 5.0) and (row["z_error_mm"] <= 2.0) and (row["yaw_error_deg"] <= 5.0)
        for row in rows
    ])
    out["success_xy5mm_z2mm_yaw5deg"] = float(ok.mean())
    out["success_wilson_95ci"] = _wilson_ci(int(ok.sum()), len(rows))
    out["trials"] = len(rows)
    return out


def _wilson_ci(successes: int, n: int, z: float = 1.959963984540054) -> list[float]:
    if n <= 0:
        return [0.0, 0.0]
    p = successes / n
    denom = 1.0 + z * z / n
    centre = (p + z * z / (2.0 * n)) / denom
    half = z * math.sqrt(p * (1.0 - p) / n + z * z / (4.0 * n * n)) / denom
    return [round(max(0.0, centre - half), 4), round(min(1.0, centre + half), 4)]


def run(trials: int = 40, seed: int = 0) -> dict:
    rng = np.random.default_rng(seed)
    spec = LABWARE["well_plate"]
    model_points = sample_model_points(spec, n=400, rng=np.random.default_rng(seed + 1))
    pca_estimator = PoseEstimator(refine_with_icp=False)
    icp_estimator = PoseEstimator(refine_with_icp=True)

    conditions: dict[str, dict] = {}
    t0 = time.perf_counter()
    for name, max_occlusion in (("unoccluded", 0.0), ("occluded_0_30pct", 0.30)):
        rows = {"centroid": [], "pca": [], "pca_height_corrected": [], "model_icp": []}
        for _ in range(trials):
            raw, R_true, t_true = _simulate_observation(
                rng, spec, model_points, max_occlusion=max_occlusion
            )
            points = voxel_downsample(raw, voxel=0.003)
            points = statistical_outlier_removal(points, k=12, std_ratio=2.0)
            if points.shape[0] < 8:
                continue
            # Centroid baseline: visible-surface mean (biased upward by half the height).
            rows["centroid"].append(_metrics(np.eye(3), points.mean(axis=0), R_true, t_true))
            pca_pose = pca_estimator.estimate(
                points, label="plate", key="well_plate", model_points=model_points
            )
            pca_R = np.array(pca_pose.rotation_matrix)
            pca_t = np.array(pca_pose.translation)
            rows["pca"].append(_metrics(pca_R, pca_t, R_true, t_true))
            # Same PCA pose, but shift the surface centroid down by half the
            # catalog thickness (height known in advance; no ICP, no learned
            # height).  This isolates the Z-reference error from yaw/XY.
            corrected_t = pca_t.copy()
            corrected_t[2] -= spec.size[2] / 2.0
            rows["pca_height_corrected"].append(_metrics(pca_R, corrected_t, R_true, t_true))
            icp_pose = icp_estimator.estimate(
                points, label="plate", key="well_plate", model_points=model_points
            )
            rows["model_icp"].append(
                _metrics(np.array(icp_pose.rotation_matrix), np.array(icp_pose.translation), R_true, t_true)
            )
        conditions[name] = {"max_occlusion": max_occlusion, "methods": {m: _summarize(rows[m]) for m in rows}}
    elapsed = time.perf_counter() - t0
    return {
        "spec": {"key": spec.key, "size_m": list(spec.size), "model_points": int(model_points.shape[0])},
        "noise_sigma_mm": 1.5,
        "outlier_fraction": 0.03,
        "elapsed_s": round(elapsed, 2),
        "conditions": conditions,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--trials", type=int, default=30)
    parser.add_argument("--seed", type=int, default=0)
    parser.add_argument("--json", default="docs/benchmarks/pose-synthetic.json")
    args = parser.parse_args(argv)
    result = run(trials=args.trials, seed=args.seed)
    print(f"{'condition':18s} {'method':10s} {'xy_med':>7s} {'xy_p90':>7s} {'z_med':>6s} {'z_p90':>6s} {'yaw_med':>8s} {'yaw_p90':>8s} {'success':>8s}")
    for condition, data in result["conditions"].items():
        for method in ("centroid", "pca", "pca_height_corrected", "model_icp"):
            m = data["methods"][method]
            print(
                f"{condition:18s} {method:10s} {m['xy_error_mm']['median']:7.2f} {m['xy_error_mm']['p90']:7.2f} "
                f"{m['z_error_mm']['median']:6.2f} {m['z_error_mm']['p90']:6.2f} "
                f"{m['yaw_error_deg']['median']:8.2f} {m['yaw_error_deg']['p90']:8.2f} "
                f"{m['success_xy5mm_z2mm_yaw5deg']:8.2f}"
            )
    first = next(iter(result["conditions"].values()))
    print(f"trials_per_condition={first['methods']['pca']['trials']} elapsed={result['elapsed_s']}s")
    if args.json:
        out = Path(args.json)
        if not out.is_absolute():
            out = ROOT / out
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
