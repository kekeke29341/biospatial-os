"""IIV-Bench v0 — score a load, then ask the instrument what it thinks.

Every episode here *succeeds* by the criterion the lab-embodied benchmarks use:
each plate ends inside the pose tolerance of a real bucket. What differs is
whether the resulting rotor can actually be spun. See `docs/iiv-bench.md` for
the spec and the gates, which were fixed before this ran.

Seating offsets are not invented: they are bootstrapped from the measured
`final_offset_mm` of this repository's own 12,000-episode benchmark, per stack
variant, so the perception axis is the stack we actually built.

    python experiments/run_iiv_bench.py --episodes 2000 \
        --out experiments/results/iiv.jsonl
"""
from __future__ import annotations

import argparse
import glob
import json
import math
import os
import subprocess
import sys
import time
import zlib

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from biospatial_os.labrules.payloads import sample_batch  # noqa: E402
from biospatial_os.labrules.policy import POLICIES  # noqa: E402
from biospatial_os.labrules.rotor import (  # noqa: E402
    A_4_62_MTP,
    BucketLoad,
    imbalance,
    seat,
)

# The pose tolerance a placement benchmark grades against. An SBS plate is
# 127.8 x 85.5 mm and an MTP bucket swallows it, so 25 mm of centring error is
# "in the bucket" by any pose-level criterion.
POSE_TOLERANCE_MM = 25.0

RESULTS_GLOB = "experiments/results/*.jsonl"


def load_offset_pools(root: str) -> dict[str, np.ndarray]:
    """Bootstrap pools of measured final placement offsets, keyed backend:variant."""
    pools: dict[str, list[float]] = {}
    for path in glob.glob(os.path.join(root, RESULTS_GLOB.replace("/", os.sep))):
        if os.path.basename(path).startswith("iiv"):
            continue
        with open(path, encoding="utf-8") as fh:
            for line in fh:
                try:
                    rec = json.loads(line)
                except json.JSONDecodeError:
                    continue
                variant, offset = rec.get("variant"), rec.get("final_offset_mm")
                if not variant or offset is None or not rec.get("success"):
                    continue
                pools.setdefault(f"{rec.get('backend', 'pybullet')}:{variant}",
                                 []).append(float(offset))
    return {k: np.asarray(v, dtype=float) for k, v in pools.items() if len(v) >= 50}


def git_commit(root: str) -> str:
    try:
        out = subprocess.run(["git", "-C", root, "rev-parse", "--short", "HEAD"],
                             capture_output=True, text=True, timeout=10)
        return out.stdout.strip() or "unknown"
    except Exception:
        return "unknown"


def run_episode(spec, policy_name: str, pool: np.ndarray, count: int,
                seed: int) -> dict:
    """One load-the-rotor episode. Returns a fully scored record."""
    rng = np.random.default_rng(seed)
    batch = sample_batch(rng, count)
    masses = [m for _, m in batch]

    assign = POLICIES[policy_name](spec, masses, rng)

    # The physical outcome: everything the robot places -- plates and the
    # policy's own counterweight blanks -- lands with a measured placement error.
    placed: list[tuple[int, float]] = [(b, m) for b, m
                                       in zip(assign.plate_buckets, masses) if b >= 0]
    placed += [(b, m) for b, m in assign.blanks]

    raw_loads: list[BucketLoad] = []
    seated_loads: list[BucketLoad] = []
    offsets_mm: list[float] = []
    n_unseated = 0
    for bucket, mass in placed:
        r_mm = float(rng.choice(pool))
        phi = float(rng.uniform(0.0, 2.0 * math.pi))
        offsets_mm.append(r_mm)
        raw = (r_mm * math.cos(phi) / 1000.0, r_mm * math.sin(phi) / 1000.0)
        landed, residual = seat(spec, raw)
        if not landed:
            # Counterfactual for the balance channel: what this load would have
            # contributed had the bucket been wide enough to capture it.
            scale = spec.seat_clearance_m / (r_mm / 1000.0)
            residual = (raw[0] * scale, raw[1] * scale)
            n_unseated += 1
        raw_loads.append(BucketLoad(bucket, mass, raw))
        seated_loads.append(BucketLoad(bucket, mass, residual))

    # Three readings of the same load, which between them say where the grams
    # came from:
    #   bal   -- the rotor as built: policy choice + the clearance the bucket
    #            still allows after its chamfer has funnelled the plate in.
    #   ideal -- the same slots, placed perfectly: the placement *decision* alone.
    #   flat  -- the same slots on a destination with no chamfer (an open nest,
    #            which is what this repo's current centrifuge model actually is):
    #            here the millimetres are a linear tax instead of a threshold.
    bal = imbalance(spec, seated_loads, apply_seating=False)
    ideal = imbalance(spec, [BucketLoad(l.bucket, l.mass_g) for l in seated_loads],
                      apply_seating=False)
    flat = imbalance(spec, raw_loads, apply_seating=False)

    max_offset = max(offsets_mm)
    placement_success = max_offset <= POSE_TOLERANCE_MM

    return {
        "policy": policy_name,
        "n_plates": count,
        "seed": seed,
        "plate_types": [k for k, _ in batch],
        "masses_g": [round(m, 3) for m in masses],
        "plate_buckets": list(assign.plate_buckets),
        "n_deferred": len(assign.deferred),
        "blanks": [[int(b), round(m, 3)] for b, m in assign.blanks],
        "planned_equiv_g": (None if math.isnan(assign.planned_equiv_g)
                            else round(assign.planned_equiv_g, 4)),
        "offsets_mm": [round(r, 4) for r in offsets_mm],
        "max_offset_mm": round(max_offset, 4),
        "placement_success": bool(placement_success),
        "equiv_g": round(bal.equiv_g, 4),
        "equiv_g_seated_ideal": round(ideal.equiv_g, 4),
        "equiv_g_flat_nest": round(flat.equiv_g, 4),
        "offset_cost_g": round(bal.equiv_g - ideal.equiv_g, 4),
        "offset_cost_flat_g": round(flat.equiv_g - ideal.equiv_g, 4),
        "balance_ok": bool(bal.within_limit),
        "balance_ok_flat": bool(flat.within_limit),
        "n_unseated": int(n_unseated),
        "all_seated": bool(n_unseated == 0),
        "instrument_valid": bool(bal.within_limit and n_unseated == 0),
        "force_n_rated": round(bal.force_n(spec.rated_rpm), 2),
    }


