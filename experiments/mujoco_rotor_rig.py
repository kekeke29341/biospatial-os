"""MuJoCo 4 instrument-in-the-loop rotor sweep (Isaac G1 twin).

Prefer WSL on this machine — Windows Smart App Control blocks the MuJoCo pip
wheel DLLs in the native venvs:

    wsl -d Ubuntu -- bash scripts/run_mujoco_wsl.sh experiments/mujoco_rotor_rig.py
"""
from __future__ import annotations

import argparse
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--rpm", type=float, default=600.0)
    ap.add_argument("--deltas-g", default="0,10,20,30,45,60,90,120")
    ap.add_argument("--base-mass-g", type=float, default=100.0)
    ap.add_argument("--out", default="docs/benchmarks/2026-11-10/mujoco_rotor_rig.json")
    ap.add_argument("--write-demo-xml", default="assets/mujoco/rotor_demo.xml")
    args = ap.parse_args(argv)

    try:
        import mujoco  # noqa: F401
    except ImportError as exc:
        print("mujoco import failed:", exc, file=sys.stderr)
        print("On Windows, use WSL: bash scripts/run_mujoco_wsl.sh "
              "experiments/mujoco_rotor_rig.py", file=sys.stderr)
        return 2

    from biospatial_os.sim_mujoco.rotor_rig import sweep, write_demo_xml

    if args.write_demo_xml:
        path = write_demo_xml(args.write_demo_xml, rpm=args.rpm)
        print(f"wrote Studio demo XML -> {path}")

    deltas = [float(d) for d in args.deltas_g.split(",") if d]
    result = sweep(deltas, rpm=args.rpm, base_mass_g=args.base_mass_g)
    for row in result["points"]:
        print(
            f"delta {row['delta_g']:6.1f} g  ->  |U| {row['u_g_mm']:8.1f} g.mm   "
            f"measured {row['amp_dft_mm']:.4f} mm   "
            f"theory {row['theory_amp_mm']:.4f} mm   "
            f"spin {row['measured_rpm']:.1f} rpm"
        )

    print(
        f"\nPearson r = {result['pearson_r']:.4f}   "
        f"slope ratio = {result['slope_ratio']:.3f}"
    )
    print(f"G1 {'PASS' if result['gate_g1_pass'] else 'FAIL'}")

    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    out_path = args.out if os.path.isabs(args.out) else os.path.join(root, args.out)
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    with open(out_path, "w", encoding="utf-8") as fh:
        json.dump(result, fh, indent=2)
    print(f"-> {out_path}")
    return 0 if result["gate_g1_pass"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
