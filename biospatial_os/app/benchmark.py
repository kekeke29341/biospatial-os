"""Benchmark harness — batch episodes with randomized scenes, metrics to JSONL.

Each episode builds a fresh randomized bench (seeded), runs the standard
pick-and-place task through the full stack, and records ground-truth perception
error, grasp/place outcomes, and timing. Ablation axes map to the pipeline's
real switches:

  * park      — look-then-move: park the arm out of the camera view to perceive
  * icp       — model-based ICP refinement of the coarse PCA pose
  * upright   — bench prior: upright pose, symmetry-folded yaw, z anchored
              on the observed top surface

Variants: baseline (all off — the naive stack), park, park_anchor, full.

Usage:
    python -m biospatial_os.app.benchmark --episodes 25 --variant full \
        --noise-std 0.004 --dropout 0.15 --out experiments/results/run.jsonl

Records append to `--out`; (variant, noise, dropout, seed, task, retries)
combos already in the file are skipped, so sweeps are resumable and extensible.
"""
from __future__ import annotations

import argparse
import json
import os
import time
from typing import Any

import numpy as np

from ..compliance.audit import AuditLog
from ..config import SIM, TOP_DOWN_CAMERA
from ..motion.execute import Orchestrator
from ..perception.detect import SimMaskDetector
from ..perception.pose import PoseEstimator
from .scoring import InstrumentedPerception
from ..protocol import parser as protocol_parser
from ..recovery.agent import RecoveryAgent
from ..sim.cameras import TopDownCamera
from ..sim.world import build_world

from .bench_common import DEFAULT_TASK, TASKS, VARIANTS, done_keys  # noqa: F401


def run_episode(seed: int, variant: str, noise_std: float, dropout: float,
                max_retries: int = 2, task_key: str = "well_plate",
                depth_bias_m: float = 0.0,
                clutter_boxes: int = 0,
                min_sep: float = 0.14,
                labware_keys: list[str] | None = None,
                planner_mod=None,
                planner_name: str | None = None) -> dict[str, Any]:
    flags = VARIANTS[variant]
    # The perceive path reads the shared SIM config at call time.
    SIM.simulate_transparency_noise = (
        noise_std > 0.0 or dropout > 0.0 or abs(depth_bias_m) > 0.0
    )
    SIM.transparency_noise_std = noise_std
    SIM.transparency_dropout = dropout
    SIM.depth_bias_m = float(depth_bias_m)

    if planner_mod is None:
        if planner_name is not None:
            from ..motion.planner_registry import resolve_planner
            planner_mod = resolve_planner(planner_name)
        else:
            from ..motion import planner as planner_mod
    if hasattr(planner_mod, "reset_metrics"):
        planner_mod.reset_metrics()

    graph = protocol_parser.parse(TASKS[task_key], prefer_claude=False)
    world = build_world(
        gui=False, seed=seed, labware_keys=labware_keys,
        clutter_boxes=clutter_boxes, min_sep=min_sep,
    )
    t0 = time.perf_counter()
    try:
        detector = SimMaskDetector(world.body_to_labware)
        perception = InstrumentedPerception(
            detector, TOP_DOWN_CAMERA, world=world,
            rng=np.random.default_rng(seed),
            pose_estimator=PoseEstimator(refine_with_icp=flags["icp"]),
            upright_prior=flags["upright"])
        top_cam = TopDownCamera()
        audit = AuditLog(None)
        recovery = RecoveryAgent(world, perception, top_cam, audit,
                                 max_retries=max_retries,
                                 park_before_look=flags["park"],
                                 planner_mod=planner_mod)
        orch = Orchestrator(world, perception, top_cam, audit, recovery,
                            planner_mod=planner_mod)
        result = orch.run(graph)

        # Final ground truth: how far did the payload actually land from the
        # destination?
        pg = world.get_pose(task_key)
        cg = world.get_pose("centrifuge")
        final_offset_mm = None
        if pg is not None and cg is not None:
            final_offset_mm = 1e3 * float(np.hypot(pg[0][0] - cg[0][0],
                                                   pg[0][1] - cg[0][1]))

        picks = [r for r in result.primitives if r["kind"] == "pick"]
        places = [r for r in result.primitives if r["kind"] == "place"]
        grasp_events = [e for e in audit.events if e["event"] == "grasp_attempt"]
        first_est = next((r for r in perception.records if r["key"] == task_key),
                         None)
        rec: dict[str, Any] = {
            "variant": variant, "seed": seed,
            "noise_std_mm": 1e3 * noise_std, "dropout": dropout,
            "depth_bias_mm": 1e3 * depth_bias_m,
            "clutter_boxes": clutter_boxes,
            "min_sep": min_sep,
            "task_key": task_key, "max_retries": max_retries,
            "planner": getattr(planner_mod, "PLANNER_ID", "default"),
            "success": result.success,
            "pick_success": bool(picks and picks[0]["success"]),
            "pick_attempts": picks[0]["attempts"] if picks else None,
            "place_success": bool(places and places[0]["success"]),
            "place_attempts": places[0].get("attempts") if places else None,
            "grasp_xy_errors_mm": [1e3 * e["xy_error"] for e in grasp_events],
            "first_estimate": first_est,
            "mean_xy_err_mm": float(np.mean([r["xy_err_mm"] for r in perception.records])) if perception.records else None,
            "final_offset_mm": final_offset_mm,
            "wall_s": round(time.perf_counter() - t0, 2),
        }
        if hasattr(planner_mod, "snapshot_metrics"):
            rec["planner_metrics"] = planner_mod.snapshot_metrics()
        return rec
    finally:
        SIM.depth_bias_m = 0.0
        world.disconnect()