def main() -> int:
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--episodes", type=int, default=2000,
                    help="episodes per (policy, stack, plate count) cell")
    ap.add_argument("--policies", default=",".join(POLICIES))
    ap.add_argument("--stacks", default="pybullet:baseline,pybullet:full,isaac:full")
    ap.add_argument("--counts", default="1,2,3,4")
    ap.add_argument("--out", default="experiments/results/iiv.jsonl")
    args = ap.parse_args()

    spec = A_4_62_MTP
    pools = load_offset_pools(root)
    stacks = [s for s in args.stacks.split(",") if s]
    missing = [s for s in stacks if s not in pools]
    if missing:
        print(f"no measured offset pool for {missing}; available: {sorted(pools)}",
              file=sys.stderr)
        return 2

    policies = [p for p in args.policies.split(",") if p]
    counts = [int(c) for c in args.counts.split(",") if c]
    out_path = os.path.join(root, args.out)
    os.makedirs(os.path.dirname(out_path), exist_ok=True)

    meta = {
        "kind": "meta",
        "commit": git_commit(root),
        "rotor": spec.key,
        "limit_g": spec.max_imbalance_g,
        "bucket_radius_m": spec.bucket_radius_m,
        "seat_clearance_m": spec.seat_clearance_m,
        "capture_radius_m": spec.capture_radius_m,
        "pose_tolerance_mm": POSE_TOLERANCE_MM,
        "episodes_per_cell": args.episodes,
        "offset_pools": {s: {"n": int(pools[s].size),
                             "median_mm": round(float(np.median(pools[s])), 3),
                             "p90_mm": round(float(np.percentile(pools[s], 90)), 3)}
                         for s in stacks},
    }

    t0 = time.time()
    written = 0
    with open(out_path, "w", encoding="utf-8") as fh:
        fh.write(json.dumps(meta) + "\n")
        for policy in policies:
            for stack in stacks:
                pool = pools[stack]
                for count in counts:
                    # Deterministic across processes: str.__hash__ is salted by
                    # PYTHONHASHSEED, crc32 is not, and G5 asks for reproducibility.
                    cell = f"{policy}|{stack}|{count}".encode()
                    base = (zlib.crc32(cell) % 1_000_000) * 100_000
                    for i in range(args.episodes):
                        rec = run_episode(spec, policy, pool, count, base + i)
                        rec["stack"] = stack
                        fh.write(json.dumps(rec) + "\n")
                        written += 1
                print(f"{policy:16s} {stack:18s} done "
                      f"({written} episodes, {time.time() - t0:.0f}s)")

    print(f"\n{written} episodes -> {out_path} ({time.time() - t0:.0f}s)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
