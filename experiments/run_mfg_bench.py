"""Manufacturing fixture bench — policy contrast (IIV-style for cells).

Compares `generic_nearest` vs `clearance_aware` on pose-pass / fixture-fail
(LIR) and episode success. Pre-declared gates live in
`docs/dual-track-learning.md`.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from biospatial_os.learning.envs.mfg_insert import MfgInsertEnv, evaluate_mfg, rollout_heuristic


def _tag_breakdown(policy: str, n: int, seed0: int) -> dict:
    env = MfgInsertEnv()
    tags: dict[str, int] = {}
    for i in range(n):
        ep = rollout_heuristic(env, seed0 + i, policy)
        tags[ep.tag.value] = tags.get(ep.tag.value, 0) + 1
    return {k: v / n for k, v in tags.items()}


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--n", type=int, default=200)
    p.add_argument("--seed", type=int, default=0)
    args = p.parse_args(argv)

    results = {}
    for name in ("generic_nearest", "clearance_aware"):
        metrics = evaluate_mfg(
            lambda env, seed, n=name: rollout_heuristic(env, seed, n),
            args.n, args.seed,
        )
        metrics["tags"] = _tag_breakdown(name, args.n, args.seed)
        results[name] = metrics
        print(f"{name}: {json.dumps(metrics, sort_keys=True)}")

    delta = (
        results["clearance_aware"]["success_rate"]
        - results["generic_nearest"]["success_rate"]
    )
    lir_delta = (
        results["generic_nearest"]["lir_rate"]
        - results["clearance_aware"]["lir_rate"]
    )
    # Gates from dual-track doc (M0).
    gates = {
        "M0.success_delta>=0.15": delta >= 0.15,
        "M0.lir_reduction>=0.10": lir_delta >= 0.10,
    }
    for k, ok in gates.items():
        print(f"gate {'PASS' if ok else 'FAIL'}: {k}")
    print(json.dumps({"delta_success": delta, "lir_reduction": lir_delta}, indent=2))
    return 0 if all(gates.values()) else 1


if __name__ == "__main__":
    raise SystemExit(main())
