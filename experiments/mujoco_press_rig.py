"""MuJoCo 4 manufacturing press correlation (Isaac M1.0 twin).

    wsl -d Ubuntu -- bash scripts/run_mujoco_wsl.sh experiments/mujoco_press_rig.py
"""
from __future__ import annotations

import argparse
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--limit", type=int, default=0)
    p.add_argument("--out", default="docs/benchmarks/2026-11-10/mujoco_press_rig.json")
    args = p.parse_args(argv)

    try:
        import mujoco  # noqa: F401
    except ImportError as exc:
        print("mujoco import failed:", exc, file=sys.stderr)
        print("On Windows, use WSL: bash scripts/run_mujoco_wsl.sh "
              "experiments/mujoco_press_rig.py", file=sys.stderr)
        return 2

    from biospatial_os.sim_mujoco.press_rig import run_sweep

    summary = run_sweep(limit=args.limit)
    for row in summary["rows"]:
        print(
            f"bore={row['bore_mm']:.2f} shaft={row['shaft_mm']:.2f} "
            f"err={row['err_xy_mm']:.1f} → mujoco={row['mujoco_outcome']} "
            f"analytic={row['analytic_outcome']} agree={row['agree']}"
        )
    print(json.dumps({k: summary[k] for k in ("n", "agree_rate", "gate_M1_0", "threshold")},
                     indent=2))

    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    out_path = args.out if os.path.isabs(args.out) else os.path.join(root, args.out)
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    with open(out_path, "w", encoding="utf-8") as fh:
        json.dump(summary, fh, indent=2)
    return 0 if summary["gate_M1_0"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
