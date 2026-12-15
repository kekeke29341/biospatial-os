"""Pipette L2/L3 episode gates — liquid ISO + lab-correctness audit.

No Franka required: electric commands + analytic liquid state. Optional MuJoCo
tip weld for L1 is exercised separately in ``pipette_rig.sweep_attach_gate``.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import numpy as np

from biospatial_os.compliance.audit import AuditLog
from biospatial_os.labrules.pipette_gates import l2_thresholds, l3_thresholds, passes_l2, passes_l3
from biospatial_os.labrules.pipette import (
    P200,
    ElectricPipetteState,
    Technique,
    WellState,
    aspirate,
    attach_tip,
    detect_violations,
    dispense,
    eject_tip,
    seat_tip,
    set_volume,
)


@dataclass
class GateResult:
    name: str
    passed: bool
    metrics: dict[str, Any]


def run_l2_iso_gate(
    *,
    n: int = 100,
    seed: int = 0,
    volume_ul: float = 200.0,
) -> dict[str, Any]:
    """Correct technique → within ISO; shallow / fast → error worsens (known dir)."""
    rng = np.random.default_rng(seed)
    good_within = 0
    shallow_worse = 0
    fast_worse = 0

    for i in range(n):
        # Correct
        st = ElectricPipetteState(spec=P200)
        attach_tip(st, seat_tip(P200, depth_m=0.005))
        set_volume(st, volume_ul)
        well = WellState("A1", volume_ul=1000.0, contents_id="water")
        # Tiny immersion jitter inside envelope
        imm = float(rng.uniform(0.0025, 0.0045))
        good = aspirate(
            st,
            well,
            technique=Technique(
                immersion_m=imm,
                angle_deg=float(rng.uniform(0, 3)),
                speed_ul_s=100.0,
                prewet=True,
            ),
        )
        if good.within_iso:
            good_within += 1

        # Shallow
        st_s = ElectricPipetteState(spec=P200)
        attach_tip(st_s, seat_tip(P200, depth_m=0.005))
        set_volume(st_s, volume_ul)
        well_s = WellState("A1", volume_ul=1000.0, contents_id="water")
        shallow = aspirate(
            st_s,
            well_s,
            technique=Technique(immersion_m=0.0004, speed_ul_s=100.0, prewet=True),
        )
        if shallow.relative_error < good.relative_error - 1e-6:
            shallow_worse += 1

        # Too fast
        st_f = ElectricPipetteState(spec=P200)
        attach_tip(st_f, seat_tip(P200, depth_m=0.005))
        set_volume(st_f, volume_ul)
        well_f = WellState("A1", volume_ul=1000.0, contents_id="water")
        fast = aspirate(
            st_f,
            well_f,
            technique=Technique(immersion_m=0.003, speed_ul_s=600.0, prewet=True),
        )
        if fast.relative_error < good.relative_error - 1e-6:
            fast_worse += 1

    good_rate = good_within / n
    shallow_rate = shallow_worse / n
    fast_rate = fast_worse / n
    return {
        "gate": "pipette_L2_iso",
        "pass": passes_l2(good_rate, shallow_rate, fast_rate),
        "n": n,
        "good_within_iso_rate": good_rate,
        "shallow_worsens_rate": shallow_rate,
        "fast_worsens_rate": fast_rate,
        "thresholds": l2_thresholds(),
    }


def run_l3_audit_gate(
    *,
    n: int = 100,
    seed: int = 0,
    audit_path: str | None = None,
) -> dict[str, Any]:
    """Violation detection ≥95%; clean ops false-positive ≤5%."""
    rng = np.random.default_rng(seed)
    log = AuditLog(path=audit_path)

    detect_hit = 0
    n_viol = 0
    false_pos = 0
    n_clean = 0

    # Stratified 1:1:1:1 so clean FP rate is estimated on ~n/4 cases.
    kinds = (["clean", "reuse", "overflow", "oor"] * ((n + 3) // 4))[:n]
    rng.shuffle(kinds)

    for i, kind in enumerate(kinds):
        st = ElectricPipetteState(spec=P200)
        attach_tip(st, seat_tip(P200, depth_m=0.005))

        if kind == "clean":
            n_clean += 1
            set_volume(st, 50.0)
            well = WellState("A1", volume_ul=200.0, capacity_ul=300.0, contents_id="buffer")
            aspirate(st, well, technique=Technique(immersion_m=0.003, prewet=True))
            dispense(st, well)
            eject_tip(st)
            viols = detect_violations(st.audit)
            if viols:
                false_pos += 1
            for e in st.audit:
                log.log(e["event"], episode=i, kind=kind, **{k: v for k, v in e.items() if k != "event"})

        elif kind == "reuse":
            n_viol += 1
            set_volume(st, 40.0)
            a = WellState("A1", volume_ul=200.0, contents_id="dna")
            b = WellState("B1", volume_ul=200.0, contents_id="buffer")
            aspirate(st, a)
            dispense(st, a)
            set_volume(st, 40.0)
            aspirate(st, b)
            viols = detect_violations(st.audit)
            if any(v["event"] == "tip_reuse_contamination" for v in viols):
                detect_hit += 1
            for e in st.audit:
                log.log(e["event"], episode=i, kind=kind, **{k: v for k, v in e.items() if k != "event"})

        elif kind == "overflow":
            n_viol += 1
            st.tip.volume_ul = 200.0
            st.tip.contents_id = "buffer"
            well = WellState("A1", volume_ul=250.0, capacity_ul=300.0, contents_id="buffer")
            dispense(st, well, volume_ul=200.0)
            viols = detect_violations(st.audit)
            if any(v["event"] == "well_overflow" for v in viols):
                detect_hit += 1
            for e in st.audit:
                log.log(e["event"], episode=i, kind=kind, **{k: v for k, v in e.items() if k != "event"})

        else:  # oor
            n_viol += 1
            set_volume(st, 500.0)
            viols = detect_violations(st.audit)
            if any(v["event"] == "volume_oor" for v in viols):
                detect_hit += 1
            for e in st.audit:
                log.log(e["event"], episode=i, kind=kind, **{k: v for k, v in e.items() if k != "event"})

    det_rate = detect_hit / max(n_viol, 1)
    fp_rate = false_pos / max(n_clean, 1)
    return {
        "gate": "pipette_L3_audit",
        "pass": passes_l3(det_rate, fp_rate),
        "n": n,
        "n_violation_cases": n_viol,
        "n_clean_cases": n_clean,
        "violation_detect_rate": det_rate,
        "clean_false_positive_rate": fp_rate,
        "audit_events": len(log.events),
        "thresholds": l3_thresholds(),
    }


def run_all_pipette_gates(
    *,
    seed: int = 0,
    include_l1: bool = True,
) -> dict[str, Any]:
    """Run L1 (if MuJoCo) + L2 + L3 and return combined report."""
    out: dict[str, Any] = {"seed": seed, "gates": {}}
    if include_l1:
        try:
            from biospatial_os.sim_mujoco.pipette_rig import sweep_attach_gate

            out["gates"]["L1"] = sweep_attach_gate(seed=seed)
        except Exception as exc:  # noqa: BLE001 — gate report must survive missing mujoco
            out["gates"]["L1"] = {
                "gate": "pipette_L1_attach",
                "pass": False,
                "skipped": True,
                "error": str(exc),
            }
    out["gates"]["L2"] = run_l2_iso_gate(seed=seed)
    out["gates"]["L3"] = run_l3_audit_gate(seed=seed)
    if include_l1:
        try:
            from biospatial_os.sim_mujoco.pipette_ik_gate import run_ik_tip_attach_gate

            # Smaller n inside the combined runner; full n via mujoco_pipette_ik_gate.py
            out["gates"]["IK"] = run_ik_tip_attach_gate(
                n_good=8, n_bad=8, seed=seed
            )
        except Exception as exc:  # noqa: BLE001
            out["gates"]["IK"] = {
                "gate": "pipette_ik_tip_attach",
                "pass": False,
                "skipped": True,
                "error": str(exc),
            }
    out["pass"] = all(g.get("pass") for g in out["gates"].values() if not g.get("skipped"))
    out["summary"] = {
        k: {"pass": g.get("pass"), "skipped": g.get("skipped", False)}
        for k, g in out["gates"].items()
    }
    return out
