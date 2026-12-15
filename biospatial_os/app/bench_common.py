"""Benchmark definitions shared by every backend (simulator-free)."""
from __future__ import annotations

import json
import os

DEFAULT_TASK = "Pick up the 96-well plate and place it into the centrifuge"

# Benchmarkable tasks, keyed by the payload's labware key.
TASKS: dict[str, str] = {
    "well_plate": DEFAULT_TASK,
    "tube_rack": "Pick up the PCR tube rack and place it into the centrifuge",
}

# Ablation axes map to the pipeline's real switches (see benchmark.py docs).
VARIANTS: dict[str, dict[str, bool]] = {
    "baseline":    {"park": False, "icp": False, "upright": False},
    "park":        {"park": True,  "icp": False, "upright": False},
    "park_anchor": {"park": True,  "icp": False, "upright": True},
    "full":        {"park": True,  "icp": True,  "upright": True},
}


def done_keys(path: str) -> set[tuple]:
    """Episode keys already recorded in a results file (for resumable sweeps)."""
    done = set()
    if os.path.exists(path):
        with open(path, encoding="utf-8") as fh:
            for line in fh:
                try:
                    r = json.loads(line)
                    done.add((r["variant"], r["noise_std_mm"], r["dropout"],
                              r["seed"], r.get("task_key", "well_plate"),
                              r.get("max_retries", 2)))
                except (json.JSONDecodeError, KeyError):
                    continue
    return done
