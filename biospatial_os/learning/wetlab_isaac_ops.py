"""Promotion gate for the Isaac wet-lab arm cell.

One configured command boots the cell, reads the reach report, and writes a
run into the local registry. The process exit code is ignored: Isaac's
SimulationApp can return 0 after a failed gate. Missing numbers fail closed.
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from .registry import LocalRegistry
from .types import Domain, GateSpec

# Same numbers the reach script enforces. Declared here so a report that
# omits a field cannot promote.
WETLAB_ISAAC_GATES: tuple[GateSpec, ...] = (
    GateSpec("floor", "min_z_m", ">=", -0.05),
    GateSpec("catalog", "n_bodies", ">=", 46),
    GateSpec("plate_drift", "plate_xy_drift_max_m", "<=", 0.02),
    GateSpec("pipette_reach", "pipette_gap_m", "<=", 0.02),
    GateSpec("plate0_reach", "well_plate_0_gap_m", "<=", 0.02),
    GateSpec("plate2_reach", "well_plate_2_gap_m", "<=", 0.02),
    GateSpec("tip_reach", "tip_gap_m", "<=", 0.02),
    GateSpec("loose_drift", "max_xy_drift_m", "<=", 0.02),
)

_GAP_KEYS = {
    "pipette_gap_m": "pipette",
    "well_plate_0_gap_m": "well_plate_0",
    "well_plate_2_gap_m": "well_plate_2",
    "tip_gap_m": "tip_p200_0",
}


def metrics_from_reach(report: dict[str, Any]) -> dict[str, float]:
    """Pull the declared metrics. Absent fields stay absent (fail closed)."""
    metrics: dict[str, float] = {}
    if "min_z_m" in report:
        metrics["min_z_m"] = float(report["min_z_m"])
    if "n_bodies" in report:
        metrics["n_bodies"] = float(report["n_bodies"])
    if "max_xy_drift_m" in report and report["max_xy_drift_m"] is not None:
        metrics["max_xy_drift_m"] = float(report["max_xy_drift_m"])
    drifts = report.get("plate_xy_drift_m")
    if isinstance(drifts, dict) and drifts:
        metrics["plate_xy_drift_max_m"] = max(float(v) for v in drifts.values())
    for metric, key in _GAP_KEYS.items():
        block = report.get(key)
        if isinstance(block, dict) and "gap_m" in block:
            metrics[metric] = float(block["gap_m"])
    return metrics


def evaluate_reach(report: dict[str, Any]) -> dict[str, Any]:
    metrics = metrics_from_reach(report)
    rows = []
    for gate in WETLAB_ISAAC_GATES:
        ok, value = gate.check(metrics)
        rows.append({
            "name": gate.name,
            "metric": gate.metric,
            "op": gate.op,
            "threshold": gate.threshold,
            "value": value,
            "pass": ok,
        })
    return {
        "domain": Domain.LAB.value,
        "promoted": all(row["pass"] for row in rows),
        "metrics": metrics,
        "gates": rows,
        "source_passed_flag": report.get("passed"),
    }


def register_reach(
    registry: LocalRegistry,
    evaluation: dict[str, Any],
    *,
    cycle_id: str,
    reach_uri: str,
) -> str:
    payload = {
        "cycle_id": cycle_id,
        "domain": Domain.LAB.value,
        "kind": "isaac_wetlab_reach",
        "promoted": bool(evaluation["promoted"]),
        "metrics": evaluation["metrics"],
        "gates": evaluation["gates"],
        "reach_report": reach_uri,
        "source_passed_flag": evaluation.get("source_passed_flag"),
    }
    ref = registry.save_run(Domain.LAB, payload, cycle_id=cycle_id)
    return ref.uri


def load_reach_report(path: str | Path) -> dict[str, Any]:
    with open(path, encoding="utf-8") as fh:
        report = json.load(fh)
    if not isinstance(report, dict):
        raise ValueError(f"reach report is not an object: {path}")
    return report
