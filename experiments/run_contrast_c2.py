"""C2 — GT / noise / occlusion-bias contrast (paired seeds).

WP4 pre-declared gates (original C2; no ε):
  - under bias: baseline success ≤ 50% of GT baseline success
  - under bias: full success ≥ GT full success − 10 pt
  - each condition n≥400, paired seeds (seed0+i)
  - Boundary equality → BORDERLINE (increase n); do not flip with ε

Optional C2' (declared here before run; separate from C2):
  - capture_rate = fraction with final_offset_mm ≤ 8.0
  - C2' gate: under bias, full capture_rate ≥ GT full capture_rate − 10 pt

    python experiments/run_contrast_c2.py --n 400 --out docs/benchmarks/2026-11-13/contrast_c2.json
"""
from __future__ import annotations

import argparse
import json
import math
import os
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from biospatial_os.app.benchmark import run_episode

CONDITIONS = {
    "gt": {"noise_std": 0.0, "dropout": 0.0, "depth_bias_m": 0.0},
    "noise": {"noise_std": 0.004, "dropout": 0.15, "depth_bias_m": 0.0},
    "occl_bias_40mm": {"noise_std": 0.0, "dropout": 0.0, "depth_bias_m": 0.040},
}
CAPTURE_MM = 8.0


def wilson_ci(k: int, n: int, z: float = 1.96) -> tuple[float, float]:
    if n <= 0:
        return (0.0, 1.0)
    p = k / n
    den = 1 + z * z / n
    centre = (p + z * z / (2 * n)) / den
    half = z * math.sqrt((p * (1 - p) + z * z / (4 * n)) / n) / den
    return (max(0.0, centre - half), min(1.0, centre + half))


def _rate_pack(rows: list[dict], key: str = "success") -> dict:
    n = len(rows)
    if key == "capture":
        k = sum(
            1
            for r in rows
            if r.get("final_offset_mm") is not None
            and float(r["final_offset_mm"]) <= CAPTURE_MM
        )
    else:
        k = sum(1 for r in rows if r.get("success"))
    lo, hi = wilson_ci(k, n)
    return {
        "n": n,
        "successes" if key != "capture" else "captures": k,
        "rate": k / max(n, 1),
        "wilson95": [lo, hi],
    }


