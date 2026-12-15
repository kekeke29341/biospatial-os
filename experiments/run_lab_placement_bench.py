"""L1 / I4 Lab Placement Bench — no physical arm required.

    python experiments/run_lab_placement_bench.py --n 100
"""
from __future__ import annotations

import argparse
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from biospatial_os.labbench.placement import run_ablation


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--n", type=int, default=100)
    p.add_argument("--seed0", type=int, default=0)
    p.add_argument("--out", default="docs/benchmarks/2026-11-10/lab_placement_bench.json")
    args = p.parse_args(argv)

    result = run_ablation(n=args.n, seed0=args.seed0)
    print(json.dumps(result, indent=2))

    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    out_path = args.out if os.path.isabs(args.out) else os.path.join(root, args.out)
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    with open(out_path, "w", encoding="utf-8") as fh:
        json.dump(result, fh, indent=2)
    print(f"gate_pass={result['gate_pass']} -> {out_path}")
    return 0 if result["gate_pass"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
