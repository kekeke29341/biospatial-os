"""One continuous-learning cycle: collect → register → train → evaluate → promote.

Domain plugins supply collect/eval callables; the cycle owns MLOps v0 concerns
(registry, gates, promotion).
"""
from __future__ import annotations

import uuid
from dataclasses import dataclass
from typing import Any, Callable

from .registry import LocalRegistry
from .trainer import TabularRewardPolicy, aggregate_tag_rates, train_from_episodes
from .types import CycleReport, Domain, EpisodeRecord, GateSpec


@dataclass
class DomainPlugin:
    domain: Domain
    collect: Callable[[int, int], list[EpisodeRecord]]
    """(n, seed0) -> episodes under the baseline / mixed collection policy."""
    evaluate_baseline: Callable[[int, int], dict[str, float]]
    evaluate_learned: Callable[[TabularRewardPolicy, int, int], dict[str, float]]
    action_id_fn: Callable[[dict[str, Any]], str]
    gates: list[GateSpec]
    collect_policy_label: str = "collect"


def run_cycle(
    plugin: DomainPlugin,
    registry: LocalRegistry,
    *,
    n_collect: int = 200,
    n_eval: int = 100,
    seed0: int = 0,
    cycle_id: str | None = None,
) -> CycleReport:
    cycle_id = cycle_id or f"cyc-{uuid.uuid4().hex[:10]}"
    episodes = plugin.collect(n_collect, seed0)
    ds = registry.save_episodes(plugin.domain, episodes)
    raw = [ep.to_dict() for ep in episodes]
    model = train_from_episodes(raw, action_id_fn=plugin.action_id_fn)
    mdl = registry.save_model(plugin.domain, model.to_dict())

    baseline_metrics = plugin.evaluate_baseline(n_eval, seed0 + 10_000)
    learned_metrics = plugin.evaluate_learned(model, n_eval, seed0 + 10_000)
    baseline_metrics.update({f"collect/{k}": v for k, v in aggregate_tag_rates(raw).items()})

    gate_rows: list[dict[str, Any]] = []
    promoted = True
    for gate in plugin.gates:
        # Gates apply to the *learned* policy unless the metric is prefixed.
        source = learned_metrics
        metric = gate.metric
        if metric.startswith("delta/"):
            # delta/<name> := learned - baseline
            key = metric.split("/", 1)[1]
            source = {
                metric: learned_metrics.get(key, 0.0) - baseline_metrics.get(key, 0.0)
            }
        elif metric.startswith("delta_neg/"):
            # delta_neg/<name> := baseline - learned  (lower-is-better metrics)
            key = metric.split("/", 1)[1]
            source = {
                metric: baseline_metrics.get(key, 0.0) - learned_metrics.get(key, 0.0)
            }
        ok, value = gate.check(source)
        gate_rows.append({
            "name": gate.name,
            "metric": gate.metric,
            "op": gate.op,
            "threshold": gate.threshold,
            "value": value,
            "pass": ok,
        })
        promoted = promoted and ok

    report = CycleReport(
        domain=plugin.domain,
        cycle_id=cycle_id,
        n_collect=n_collect,
        n_train=sum(len(ep.transitions) for ep in episodes),
        baseline_metrics=baseline_metrics,
        learned_metrics=learned_metrics,
        gates=gate_rows,
        promoted=promoted,
        artifact_uri=mdl.uri,
    )
    registry.save_run(plugin.domain, {
        **report.to_dict(),
        "dataset_uri": ds.uri,
        "model_uri": mdl.uri,
    }, cycle_id=cycle_id)
    return report