def run_batch(out: str, variant: str, noise_std: float, dropout: float,
              episodes: int, seed_base: int = 0, max_retries: int = 2,
              task_key: str = "well_plate") -> int:
    """Run `episodes` episodes, appending records to `out`. Returns #run."""
    os.makedirs(os.path.dirname(os.path.abspath(out)), exist_ok=True)
    done = done_keys(out)
    ran = 0
    for i in range(episodes):
        seed = seed_base + i
        key = (variant, 1e3 * noise_std, dropout, seed, task_key, max_retries)
        if key in done:
            continue
        try:
            rec = run_episode(seed, variant, noise_std, dropout,
                              max_retries=max_retries, task_key=task_key)
        except Exception as exc:  # record the crash, keep the batch alive
            rec = {"variant": variant, "seed": seed, "noise_std_mm": 1e3 * noise_std,
                   "dropout": dropout, "task_key": task_key,
                   "max_retries": max_retries, "success": False,
                   "error": f"{type(exc).__name__}: {exc}"}
        with open(out, "a", encoding="utf-8") as fh:
            fh.write(json.dumps(rec) + "\n")
        ran += 1
        print(f"[bench] {variant} task={task_key} noise={1e3*noise_std:g}mm "
              f"drop={dropout:g} retries={max_retries} seed={seed}: "
              f"success={rec['success']} "
              f"pick_attempts={rec.get('pick_attempts')} wall={rec.get('wall_s')}s",
              flush=True)
    return ran


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="BioSpatial OS benchmark")
    ap.add_argument("--episodes", type=int, default=10)
    ap.add_argument("--variant", choices=sorted(VARIANTS), default="full")
    ap.add_argument("--noise-std", type=float, default=SIM.transparency_noise_std,
                    help="transparency depth noise std in metres")
    ap.add_argument("--dropout", type=float, default=SIM.transparency_dropout)
    ap.add_argument("--seed-base", type=int, default=0)
    ap.add_argument("--max-retries", type=int, default=2)
    ap.add_argument("--task-key", choices=sorted(TASKS), default="well_plate")
    ap.add_argument("--out", default="experiments/results/benchmark.jsonl")
    args = ap.parse_args(argv)
    run_batch(args.out, args.variant, args.noise_std, args.dropout,
              args.episodes, seed_base=args.seed_base,
              max_retries=args.max_retries, task_key=args.task_key)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
