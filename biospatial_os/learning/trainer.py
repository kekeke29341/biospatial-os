"""Tabular preference trainer (MLOps train step v0 — no torch).

Learns a discrete policy from logged transitions: for each observation key,
keep an empirical mean reward per action. At inference, pick the argmax action
among legal candidates, falling back to a provided baseline when the state is
unseen.

This is intentionally small. The registry contract (`policy.json`) is what a
later SB3 / RLlib / Isaac Lab trainer must honour so promotion gates stay the
same.
"""
from __future__ import annotations

from collections import defaultdict
from typing import Any, Callable


def _obs_key(obs: dict[str, Any]) -> str:
    """Stable, coarse key. Callers should already bin continuous fields."""
    items = sorted((k, obs[k]) for k in obs if not k.startswith("_"))
    return repr(items)


class TabularRewardPolicy:
    def __init__(self, table: dict[str, dict[str, float]] | None = None,
                 counts: dict[str, dict[str, int]] | None = None,
                 min_count: int = 3):
        self.table = table or {}
        self.counts = counts or {}
        self.min_count = min_count

    def update(self, obs: dict[str, Any], action_id: str, reward: float) -> None:
        key = _obs_key(obs)
        bucket = self.table.setdefault(key, {})
        count_bucket = self.counts.setdefault(key, {})
        n = count_bucket.get(action_id, 0)
        old = bucket.get(action_id, 0.0)
        bucket[action_id] = (old * n + reward) / (n + 1)
        count_bucket[action_id] = n + 1

    def prefer(self, obs: dict[str, Any], candidates: list[str],
               fallback: str | None = None) -> str:
        key = _obs_key(obs)
        scores = self.table.get(key, {})
        counts = self.counts.get(key, {})
        ranked = [
            (scores[a], a) for a in candidates
            if a in scores and counts.get(a, 0) >= self.min_count
        ]
        if not ranked:
            if fallback is not None:
                return fallback
            return candidates[0]
        ranked.sort(reverse=True)
        return ranked[0][1]

    def to_dict(self) -> dict[str, Any]:
        return {
            "kind": "tabular_reward",
            "min_count": self.min_count,
            "table": self.table,
            "counts": self.counts,
        }

    @classmethod
    def from_dict(cls, payload: dict[str, Any]) -> "TabularRewardPolicy":
        return cls(
            table=payload.get("table") or {},
            counts=payload.get("counts") or {},
            min_count=int(payload.get("min_count", 3)),
        )


def train_from_episodes(
    episodes: list[dict[str, Any]],
    *,
    action_id_fn: Callable[[dict[str, Any]], str],
    obs_fn: Callable[[dict[str, Any]], dict[str, Any]] | None = None,
    min_count: int = 3,
) -> TabularRewardPolicy:
    """Fit on transition-level rewards. Episode success is not required."""
    policy = TabularRewardPolicy(min_count=min_count)
    for ep in episodes:
        for tr in ep.get("transitions") or []:
            obs = obs_fn(tr["obs"]) if obs_fn else tr["obs"]
            action_id = action_id_fn(tr["action"])
            policy.update(obs, action_id, float(tr["reward"]))
    return policy


def aggregate_tag_rates(episodes: list[dict[str, Any]]) -> dict[str, float]:
    """Cheap dataset health metrics for the run report."""
    n = max(len(episodes), 1)
    counts: dict[str, int] = defaultdict(int)
    success = 0
    for ep in episodes:
        counts[ep.get("tag", "unknown")] += 1
        if ep.get("success"):
            success += 1
    out = {f"tag_rate/{k}": v / n for k, v in counts.items()}
    out["success_rate"] = success / n
    return out