def _med(vals):
    xs = sorted(v for v in vals if v is not None)
    if not xs:
        return None
    return float(xs[len(xs) // 2])


def _gate_le(lhs: float, rhs: float) -> str:
    if lhs < rhs:
        return "PASS"
    if lhs == rhs:
        return "BORDERLINE"
    return "FAIL"


def _gate_ge(lhs: float, rhs: float) -> str:
    if lhs > rhs:
        return "PASS"
    if lhs == rhs:
        return "BORDERLINE"
    return "FAIL"


def run_c2(n: int = 400, seed0: int = 0, task_key: str = "well_plate") -> dict:
    by_cond: dict[str, dict[str, list]] = {}
    for cname, cfg in CONDITIONS.items():
        by_cond[cname] = {"baseline": [], "full": []}
        for variant in ("baseline", "full"):
            for i in range(n):
                seed = seed0 + i  # paired across conditions/variants
                rec = run_episode(
                    seed=seed,
                    variant=variant,
                    noise_std=cfg["noise_std"],
                    dropout=cfg["dropout"],
                    depth_bias_m=cfg["depth_bias_m"],
                    max_retries=2,
                    task_key=task_key,
                )
                by_cond[cname][variant].append(rec)
                print(
                    f"[C2 {cname}/{variant}] seed={seed} "
                    f"success={rec.get('success')} "
                    f"xy_err={rec.get('mean_xy_err_mm')} "
                    f"offset={rec.get('final_offset_mm')}",
                    flush=True,
                )

    success = {
        c: {v: _rate_pack(by_cond[c][v], "success") for v in ("baseline", "full")}
        for c in CONDITIONS
    }
    capture = {
        c: {v: _rate_pack(by_cond[c][v], "capture") for v in ("baseline", "full")}
        for c in CONDITIONS
    }

    gt_b = success["gt"]["baseline"]["rate"]
    gt_f = success["gt"]["full"]["rate"]
    bias_b = success["occl_bias_40mm"]["baseline"]["rate"]
    bias_f = success["occl_bias_40mm"]["full"]["rate"]

    g_base = _gate_le(bias_b, 0.5 * gt_b if gt_b > 0 else 0.5)
    g_full = _gate_ge(bias_f, gt_f - 0.10)
    g_n = "PASS" if n >= 400 else "FAIL"
    # Overall: any BORDERLINE stays BORDERLINE unless another FAIL
    statuses = {g_base, g_full, g_n}
    if "FAIL" in statuses:
        overall = "FAIL"
    elif "BORDERLINE" in statuses:
        overall = "BORDERLINE"
    else:
        overall = "PASS"

    # C2' capture gate (pre-declared separately)
    gt_f_cap = capture["gt"]["full"]["rate"]
    bias_f_cap = capture["occl_bias_40mm"]["full"]["rate"]
    g_c2p = _gate_ge(bias_f_cap, gt_f_cap - 0.10)

    commit = subprocess.check_output(
        ["git", "rev-parse", "HEAD"], text=True
    ).strip()

    return {
        "schema": "biospatial.c2_contrast.v1",
        "generated": datetime.now(timezone.utc).isoformat(),
        "commit": commit,
        "n": n,
        "seed0": seed0,
        "task_key": task_key,
        "paired_seeds": True,
        "epsilon_used": False,
        "conditions": CONDITIONS,
        "success": success,
        "capture_8mm": capture,
        "rates": {  # backward-compat flat rates
            c: {v: success[c][v]["rate"] for v in ("baseline", "full")}
            for c in CONDITIONS
        },
        "gate_c2": {
            "baseline_bias_le_half_gt": g_base,
            "full_bias_within_10pt_of_gt": g_full,
            "n_ge_400": g_n,
            "status": overall,
            "gt_baseline": gt_b,
            "gt_full": gt_f,
            "bias_baseline": bias_b,
            "bias_full": bias_f,
        },
        "gate_c2_prime_capture": {
            "declared_before_run": True,
            "metric": f"final_offset_mm <= {CAPTURE_MM}",
            "full_bias_within_10pt_of_gt_capture": g_c2p,
            "gt_full_capture": gt_f_cap,
            "bias_full_capture": bias_f_cap,
            "status": g_c2p,
        },
        "episodes_summary": {
            c: {
                v: {
                    **success[c][v],
                    "capture_8mm": capture[c][v],
                    "median_xy_err_mm": _med(
                        [r.get("mean_xy_err_mm") for r in by_cond[c][v]]
                    ),
                    "median_final_offset_mm": _med(
                        [r.get("final_offset_mm") for r in by_cond[c][v]]
                    ),
                }
                for v in ("baseline", "full")
            }
            for c in CONDITIONS
        },
    }


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--n", type=int, default=400)
    p.add_argument("--seed0", type=int, default=0)
    p.add_argument("--task", default="well_plate")
    p.add_argument("--out", default="docs/benchmarks/2026-11-13/contrast_c2.json")
    args = p.parse_args(argv)

    result = run_c2(n=args.n, seed0=args.seed0, task_key=args.task)
    print(json.dumps({k: result[k] for k in result if k != "episodes_summary"}, indent=2))
    print(json.dumps(result["episodes_summary"], indent=2))

    root = Path(__file__).resolve().parents[1]
    out = Path(args.out) if os.path.isabs(args.out) else root / args.out
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    status = result["gate_c2"]["status"]
    print(f"C2 {status} -> {out}")
    print(f"C2' capture {result['gate_c2_prime_capture']['status']}")
    return 0 if status == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
