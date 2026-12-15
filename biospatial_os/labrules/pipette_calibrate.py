"""Gravimetric / synthetic calibration for L2 technique bias coeffs.

Real ISO 8655 weight-method data replaces the stub in
``pipette_calibration.json``. Until then, ``fit_synthetic`` generates a
consistent coeff set from the current analytic model (self-consistency check).
"""
from __future__ import annotations

import json
import math
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np

from biospatial_os.labrules.pipette import (
    P200,
    ElectricPipetteState,
    Technique,
    TipState,
    WellState,
    aspirate,
    set_volume,
)

CAL_PATH = Path(__file__).with_name("pipette_calibration.json")


@dataclass(frozen=True)
class GravimetricPoint:
    """One balance reading: commanded µL vs delivered mass → volume."""

    volume_set_ul: float
    mass_g: float
    density_g_per_ml: float = 0.997  # water ~20°C
    immersion_m: float = 0.003
    angle_deg: float = 0.0
    speed_ul_s: float = 100.0
    prewet: bool = True

    @property
    def delivered_ul(self) -> float:
        # mass_g / (g/mL) → mL → µL
        return (self.mass_g / self.density_g_per_ml) * 1000.0

    @property
    def relative_error(self) -> float:
        return (self.delivered_ul - self.volume_set_ul) / self.volume_set_ul


def load_cal_file(path: Path | None = None) -> dict[str, Any]:
    p = path or CAL_PATH
    return json.loads(p.read_text(encoding="utf-8"))


def save_cal_file(data: dict[str, Any], path: Path | None = None) -> Path:
    p = path or CAL_PATH
    p.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
    return p


def protocol_template_p200() -> list[dict[str, Any]]:
    """Empty gravimetric worksheet (fill mass_g on the bench)."""
    rows = []
    for v in (200.0, 100.0, 50.0, 20.0):
        for condition, kw in (
            ("correct", {"immersion_m": 0.003, "speed_ul_s": 100.0, "prewet": True}),
            ("shallow", {"immersion_m": 0.0005, "speed_ul_s": 100.0, "prewet": True}),
            ("fast", {"immersion_m": 0.003, "speed_ul_s": 600.0, "prewet": True}),
        ):
            rows.append(
                {
                    "pipette": "p200",
                    "condition": condition,
                    "volume_set_ul": v,
                    "mass_g": None,
                    "density_g_per_ml": 0.997,
                    **kw,
                    "n_reps": 10,
                }
            )
    return rows


def protocol_template_p1000() -> list[dict[str, Any]]:
    """Empty gravimetric worksheet for P1000 (fill mass_g on the bench)."""
    rows = []
    for v in (1000.0, 500.0, 200.0, 100.0):
        for condition, kw in (
            ("correct", {"immersion_m": 0.003, "speed_ul_s": 200.0, "prewet": True}),
            ("shallow", {"immersion_m": 0.0005, "speed_ul_s": 200.0, "prewet": True}),
            ("fast", {"immersion_m": 0.003, "speed_ul_s": 800.0, "prewet": True}),
        ):
            rows.append(
                {
                    "pipette": "p1000",
                    "condition": condition,
                    "volume_set_ul": v,
                    "mass_g": None,
                    "density_g_per_ml": 0.997,
                    **kw,
                    "n_reps": 10,
                }
            )
    return rows


def protocol_template_p20() -> list[dict[str, Any]]:
    """Empty gravimetric worksheet for P20 (fill mass_g on the bench)."""
    rows = []
    for v in (20.0, 10.0, 5.0, 2.0):
        for condition, kw in (
            ("correct", {"immersion_m": 0.002, "speed_ul_s": 40.0, "prewet": True}),
            ("shallow", {"immersion_m": 0.0004, "speed_ul_s": 40.0, "prewet": True}),
            ("fast", {"immersion_m": 0.002, "speed_ul_s": 200.0, "prewet": True}),
        ):
            rows.append(
                {
                    "pipette": "p20",
                    "condition": condition,
                    "volume_set_ul": v,
                    "mass_g": None,
                    "density_g_per_ml": 0.997,
                    **kw,
                    "n_reps": 10,
                }
            )
    return rows


def fit_synthetic(
    *,
    pipette_key: str = "p200",
    seed: int = 0,
    n_per_condition: int = 5,
) -> dict[str, Any]:
    """Run the analytic aspirate model as a stand-in for balance readings.

    Returns updated coeffs (currently echoes stub + measured mean bias table)
    so CI can prove the calibration I/O path without a real balance.
    """
    rng = np.random.default_rng(seed)
    spec = P200
    points: list[dict[str, Any]] = []
    conditions = (
        ("correct", Technique(immersion_m=0.003, speed_ul_s=100.0, prewet=True)),
        ("shallow", Technique(immersion_m=0.0005, speed_ul_s=100.0, prewet=True)),
        ("fast", Technique(immersion_m=0.003, speed_ul_s=600.0, prewet=True)),
    )
    for cond_name, tech in conditions:
        errs = []
        for _ in range(n_per_condition):
            v = float(rng.choice([50.0, 100.0, 200.0]))
            st = ElectricPipetteState(spec=spec)
            st.tip = TipState(attached=True)
            set_volume(st, v)
            well = WellState("A1", volume_ul=2000.0, contents_id="water")
            rep = aspirate(st, well, technique=tech)
            # Synthetic "mass" from delivered volume.
            mass = (rep.transferred_ul / 1000.0) * 0.997
            pt = GravimetricPoint(
                volume_set_ul=v,
                mass_g=mass,
                immersion_m=tech.immersion_m,
                speed_ul_s=tech.speed_ul_s,
                prewet=tech.prewet,
            )
            errs.append(pt.relative_error)
            points.append(
                {
                    "condition": cond_name,
                    "volume_set_ul": v,
                    "mass_g": mass,
                    "delivered_ul": pt.delivered_ul,
                    "relative_error": pt.relative_error,
                }
            )
        # sanity: shallow/fast mean error below correct
        pass

    by_cond: dict[str, list[float]] = {}
    for p in points:
        by_cond.setdefault(p["condition"], []).append(p["relative_error"])
    summary = {
        k: {"mean_rel_err": float(np.mean(v)), "std": float(np.std(v)), "n": len(v)}
        for k, v in by_cond.items()
    }
    # Directional checks that match L2 gate.
    ok_dir = (
        summary["shallow"]["mean_rel_err"] < summary["correct"]["mean_rel_err"]
        and summary["fast"]["mean_rel_err"] < summary["correct"]["mean_rel_err"]
        and abs(summary["correct"]["mean_rel_err"]) <= spec.sys_err_rel * 2.0
    )
    data = load_cal_file()
    block = data.setdefault("pipettes", {}).setdefault(pipette_key, {})
    block["synthetic_fit"] = summary
    block["n_gravimetric"] = len(points)
    block["source"] = "synthetic_analytic_twin"
    return {
        "ok": ok_dir,
        "summary": summary,
        "n_points": len(points),
        "calibration": data,
        "points_sample": points[:6],
    }


def write_protocol_worksheet(path: Path | None = None) -> Path:
    out = path or (
        Path(__file__).resolve().parents[2]
        / "docs"
        / "benchmarks"
        / "2026-11-13"
        / "pipette_gravimetric_worksheet.json"
    )
    out.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "schema": "biospatial.pipette_gravimetric_worksheet.v0",
        "method": "ISO 8655 weight method (water)",
        "rows": protocol_template_p200()
        + protocol_template_p1000()
        + protocol_template_p20(),
    }
    out.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    return out
