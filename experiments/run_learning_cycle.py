"""Run one continuous-learning cycle for lab, mfg, or both.

Examples::

    python -m experiments.run_learning_cycle --domain both --n-collect 200
    python -m experiments.run_learning_cycle --domain lab --registry artifacts/registry
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

# Allow `python -m experiments.run_learning_cycle` from repo root.
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from biospatial_os.learning import (
    LocalRegistry,
    default_registry_root,
    lab_plugin,
    mfg_plugin,
    run_cycle,
)


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--domain", choices=("lab", "mfg", "both"), default="both")
    p.add_argument("--n-collect", type=int, default=200)
    p.add_argument("--n-eval", type=int, default=100)
    p.add_argument("--seed", type=int, default=0)
    p.add_argument("--registry", type=str, default=None)
    args = p.parse_args(argv)

    root = Path(args.registry) if args.registry else default_registry_root()
    registry = LocalRegistry(root)
    plugins = []
    if args.domain in ("lab", "both"):
        plugins.append(lab_plugin())
    if args.domain in ("mfg", "both"):
        plugins.append(mfg_plugin())

    reports = []
    for plugin in plugins:
        report = run_cycle(
            plugin, registry,
            n_collect=args.n_collect,
            n_eval=args.n_eval,
            seed0=args.seed,
        )
        reports.append(report)
        status = "PROMOTE" if report.promoted else "HOLD"
        print(f"[{report.domain.value}] {status}  cycle={report.cycle_id}")
        print(f"  baseline: {json.dumps(report.baseline_metrics, sort_keys=True)}")
        print(f"  learned:  {json.dumps(report.learned_metrics, sort_keys=True)}")
        for g in report.gates:
            mark = "PASS" if g["pass"] else "FAIL"
            print(f"  gate {mark}: {g['name']} {g['metric']}={g['value']} "
                  f"({g['op']} {g['threshold']})")
        print(f"  model: {report.artifact_uri}")
    return 0 if all(r.promoted for r in reports) else 1


if __name__ == "__main__":
    raise SystemExit(main())
