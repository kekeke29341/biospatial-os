"""Domain plugins that wire lab / mfg envs into `run_cycle`."""
from __future__ import annotations

from .cycle import DomainPlugin
from .envs.lab_placement import (
    LabPlacementEnv,
    evaluate_lab,
    rollout_heuristic as lab_rollout_heuristic,
    rollout_learned as lab_rollout_learned,
)
from .envs.mfg_insert import (
    MfgInsertEnv,
    evaluate_mfg,
    rollout_heuristic as mfg_rollout_heuristic,
    rollout_learned as mfg_rollout_learned,
)
from .types import Domain, GateSpec


def lab_plugin(collect_policy: str = "generic_nearest") -> DomainPlugin:
    def collect(n: int, seed0: int):
        env = LabPlacementEnv()
        # Mix a strong teacher so the tabular policy sees positive reward.
        policies = [collect_policy, "mass_balanced", "mass_balanced_refuse"]
        out = []
        for i in range(n):
            name = policies[i % len(policies)]
            out.append(lab_rollout_heuristic(env, seed0 + i, name))
        return out

    def eval_baseline(n: int, seed0: int):
        return evaluate_lab(
            lambda env, seed: lab_rollout_heuristic(env, seed, collect_policy),
            n, seed0,
        )

    def eval_learned(model, n: int, seed0: int):
        return evaluate_lab(
            lambda env, seed: lab_rollout_learned(env, seed, model, collect_policy),
            n, seed0,
        )

    return DomainPlugin(
        domain=Domain.LAB,
        collect=collect,
        evaluate_baseline=eval_baseline,
        evaluate_learned=eval_learned,
        action_id_fn=lambda action: str(action["bucket"]),
        gates=[
            GateSpec("lab_success_floor", "success_rate", ">=", 0.55),
            GateSpec("lab_beats_baseline", "delta/success_rate", ">=", 0.05),
            GateSpec("lab_equiv_improved", "delta_neg/equiv_g_mean", ">=", 5.0),
        ],
        collect_policy_label=collect_policy,
    )


def mfg_plugin(collect_policy: str = "generic_nearest") -> DomainPlugin:
    def collect(n: int, seed0: int):
        env = MfgInsertEnv()
        policies = [collect_policy, "clearance_aware"]
        out = []
        for i in range(n):
            name = policies[i % len(policies)]
            out.append(mfg_rollout_heuristic(env, seed0 + i, name))
        return out

    def eval_baseline(n: int, seed0: int):
        return evaluate_mfg(
            lambda env, seed: mfg_rollout_heuristic(env, seed, collect_policy),
            n, seed0,
        )

    def eval_learned(model, n: int, seed0: int):
        return evaluate_mfg(
            lambda env, seed: mfg_rollout_learned(env, seed, model, collect_policy),
            n, seed0,
        )

    return DomainPlugin(
        domain=Domain.MFG,
        collect=collect,
        evaluate_baseline=eval_baseline,
        evaluate_learned=eval_learned,
        action_id_fn=lambda action: str(action["pocket"]),
        gates=[
            GateSpec("mfg_success_floor", "success_rate", ">=", 0.40),
            GateSpec("mfg_beats_baseline", "delta/success_rate", ">=", 0.05),
            GateSpec("mfg_lir_bounded", "lir_rate", "<=", 0.45),
        ],
        collect_policy_label=collect_policy,
    )
