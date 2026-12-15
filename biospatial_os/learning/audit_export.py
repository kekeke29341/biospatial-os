"""CL2: audit JSONL → tagged episodes for the learning registry (L5 skeleton).

Splits hash-chained audit files into runs (each ``seq==1`` starts a chain),
tags failure modes from grasp/place/perception events, and emits the same
``EpisodeRecord`` schema the tabular / SB3 flywheel already consumes.
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Iterable

from biospatial_os.compliance.audit import AuditLog

from .types import Domain, EpisodeRecord, FailureTag, Transition


def iter_records(path: str | Path) -> Iterable[dict[str, Any]]:
    with open(path, encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if line:
                yield json.loads(line)


def split_runs(records: Iterable[dict[str, Any]]) -> list[list[dict[str, Any]]]:
    runs: list[list[dict[str, Any]]] = []
    current: list[dict[str, Any]] = []
    for rec in records:
        if rec.get("seq") == 1 and current:
            runs.append(current)
            current = []
        current.append(rec)
    if current:
        runs.append(current)
    return runs


def tag_audit_run(events: list[dict[str, Any]]) -> tuple[FailureTag, bool, dict[str, float]]:
    """Deterministic tagger — the automated baseline for the L5 human-agreement gate."""
    grasps = [e for e in events if e.get("event") == "grasp_attempt"]
    places = [e for e in events if e.get("event") == "place_verify"]
    misses = [e for e in events if e.get("event") == "perception_miss"]
    complete = next((e for e in reversed(events) if e.get("event") == "protocol_complete"), None)

    success = bool(complete and complete.get("success"))
    n_grasp_fail = sum(1 for g in grasps if not g.get("success"))
    n_place_fail = sum(1 for p in places if not p.get("verified"))
    xy_errors = [float(g["xy_error"]) for g in grasps if "xy_error" in g]
    place_offsets = [float(p["xy_offset"]) for p in places if "xy_offset" in p]

    score = {
        "n_grasp_attempts": float(len(grasps)),
        "n_grasp_fail": float(n_grasp_fail),
        "n_place_fail": float(n_place_fail),
        "n_perception_miss": float(len(misses)),
        "xy_error_max": max(xy_errors) if xy_errors else 0.0,
        "place_xy_offset_max": max(place_offsets) if place_offsets else 0.0,
    }

    if misses and not grasps:
        return FailureTag.PERCEPTION_MISS, False, score
    if not success:
        if n_place_fail and not any(p.get("verified") for p in places):
            return FailureTag.PLACE_FAIL, False, score
        if grasps and all(not g.get("success") for g in grasps):
            return FailureTag.GRASP_FAIL, False, score
        if misses:
            return FailureTag.PERCEPTION_MISS, False, score
        return FailureTag.UNKNOWN, False, score
    if n_grasp_fail or n_place_fail:
        return FailureTag.RETRY_RECOVERED, True, score
    return FailureTag.OK, True, score


def run_to_episode(events: list[dict[str, Any]], *, run_index: int,
                   source: str) -> EpisodeRecord:
    tag, success, score = tag_audit_run(events)
    protocol = next((e for e in events if e.get("event") == "protocol"), {})
    transitions: list[Transition] = []
    for e in events:
        et = e.get("event")
        if et not in {"grasp_attempt", "place_verify", "perception_miss", "pose_estimate"}:
            continue
        reward = 0.0
        if et == "grasp_attempt":
            reward = 1.0 if e.get("success") else -1.0
        elif et == "place_verify":
            reward = 1.0 if e.get("verified") else -1.0
        elif et == "perception_miss":
            reward = -1.0
        transitions.append(Transition(
            obs={
                "event": et,
                "attempt": e.get("attempt"),
                "target": e.get("target"),
            },
            action={"event": et},
            reward=reward,
            done=False,
            info={k: v for k, v in e.items() if k not in {"prev", "hash", "seq"}},
        ))
    if transitions:
        transitions[-1].done = True

    return EpisodeRecord(
        domain=Domain.LAB,
        episode_id=f"audit-{Path(source).stem}-{run_index}",
        seed=run_index,
        policy="audit_trace",
        success=success,
        tag=tag,
        score=score,
        transitions=transitions,
        detail={
            "source": source,
            "instruction": protocol.get("instruction"),
            "n_events": len(events),
            "events": [e.get("event") for e in events],
        },
    )


def export_audit_file(path: str | Path, *, verify: bool = True) -> list[EpisodeRecord]:
    path = Path(path)
    if verify:
        ok, bad = AuditLog.verify(str(path))
        if not ok:
            raise ValueError(f"audit chain broken at line {bad}: {path}")
    runs = split_runs(iter_records(path))
    return [run_to_episode(run, run_index=i, source=str(path)) for i, run in enumerate(runs)]


def tag_rate_summary(episodes: list[EpisodeRecord]) -> dict[str, float]:
    n = max(len(episodes), 1)
    counts: dict[str, int] = {}
    success = 0
    for ep in episodes:
        counts[ep.tag.value] = counts.get(ep.tag.value, 0) + 1
        success += int(ep.success)
    out = {f"tag_rate/{k}": v / n for k, v in counts.items()}
    out["n_episodes"] = float(len(episodes))
    out["success_rate"] = success / n
    return out
