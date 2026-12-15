"""CL2.2: auto-tag vs curated gold-label agreement (L5 gate skeleton).

Gold labels are a JSON list::

    [{"episode_id": "...", "tag": "retry_recovered", "note": "first grasp miss"}]

Agreement = exact tag match rate. Gate CL2.2: ≥ 0.80 on the curated set.
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from .types import EpisodeRecord, FailureTag


def load_gold(path: str | Path) -> dict[str, str]:
    rows = json.loads(Path(path).read_text(encoding="utf-8"))
    out: dict[str, str] = {}
    for row in rows:
        out[str(row["episode_id"])] = str(row["tag"])
    return out


def agreement_report(
    episodes: list[EpisodeRecord], gold: dict[str, str],
) -> dict[str, Any]:
    matched = 0
    missing = []
    mismatches = []
    for ep in episodes:
        if ep.episode_id not in gold:
            missing.append(ep.episode_id)
            continue
        want = gold[ep.episode_id]
        got = ep.tag.value if isinstance(ep.tag, FailureTag) else str(ep.tag)
        if got == want:
            matched += 1
        else:
            mismatches.append({
                "episode_id": ep.episode_id, "gold": want, "auto": got,
            })
    n = len(gold)
    # Only score episodes present in gold.
    scored = n - len([e for e in missing if e in gold])
    # missing here means episode exported but not in gold — ignore for rate.
    present = [ep for ep in episodes if ep.episode_id in gold]
    n_present = len(present)
    rate = matched / max(n_present, 1)
    return {
        "n_gold": n,
        "n_scored": n_present,
        "n_match": matched,
        "agreement": rate,
        "gate_CL2_2": rate >= 0.80,
        "mismatches": mismatches,
        "missing_from_export": [gid for gid in gold if gid not in {e.episode_id for e in episodes}],
    }
