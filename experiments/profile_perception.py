"""Per-stage perception latency profile (CPU, single process).

Times detect / noise+completion / deproject / filter / PCA / model-ICP over N
fresh frames and writes a JSON + markdown summary. Answers "what does each
stage cost, and what does model refinement add?" on this hardware.

    python experiments/profile_perception.py --frames 40
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from biospatial_os.config import LABWARE, SIM, TOP_DOWN_CAMERA, TRANSLUCENT_LABWARE  # noqa: E402
from biospatial_os.perception.depth import BaselineDepthCompleter, inject_transparency_noise  # noqa: E402
from biospatial_os.perception.detect import SimMaskDetector  # noqa: E402
from biospatial_os.perception.filters import statistical_outlier_removal, voxel_downsample  # noqa: E402
from biospatial_os.perception.pointcloud import deproject  # noqa: E402
from biospatial_os.perception.pose import estimate_pose_pca, refine_pose_with_model  # noqa: E402
from biospatial_os.sim.cameras import TopDownCamera  # noqa: E402
from biospatial_os.sim.labware import sample_model_points  # noqa: E402
from biospatial_os.sim.world import PANDA_PARK, PANDA_ARM_JOINTS, build_world  # noqa: E402


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--frames", type=int, default=40)
    ap.add_argument("--out", default="experiments/results/perception_profile.json")
    args = ap.parse_args()

    import pybullet as p
    world = build_world(gui=False, seed=11)
    for j, q in zip(PANDA_ARM_JOINTS, PANDA_PARK):
        p.resetJointState(world.robot, j, q)  # unoccluded view
    cam = TopDownCamera()
    det = SimMaskDetector(world.body_to_labware)
    completer = BaselineDepthCompleter()
    rng = np.random.default_rng(11)
    models = {k: sample_model_points(LABWARE[k], n=400) for k in world.bodies}

    stages: dict[str, list[float]] = {k: [] for k in
                                      ["snap", "detect", "noise+fill", "deproject",
                                       "filter", "pca", "model_icp"]}
    cloud_sizes: list[int] = []

    def tick(name, fn):
        t0 = time.perf_counter()
        out = fn()
        stages[name].append(1e3 * (time.perf_counter() - t0))
        return out

    for _ in range(args.frames):
        frame = tick("snap", cam.snap)
        detections = tick("detect", lambda: det.detect(frame.rgb, seg=frame.seg))
        for d in detections:
            depth = frame.depth
            if d.key in TRANSLUCENT_LABWARE:
                def _corrupt():
                    noisy = inject_transparency_noise(
                        frame.depth, d.mask, TOP_DOWN_CAMERA.near, TOP_DOWN_CAMERA.far,
                        SIM.transparency_noise_std, SIM.transparency_dropout, rng)
                    return completer.complete(noisy, d.mask)
                depth = tick("noise+fill", _corrupt)
            pts = tick("deproject", lambda: deproject(
                depth, frame.view_matrix, frame.proj_matrix, mask=d.mask))
            if pts.shape[0] < 8:
                continue
            pts = tick("filter", lambda: statistical_outlier_removal(
                voxel_downsample(pts, 0.003), k=12, std_ratio=2.0))
            cloud_sizes.append(int(pts.shape[0]))
            R0, t0_, _ = tick("pca", lambda: estimate_pose_pca(pts))
            tick("model_icp", lambda: refine_pose_with_model(
                pts, models[d.key], R0=R0, t0=t0_))
    world.disconnect()

    summary = {name: {"mean_ms": float(np.mean(v)), "p90_ms": float(np.percentile(v, 90)),
                      "n": len(v)}
               for name, v in stages.items() if v}
    summary["cloud_size_mean"] = float(np.mean(cloud_sizes))
    per_frame = sum(s["mean_ms"] for k, s in summary.items()
                    if k not in ("snap", "cloud_size_mean"))
    summary["pipeline_ms_per_frame_excl_snap"] = per_frame

    Path(args.out).parent.mkdir(parents=True, exist_ok=True)
    Path(args.out).write_text(json.dumps(summary, indent=2), encoding="utf-8")
    print(f"{'stage':<12}{'mean ms':>10}{'p90 ms':>10}{'calls':>8}")
    for name in ["snap", "detect", "noise+fill", "deproject", "filter", "pca", "model_icp"]:
        if name in summary:
            s = summary[name]
            print(f"{name:<12}{s['mean_ms']:>10.2f}{s['p90_ms']:>10.2f}{s['n']:>8}")
    print(f"\nmean object cloud: {summary['cloud_size_mean']:.0f} pts; "
          f"pipeline (excl. snap): {per_frame:.1f} ms/frame-ish")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
