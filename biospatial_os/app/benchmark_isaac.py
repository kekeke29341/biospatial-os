"""Benchmark episodes on the Isaac Sim backend (same metrics/JSONL schema).

    .venv-isaac\\Scripts\\python.exe -m biospatial_os.app.benchmark_isaac \\
        --episodes 10 --variant full --out experiments/results/isaac.jsonl

One Kit app hosts all episodes (booting Isaac per episode would dominate the
wall time); each episode rebuilds the stage scene from its seed. Records carry
`backend: "isaac"` so the analyzer can compare simulators directly.
"""
from __future__ import annotations

import argparse
import json
import os
import time
from typing import Any


def run_episode(seed: int, variant: str, noise_std: float, dropout: float,
                max_retries: int = 2, task_key: str = "well_plate") -> dict[str, Any]:
    import numpy as np

    from ..compliance.audit import AuditLog
    from ..config import SIM, TOP_DOWN_CAMERA
    from ..motion import isaac_planner
    from ..motion.execute import Orchestrator
    from ..perception.detect import SimMaskDetector
    from ..perception.pose import PoseEstimator
    from ..protocol import parser as protocol_parser
    from ..recovery.agent import RecoveryAgent
    from ..sim_isaac.cameras import TopDownCamera
    from ..sim_isaac.world import build_world
    from .bench_common import TASKS, VARIANTS
    from .scoring import InstrumentedPerception

    flags = VARIANTS[variant]
    SIM.simulate_transparency_noise = noise_std > 0.0 or dropout > 0.0
    SIM.transparency_noise_std = noise_std
    SIM.transparency_dropout = dropout

    graph = protocol_parser.parse(TASKS[task_key], prefer_claude=False)
    t0 = time.perf_counter()
    world = build_world(seed=seed)
    try:
        detector = SimMaskDetector(world.body_to_labware)
        perception = InstrumentedPerception(
            detector, TOP_DOWN_CAMERA, world=world,
            rng=np.random.default_rng(seed),
            pose_estimator=PoseEstimator(refine_with_icp=flags["icp"]),
            upright_prior=flags["upright"])
        top_cam = TopDownCamera(world)
        audit = AuditLog(None)
        recovery = RecoveryAgent(world, perception, top_cam, audit,
                                 max_retries=max_retries,
                                 park_before_look=flags["park"],
                                 planner_mod=isaac_planner)
        orch = Orchestrator(world, perception, top_cam, audit, recovery,
                            planner_mod=isaac_planner)
        result = orch.run(graph)

        pg = world.get_pose(task_key)
        cg = world.get_pose("centrifuge")
        final_offset_mm = None
        if pg is not None and cg is not None:
            final_offset_mm = 1e3 * float(np.hypot(pg[0][0] - cg[0][0],
                                                   pg[0][1] - cg[0][1]))

        picks = [r for r in result.primitives if r["kind"] == "pick"]
        places = [r for r in result.primitives if r["kind"] == "place"]
        grasp_events = [e for e in audit.events if e["event"] == "grasp_attempt"]
        first_est = next((r for r in perception.records if r["key"] == task_key), None)
        return {
            "backend": "isaac",
            "variant": variant, "seed": seed,
            "noise_std_mm": 1e3 * noise_std, "dropout": dropout,
            "task_key": task_key, "max_retries": max_retries,
            "success": result.success,
            "pick_success": bool(picks and picks[0]["success"]),
            "pick_attempts": picks[0]["attempts"] if picks else None,
            "place_success": bool(places and places[0]["success"]),
            "place_attempts": places[0].get("attempts") if places else None,
            "grasp_xy_errors_mm": [1e3 * e["xy_error"] for e in grasp_events],
            "first_estimate": first_est,
            "final_offset_mm": final_offset_mm,
            "wall_s": round(time.perf_counter() - t0, 2),
        }
    finally:
        # Nothing to tear down: build_world starts each episode from a blank
        # stage, and closing the Kit app here would kill the whole batch.
        pass


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="BioSpatial OS benchmark (Isaac Sim)")
    ap.add_argument("--episodes", type=int, default=5)
    ap.add_argument("--variant", default="full")
    ap.add_argument("--noise-std", type=float, default=0.004)
    ap.add_argument("--dropout", type=float, default=0.15)
    ap.add_argument("--seed-base", type=int, default=0)
    ap.add_argument("--max-retries", type=int, default=2)
    ap.add_argument("--task-key", default="well_plate")
    ap.add_argument("--out", default="experiments/results/benchmark_isaac.jsonl")
    args = ap.parse_args(argv)

    from ..sim_isaac.app import boot
    boot(headless=True)

    from .bench_common import done_keys
    os.makedirs(os.path.dirname(os.path.abspath(args.out)), exist_ok=True)
    done = done_keys(args.out)
    for i in range(args.episodes):
        seed = args.seed_base + i
        key = (args.variant, 1e3 * args.noise_std, args.dropout, seed,
               args.task_key, args.max_retries)
        if key in done:
            continue
        try:
            rec = run_episode(seed, args.variant, args.noise_std, args.dropout,
                              max_retries=args.max_retries, task_key=args.task_key)
        except Exception as exc:
            rec = {"backend": "isaac", "variant": args.variant, "seed": seed,
                   "noise_std_mm": 1e3 * args.noise_std, "dropout": args.dropout,
                   "task_key": args.task_key, "max_retries": args.max_retries,
                   "success": False, "error": f"{type(exc).__name__}: {exc}"}
        with open(args.out, "a", encoding="utf-8") as fh:
            fh.write(json.dumps(rec) + "\n")
        print(f"[isaac-bench] {args.variant} seed={seed}: "
              f"success={rec.get('success')} wall={rec.get('wall_s')}s", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
