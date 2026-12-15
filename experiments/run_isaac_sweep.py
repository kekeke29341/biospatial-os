"""Isaac Sim sweep — the PyBullet grid's key axes, one Kit app, resumable.

    .venv-isaac\\Scripts\\python.exe experiments/run_isaac_sweep.py \\
        --out experiments/results/isaac_sweep.jsonl

Round-robins per-config chunks so an interrupted run still has balanced seeds.

Known issue: per-episode stage rebuilds leak render resources in the long-lived
Kit app (~40 MB/episode; VRAM thrashing sets in around episode ~400 on a 24 GB
GPU). The sweep is resumable, so the workaround is simply to restart the
process — completed (variant, noise, dropout, seed, task, retries) keys are
skipped.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time
from datetime import datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

os.environ.setdefault("OMNI_KIT_ACCEPT_EULA", "YES")

# (variant, noise_std_m, dropout, task_key, max_retries, max_seeds)
GRID = [
    # Ablation at default sensor noise
    ("baseline",    0.004, 0.15, "well_plate", 2, 60),
    ("park",        0.004, 0.15, "well_plate", 2, 60),
    ("park_anchor", 0.004, 0.15, "well_plate", 2, 60),
    ("full",        0.004, 0.15, "well_plate", 2, 60),
    # Clean-sensor control (occlusion vs noise)
    ("baseline", 0.0, 0.0, "well_plate", 2, 40),
    ("full",     0.0, 0.0, "well_plate", 2, 40),
    # Noise / dropout robustness
    ("full", 0.012, 0.15, "well_plate", 2, 40),
    ("full", 0.030, 0.15, "well_plate", 2, 40),
    ("full", 0.004, 0.85, "well_plate", 2, 40),
    # Value of retries
    ("full", 0.004, 0.15, "well_plate", 0, 40),
    # Task generality (opaque, taller payload)
    ("full",     0.004, 0.15, "tube_rack", 2, 40),
    ("baseline", 0.004, 0.15, "tube_rack", 2, 40),
]

CHUNK = 5


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="experiments/results/isaac_sweep.jsonl")
    ap.add_argument("--max-hours", type=float, default=3.0)
    args = ap.parse_args()
    deadline = datetime.now() + timedelta(hours=args.max_hours)

    from biospatial_os.sim_isaac.app import boot
    boot(headless=True)
    from biospatial_os.app.bench_common import done_keys
    from biospatial_os.app.benchmark_isaac import run_episode

    os.makedirs(os.path.dirname(os.path.abspath(args.out)), exist_ok=True)
    total = 0
    max_rounds = max(ms for *_, ms in GRID) // CHUNK
    for round_idx in range(max_rounds):
        seed_base = round_idx * CHUNK
        for variant, noise, dropout, task_key, retries, max_seeds in GRID:
            if seed_base >= max_seeds:
                continue
            if datetime.now() >= deadline:
                print(f"[isaac-sweep] deadline after {total} episodes", flush=True)
                return 0
            done = done_keys(args.out)
            for i in range(CHUNK):
                seed = seed_base + i
                key = (variant, 1e3 * noise, dropout, seed, task_key, retries)
                if key in done:
                    continue
                t0 = time.perf_counter()
                try:
                    rec = run_episode(seed, variant, noise, dropout,
                                      max_retries=retries, task_key=task_key)
                except Exception as exc:
                    rec = {"backend": "isaac", "variant": variant, "seed": seed,
                           "noise_std_mm": 1e3 * noise, "dropout": dropout,
                           "task_key": task_key, "max_retries": retries,
                           "success": False,
                           "error": f"{type(exc).__name__}: {exc}"}
                with open(args.out, "a", encoding="utf-8") as fh:
                    fh.write(json.dumps(rec) + "\n")
                total += 1
                print(f"[isaac-sweep] {variant} task={task_key} noise={noise*1e3:g}mm "
                      f"drop={dropout:g} r={retries} seed={seed}: "
                      f"ok={rec.get('success')} {time.perf_counter()-t0:.1f}s "
                      f"(total {total})", flush=True)
    print(f"[isaac-sweep] grid complete: {total} episodes", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
