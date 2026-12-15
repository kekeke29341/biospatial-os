"""CI smoke: canonical full variant n=20 must reach success ≥ 0.95.

Exit 0 on PASS, 1 on FAIL. Writes JSON next to other WP0 artifacts when --out is set.

    python experiments/run_wp0_ci_smoke.py
"""
from __future__ import annotations

import argparse
import json
import math
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
GATE = 0.95
N = 20
SEED0 = 0


def wilson_ci(k: int, n: int, z: float = 1.96) -> tuple[float, float]:
    if n <= 0:
        return (0.0, 1.0)
    p = k / n
    den = 1 + z * z / n
    centre = (p + z * z / (2 * n)) / den
    half = z * math.sqrt((p * (1 - p) + z * z / (4 * n)) / n) / den
    return (max(0.0, centre - half), min(1.0, centre + half))


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--n", type=int, default=N)
    ap.add_argument("--seed0", type=int, default=SEED0)
    ap.add_argument("--gate", type=float, default=GATE)
    ap.add_argument("--out", type=Path, default=None)
    args = ap.parse_args()

    sys.path.insert(0, str(ROOT))
    from biospatial_os.app.benchmark import run_episode

    rows = []
    for i in range(args.n):
        rec = run_episode(
            seed=args.seed0 + i,
            variant="full",
            noise_std=0.004,
            dropout=0.15,
            max_retries=2,
            task_key="well_plate",
        )
        rows.append(rec)
        print(
            f"[full] seed={args.seed0 + i} success={rec.get('success')} "
            f"xy={rec.get('mean_xy_err_mm')}",
            flush=True,
        )

    k = sum(1 for r in rows if r.get("success"))
    n = len(rows)
    rate = k / max(n, 1)
    lo, hi = wilson_ci(k, n)
    ok = rate >= args.gate
    commit = subprocess.check_output(
        ["git", "rev-parse", "HEAD"], cwd=str(ROOT), text=True
    ).strip()
    payload = {
        "schema": "biospatial.wp0_ci_smoke.v1",
        "generated": datetime.now(timezone.utc).isoformat(),
        "commit": commit,
        "n": n,
        "successes": k,
        "success_rate": rate,
        "wilson95": [lo, hi],
        "gate": args.gate,
        "gate_status": "PASS" if ok else "FAIL",
        "seed0": args.seed0,
        "variant": "full",
        "noise_std": 0.004,
        "dropout": 0.15,
        "max_retries": 2,
        "task_key": "well_plate",
    }
    print(json.dumps(payload, indent=2), flush=True)
    if args.out is not None:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
