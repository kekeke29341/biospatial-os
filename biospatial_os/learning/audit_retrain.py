"""CL2.1: retrain a tabular lab policy from audit-flywheel episodes.

Audit transitions are event-level (grasp/place), not bucket choices, so this
module maps them into a *recovery preference* table:

* observation key ≈ coarse pose confidence / attempt index
* action ≈ ``retry`` vs ``accept`` (from whether the next attempt succeeded)

The resulting ``policy.json`` is stored under the lab domain with kind
``tabular_audit_recovery`` so the registry contract stays intact.
"""
from __future__ import annotations

from typing import Any

from .registry import LocalRegistry
from .trainer import TabularRewardPolicy, aggregate_tag_rates
from .types import Domain


def _recovery_transitions(episodes: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Synthesize (obs, action, reward) rows from grasp attempt sequences."""
    rows: list[dict[str, Any]] = []
    for ep in episodes:
        grasp_infos = []
        for t in ep.get("transitions") or []:
            info = t.get("info") or {}
            if info.get("event") == "grasp_attempt" or (
                t.get("action") or {}
            ).get("event") == "grasp_attempt":
                grasp_infos.append({**info, "reward_hint": t.get("reward")})
        if len(grasp_infos) < 1:
            continue
        for i, g in enumerate(grasp_infos):
            attempt = int(g.get("attempt", i))
            xy = float(g.get("xy_error", 0.0) or 0.0)
            conf_bin = int(min(xy, 0.05) // 0.01)
            obs = {"attempt": attempt, "xy_bin": conf_bin}
            success = bool(g.get("success"))
            if success:
                action_id = "accept"
                reward = 1.0
            else:
                has_later_success = any(
                    bool(h.get("success")) for h in grasp_infos[i + 1:]
                )
                action_id = "retry"
                reward = 1.0 if has_later_success else -1.0
            rows.append({
                "obs": obs,
                "action": {"id": action_id},
                "reward": reward,
                "done": i == len(grasp_infos) - 1,
                "info": {"source_episode": ep.get("episode_id")},
            })
            if not success and action_id == "retry":
                rows.append({
                    "obs": obs,
                    "action": {"id": "accept"},
                    "reward": -1.0,
                    "done": True,
                    "info": {"counterfactual": True},
                })
    return rows


def train_recovery_from_episodes(
    episodes: list[dict[str, Any]], *, min_count: int = 1,
) -> TabularRewardPolicy:
    policy = TabularRewardPolicy(min_count=min_count)
    for row in _recovery_transitions(episodes):
        policy.update(row["obs"], row["action"]["id"], float(row["reward"]))
    return policy


def prefer_action(policy: TabularRewardPolicy, attempt: int, xy_error: float) -> str:
    obs = {"attempt": attempt, "xy_bin": int(min(xy_error, 0.05) // 0.01)}
    return policy.prefer(obs, ["retry", "accept"], fallback="retry")


def run_audit_retrain(
    registry: LocalRegistry,
    dataset_uri: str,
    *,
    model_id: str = "audit-recovery-tabular",
) -> dict[str, Any]:
    episodes = registry.load_episodes(dataset_uri)
    policy = train_recovery_from_episodes(episodes)
    ref = registry.save_model(Domain.LAB, {
        **policy.to_dict(),
        "kind": "tabular_audit_recovery",
        "dataset_uri": dataset_uri,
        "n_episodes": len(episodes),
        "tag_summary": aggregate_tag_rates(episodes),
    }, model_id=model_id)
    # Smoke: first-attempt high error should prefer retry when data supports it.
    prefer_high = prefer_action(policy, attempt=0, xy_error=0.04)
    prefer_low = prefer_action(policy, attempt=0, xy_error=0.002)
    report = {
        "model_uri": ref.uri,
        "n_episodes": len(episodes),
        "prefer_high_xy_error": prefer_high,
        "prefer_low_xy_error": prefer_low,
        "gate_CL2_1_retry_on_high_error": prefer_high == "retry",
    }
    registry.save_run(Domain.LAB, report, cycle_id=f"audit-retrain-{model_id}")
    return report
