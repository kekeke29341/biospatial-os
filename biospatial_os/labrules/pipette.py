"""Air-displacement micropipette rules — mechanism seating + liquid adjudication.

MuJoCo owns the rigid tip cone / plunger / ejector. This module owns the
instrument outcome the product actually sells: correct µL into the correct
well without contamination. Same split as ``rotor.py`` (physics mechanism +
analytic verdict).

Electric-pipette premise: volume and aspirate/dispense/blowout/eject are
commands. The robot only positions the shaft; it does not press a plunger.

ISO 8655-2 style tolerances (indicative single-channel, water, correct technique)
are used as the *good-technique* gate. Broken technique must move error in the
known direction (under-aspirate when immersion is shallow, etc.).
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Any

import numpy as np


@dataclass(frozen=True)
class PipetteSpec:
    """One single-channel air-displacement pipette (P20 / P200 / P1000 family)."""

    key: str
    label: str
    vmin_ul: float
    vmax_ul: float
    # Nominal (full-scale) ISO 8655-ish systematic / random relative limits.
    sys_err_rel: float = 0.008  # ±0.8% at nominal
    rand_cv: float = 0.0025  # 0.25% CV
    # Tip press-fit seating (cone insertion).
    tip_min_depth_m: float = 0.004
    tip_max_angle_deg: float = 5.0
    tip_max_lateral_m: float = 0.002
    # Technique envelope for "correct" aspiration.
    immerse_min_m: float = 0.002
    immerse_max_m: float = 0.006
    angle_max_deg: float = 10.0
    aspirate_speed_max_ul_s: float = 200.0
    tip_capacity_ul: float | None = None
    # Plunger travel: first-stop stroke at full scale (m); blowout extra (m).
    first_stop_stroke_m: float = 0.008
    blowout_extra_m: float = 0.004

    def __post_init__(self) -> None:
        if self.tip_capacity_ul is None:
            object.__setattr__(self, "tip_capacity_ul", self.vmax_ul * 1.1)

    def in_range(self, volume_ul: float) -> bool:
        return self.vmin_ul <= volume_ul <= self.vmax_ul

    def stroke_m(self, volume_ul: float) -> float:
        """First-stop plunger travel for a dialed volume (linear air-displacement)."""
        v = float(np.clip(volume_ul, 0.0, self.vmax_ul))
        return self.first_stop_stroke_m * (v / self.vmax_ul)

    def blowout_stroke_m(self, volume_ul: float) -> float:
        return self.stroke_m(volume_ul) + self.blowout_extra_m


P20 = PipetteSpec(
    key="p20",
    label="P20 air-displacement",
    vmin_ul=2.0,
    vmax_ul=20.0,
    sys_err_rel=0.010,
    rand_cv=0.005,
    tip_capacity_ul=25.0,
    aspirate_speed_max_ul_s=40.0,
)

P200 = PipetteSpec(
    key="p200",
    label="P200 air-displacement",
    vmin_ul=20.0,
    vmax_ul=200.0,
    sys_err_rel=0.008,
    rand_cv=0.0025,
    tip_capacity_ul=220.0,
    aspirate_speed_max_ul_s=200.0,
)

P1000 = PipetteSpec(
    key="p1000",
    label="P1000 air-displacement",
    vmin_ul=100.0,
    vmax_ul=1000.0,
    sys_err_rel=0.008,
    rand_cv=0.0025,
    tip_capacity_ul=1100.0,
    aspirate_speed_max_ul_s=500.0,
)

PIPETTE_SPECS: dict[str, PipetteSpec] = {
    P20.key: P20,
    P200.key: P200,
    P1000.key: P1000,
}


def load_calibration(path: str | None = None) -> dict[str, Any]:
    """Load optional gravimetric / literature coeffs (stub JSON by default)."""
    import json
    from pathlib import Path

    p = Path(path) if path else Path(__file__).with_name("pipette_calibration.json")
    if not p.is_file():
        return {}
    return json.loads(p.read_text(encoding="utf-8"))


def calibration_gain(pipette_key: str, name: str, default: float) -> float:
    """Look up one relative-bias gain from the calibration stub."""
    data = load_calibration()
    block = (data.get("pipettes") or {}).get(pipette_key) or {}
    val = block.get(name)
    return float(val) if val is not None else float(default)


@dataclass(frozen=True)
class TipSeatReport:
    seated: bool
    depth_m: float
    angle_deg: float
    lateral_m: float
    reason: str = ""

    @property
    def outcome(self) -> str:
        return "seated" if self.seated else (self.reason or "miss")


def seat_tip(
    spec: PipetteSpec,
    *,
    depth_m: float,
    angle_deg: float = 0.0,
    lateral_m: float = 0.0,
) -> TipSeatReport:
    """Press-fit tip onto the cone: depth + angle + lateral gates (not friction).

    Depth below ``tip_min_depth_m``, tilt beyond ``tip_max_angle_deg``, or
    lateral miss beyond ``tip_max_lateral_m`` → not seated (leak / fall-off).
    """
    depth = float(depth_m)
    ang = abs(float(angle_deg))
    lat = abs(float(lateral_m))
    # Fail closed: NaN compares False against every limit below and would
    # otherwise fall through to "seated".
    if not all(math.isfinite(x) for x in (depth, ang, lat)):
        return TipSeatReport(False, depth, ang, lat, "invalid_input")
    if lat > spec.tip_max_lateral_m:
        return TipSeatReport(False, depth, ang, lat, "lateral_miss")
    if ang > spec.tip_max_angle_deg:
        return TipSeatReport(False, depth, ang, lat, "tilted")
    if depth < spec.tip_min_depth_m:
        return TipSeatReport(False, depth, ang, lat, "shallow")
    return TipSeatReport(True, depth, ang, lat, "ok")


@dataclass(frozen=True)
class Technique:
    """Aspiration / dispense technique knobs that drive the error model."""

    immersion_m: float = 0.003
    angle_deg: float = 0.0
    speed_ul_s: float = 100.0
    prewet: bool = True
    viscosity_cp: float = 1.0  # water ≈ 1
    # Reverse mode: aspirate extra air+liquid, dispense only the set volume.
    reverse: bool = False
    reverse_overage_ul: float = 0.0  # extra aspirated beyond set (default 0 → 10%)
    # Touch-off against well wall after dispense reduces residual cling.
    touch_off: bool = False


@dataclass
class WellState:
    well_id: str
    volume_ul: float = 0.0
    capacity_ul: float = 300.0
    contents_id: str = "empty"

    def clone(self) -> WellState:
        return WellState(
            self.well_id, self.volume_ul, self.capacity_ul, self.contents_id
        )


@dataclass
class TipState:
    attached: bool = False
    volume_ul: float = 0.0
    uses: int = 0
    last_well_id: str | None = None
    contaminated: bool = False
    contents_id: str = "empty"

    def clone(self) -> TipState:
        return TipState(
            self.attached,
            self.volume_ul,
            self.uses,
            self.last_well_id,
            self.contaminated,
            self.contents_id,
        )


@dataclass
class ElectricPipetteState:
    """Commanded electric pipette + tip liquid state (L2)."""

    spec: PipetteSpec
    volume_set_ul: float = 0.0
    tip: TipState = field(default_factory=TipState)
    plunger_frac: float = 0.0  # 0 = top, 1 = first stop, >1 toward blowout
    audit: list[dict[str, Any]] = field(default_factory=list)

    def log(self, event: str, **fields: Any) -> dict[str, Any]:
        rec = {"event": event, **fields}
        self.audit.append(rec)
        return rec


@dataclass(frozen=True)
class TransferReport:
    ok: bool
    requested_ul: float
    transferred_ul: float
    relative_error: float
    within_iso: bool
    violations: tuple[str, ...] = ()
    tip_volume_ul: float = 0.0
    well_volume_ul: float = 0.0

    @property
    def valid(self) -> bool:
        return self.ok and not self.violations


def _air_cushion_bias(spec: PipetteSpec, volume_ul: float, tech: Technique) -> float:
    """Air between piston and meniscus: stroke ≠ delivered volume.

    At correct technique the residual is a small systematic (inside ISO).
    Fast plunger motion expands the cushion error (under-delivery).
    """
    # Base cushion ~0.15% of nominal at full scale, slightly larger at low frac.
    frac = max(volume_ul / spec.vmax_ul, 0.1)
    cushion0 = calibration_gain(spec.key, "air_cushion_base", -0.0015)
    base = cushion0 / math.sqrt(frac)
    if tech.speed_ul_s > spec.aspirate_speed_max_ul_s:
        over = tech.speed_ul_s / spec.aspirate_speed_max_ul_s - 1.0
        base -= 0.005 * min(over, 3.0)
    return base


def _technique_bias(spec: PipetteSpec, tech: Technique, volume_ul: float = 0.0) -> float:
    """Signed relative bias from broken technique (negative → under-aspirate).

    Correct technique → near-zero mean bias (systematic within ISO band comes
    from the instrument floor + air cushion, not from these knobs).
    """
    bias = _air_cushion_bias(spec, volume_ul or spec.vmax_ul, tech)
    shallow_g = calibration_gain(spec.key, "shallow_immersion_gain", -0.04)
    tilt_g = calibration_gain(spec.key, "tilt_gain_per_deg", -0.002)
    speed_g = calibration_gain(spec.key, "speed_over_gain", -0.015)
    noprewet = calibration_gain(spec.key, "no_prewet", -0.005)
    visc_g = calibration_gain(spec.key, "viscosity_log10_gain", -0.01)

    # Shallow immersion → air drawn → under-aspirate.
    if tech.immersion_m < spec.immerse_min_m:
        short = (spec.immerse_min_m - tech.immersion_m) / spec.immerse_min_m
        bias += shallow_g * short
    elif tech.immersion_m > spec.immerse_max_m:
        # Deep immersion can over-aspirate slightly (extra wetting / hydrostatic).
        deep = (tech.immersion_m - spec.immerse_max_m) / spec.immerse_max_m
        bias += 0.01 * min(deep, 2.0)

    ang = abs(tech.angle_deg)
    if ang > spec.angle_max_deg:
        bias += tilt_g * (ang - spec.angle_max_deg)

    if tech.speed_ul_s > spec.aspirate_speed_max_ul_s:
        over = tech.speed_ul_s / spec.aspirate_speed_max_ul_s - 1.0
        bias += speed_g * min(over, 3.0)

    if not tech.prewet:
        bias += noprewet

    # Viscosity: aqueous model; higher viscosity → under-aspirate at same stroke.
    if tech.viscosity_cp > 1.0:
        bias += visc_g * math.log10(tech.viscosity_cp)

    return bias


def _iso_limit_rel(spec: PipetteSpec, volume_ul: float) -> float:
    """Widen relative systematic limit slightly at low fraction of nominal."""
    frac = max(volume_ul / spec.vmax_ul, 0.1)
    # Low-end ISO limits are looser; scale ~1/sqrt(frac).
    return spec.sys_err_rel / math.sqrt(frac)


def set_volume(state: ElectricPipetteState, volume_ul: float) -> TransferReport:
    """Dial / command the set volume. Out-of-range is refused and audited."""
    v = float(volume_ul)
    if not state.spec.in_range(v):
        state.log(
            "volume_oor",
            requested_ul=v,
            vmin_ul=state.spec.vmin_ul,
            vmax_ul=state.spec.vmax_ul,
        )
        return TransferReport(
            ok=False,
            requested_ul=v,
            transferred_ul=0.0,
            relative_error=0.0,
            within_iso=False,
            violations=("volume_oor",),
            tip_volume_ul=state.tip.volume_ul,
        )
    state.volume_set_ul = v
    state.log("volume_set", volume_ul=v)
    return TransferReport(
        ok=True,
        requested_ul=v,
        transferred_ul=0.0,
        relative_error=0.0,
        within_iso=True,
        tip_volume_ul=state.tip.volume_ul,
    )


def aspirate(
    state: ElectricPipetteState,
    well: WellState,
    *,
    volume_ul: float | None = None,
    technique: Technique | None = None,
) -> TransferReport:
    """Aspirate from a well into the attached tip (analytic liquid state)."""
    tech = technique or Technique()
    req = float(volume_ul if volume_ul is not None else state.volume_set_ul)
    viol: list[str] = []

    if not state.tip.attached:
        viol.append("no_tip")
        state.log("aspirate_reject", reason="no_tip", requested_ul=req)
        return TransferReport(False, req, 0.0, 0.0, False, tuple(viol))

    # Residual liquid when drawing from a *different* well → carryover risk.
    # Same-well re-aspirate (mix / prewet) is intentional and not flagged.
    if (
        state.tip.volume_ul > 0.05
        and state.tip.last_well_id is not None
        and state.tip.last_well_id != well.well_id
    ):
        viol.append("tip_carryover")
        state.tip.contaminated = True
        state.log(
            "tip_carryover",
            residual_ul=state.tip.volume_ul,
            from_well=state.tip.last_well_id,
            to_well=well.well_id,
            requested_ul=req,
        )

    if not state.spec.in_range(req):
        viol.append("volume_oor")
        state.log("volume_oor", requested_ul=req, phase="aspirate")
        return TransferReport(
            False, req, 0.0, 0.0, False, tuple(viol), tip_volume_ul=state.tip.volume_ul,
            well_volume_ul=well.volume_ul,
        )

    # Tip reuse across wells → contamination flag (still transfers, but audited).
    if (
        state.tip.uses > 0
        and state.tip.last_well_id is not None
        and state.tip.last_well_id != well.well_id
    ):
        state.tip.contaminated = True
        viol.append("tip_reuse_contamination")
        state.log(
            "tip_reuse_contamination",
            from_well=state.tip.last_well_id,
            to_well=well.well_id,
        )

    aspire_target = req
    if tech.reverse:
        over = tech.reverse_overage_ul if tech.reverse_overage_ul > 0 else 0.1 * req
        aspire_target = req + over

    bias = _technique_bias(state.spec, tech, req)
    # Instrument floor systematic (small, within ISO when technique is correct).
    # Reverse pipetting reduces air-cushion under-delivery for viscous liquids.
    floor = 0.002 * (1.0 if tech.prewet else 1.5)
    if tech.reverse:
        bias *= 0.5
        floor *= 0.5
    rel = bias + floor
    transferred = max(0.0, aspire_target * (1.0 + rel))

    # Cannot take more than well has or tip can hold.
    room = max(0.0, float(state.spec.tip_capacity_ul) - state.tip.volume_ul)
    transferred = min(transferred, well.volume_ul, room)
    if transferred + 1e-9 < req * (1.0 + rel) and well.volume_ul < req:
        viol.append("well_empty")

    well.volume_ul = max(0.0, well.volume_ul - transferred)
    state.tip.volume_ul += transferred
    if well.contents_id != "empty":
        if state.tip.contents_id in ("empty", well.contents_id):
            state.tip.contents_id = well.contents_id
        else:
            state.tip.contaminated = True
            if "tip_reuse_contamination" not in viol:
                viol.append("cross_contamination")
                state.log(
                    "cross_contamination",
                    tip_contents=state.tip.contents_id,
                    well_contents=well.contents_id,
                )

    state.tip.uses += 1
    state.tip.last_well_id = well.well_id
    # After aspirate, plunger returns to top (air cushion holds the column).
    state.plunger_frac = 0.0

    # Reverse mode intentionally over-aspirates; score error vs the stroke target.
    compare_to = aspire_target if tech.reverse else req
    rel_err = (transferred - compare_to) / compare_to if compare_to > 0 else 0.0
    lim = _iso_limit_rel(state.spec, req)
    within = abs(rel_err) <= lim and not any(
        v in viol for v in ("no_tip", "volume_oor")
    )
    # Good technique should land inside ISO; mark ok unless hard rejects.
    hard = {"no_tip", "volume_oor"}
    ok = not (hard & set(viol))
    state.log(
        "aspirate",
        requested_ul=req,
        transferred_ul=transferred,
        relative_error=rel_err,
        within_iso=within,
        violations=list(viol),
        immersion_m=tech.immersion_m,
        angle_deg=tech.angle_deg,
        speed_ul_s=tech.speed_ul_s,
    )
    return TransferReport(
        ok=ok,
        requested_ul=req,
        transferred_ul=transferred,
        relative_error=rel_err,
        within_iso=within,
        violations=tuple(viol),
        tip_volume_ul=state.tip.volume_ul,
        well_volume_ul=well.volume_ul,
    )


def dispense(
    state: ElectricPipetteState,
    well: WellState,
    *,
    volume_ul: float | None = None,
    technique: Technique | None = None,
    blowout: bool = False,
) -> TransferReport:
    """Dispense tip liquid into a well. Optional blowout (second stop)."""
    tech = technique or Technique(speed_ul_s=150.0)
    req = float(
        volume_ul
        if volume_ul is not None
        else (state.tip.volume_ul if blowout else state.volume_set_ul)
    )
    viol: list[str] = []

    if not state.tip.attached:
        viol.append("no_tip")
        state.log("dispense_reject", reason="no_tip", requested_ul=req)
        return TransferReport(False, req, 0.0, 0.0, False, tuple(viol))

    if not math.isfinite(req) or req < 0.0:
        viol.append("volume_oor")
        state.log("volume_oor", requested_ul=req, phase="dispense")
        return TransferReport(False, req, 0.0, 0.0, False, tuple(viol),
                              tip_volume_ul=state.tip.volume_ul,
                              well_volume_ul=well.volume_ul)

    if state.tip.contaminated and state.tip.last_well_id not in (None, well.well_id):
        viol.append("tip_reuse_contamination")
        state.log(
            "tip_reuse_contamination",
            phase="dispense",
            from_well=state.tip.last_well_id,
            to_well=well.well_id,
        )

    available = state.tip.volume_ul
    # Blowout pushes residual; otherwise dispense up to set / requested.
    target = available if blowout else min(req, available)
    bias = _technique_bias(state.spec, tech, req if req > 0 else target)
    # Dispense bias is milder; fast dispense can leave droplets (under-dispense).
    if tech.speed_ul_s > state.spec.aspirate_speed_max_ul_s:
        bias -= 0.01
    transferred = max(0.0, target * (1.0 + bias))
    transferred = min(transferred, available)

    new_well = well.volume_ul + transferred
    if new_well > well.capacity_ul + 1e-9:
        overflow = new_well - well.capacity_ul
        viol.append("well_overflow")
        state.log(
            "well_overflow",
            well_id=well.well_id,
            capacity_ul=well.capacity_ul,
            attempted_ul=new_well,
            overflow_ul=overflow,
        )
        # Still add liquid but clamp visual/state to capacity + mark violation.
        well.volume_ul = well.capacity_ul
    else:
        well.volume_ul = new_well

    # Waste wells accept any tip contents (intentional discard path).
    if well.contents_id == "waste":
        pass
    elif state.tip.contents_id not in ("empty",) and well.contents_id not in (
        "empty",
        state.tip.contents_id,
    ):
        viol.append("cross_contamination")
        state.log(
            "cross_contamination",
            tip_contents=state.tip.contents_id,
            well_contents=well.contents_id,
        )
    elif well.contents_id == "empty" and state.tip.contents_id != "empty":
        well.contents_id = state.tip.contents_id

    state.tip.volume_ul = max(0.0, state.tip.volume_ul - transferred)
    if blowout:
        # Residual cling ~0.2% of set volume unless already empty.
        cling = 0.0 if state.tip.volume_ul < 1e-6 else min(state.tip.volume_ul, 0.002 * max(req, 1.0))
        if tech.touch_off:
            cling *= 0.25
        # Touch-off moves cling into the well.
        if cling > 0 and tech.touch_off and well.volume_ul + cling <= well.capacity_ul:
            well.volume_ul += cling
            transferred += cling
            cling = 0.0
        state.tip.volume_ul = cling
        state.plunger_frac = 1.2
    else:
        state.plunger_frac = 1.0
        if tech.touch_off and state.tip.volume_ul > 0:
            # Knock a fraction of residual into the well.
            knock = min(state.tip.volume_ul, 0.001 * max(req, 1.0))
            if well.volume_ul + knock <= well.capacity_ul:
                well.volume_ul += knock
                transferred += knock
                state.tip.volume_ul -= knock

    state.tip.last_well_id = well.well_id
    denom = req if req > 0 else 1.0
    rel_err = (transferred - min(req, available + transferred)) / denom
    # For dispense, compare delivered vs intended target.
    intended = min(req, available) if not blowout else available
    rel_err = (transferred - intended) / intended if intended > 0 else 0.0
    lim = _iso_limit_rel(state.spec, max(intended, state.spec.vmin_ul))
    within = abs(rel_err) <= lim
    hard = {"no_tip"}
    ok = not (hard & set(viol))
    state.log(
        "dispense",
        requested_ul=req,
        transferred_ul=transferred,
        relative_error=rel_err,
        within_iso=within,
        blowout=blowout,
        violations=list(viol),
    )
    return TransferReport(
        ok=ok,
        requested_ul=req,
        transferred_ul=transferred,
        relative_error=rel_err,
        within_iso=within,
        violations=tuple(viol),
        tip_volume_ul=state.tip.volume_ul,
        well_volume_ul=well.volume_ul,
    )


def blowout(
    state: ElectricPipetteState,
    well: WellState,
    *,
    technique: Technique | None = None,
) -> TransferReport:
    return dispense(state, well, technique=technique, blowout=True)


def eject_tip(state: ElectricPipetteState) -> dict[str, Any]:
    """Eject tip; liquid in tip is discarded (waste). Contaminated tips stay flagged."""
    if not state.tip.attached:
        rec = state.log("eject_reject", reason="no_tip")
        return {**rec, "ok": False}
    discarded = state.tip.volume_ul
    contaminated = state.tip.contaminated
    state.tip = TipState()
    state.plunger_frac = 0.0
    rec = state.log(
        "eject",
        discarded_ul=discarded,
        was_contaminated=contaminated,
    )
    return {**rec, "ok": True}


def tip_tilt_leak(
    state: ElectricPipetteState,
    *,
    tip_angle_deg: float,
    leak_angle_deg: float = 45.0,
) -> dict[str, Any]:
    """If a filled tip is tilted past ``leak_angle_deg``, liquid is lost (spill)."""
    if not state.tip.attached or state.tip.volume_ul <= 0.0:
        return {"leaked": False, "lost_ul": 0.0}
    if abs(tip_angle_deg) < leak_angle_deg:
        return {"leaked": False, "lost_ul": 0.0}
    lost = state.tip.volume_ul
    state.tip.volume_ul = 0.0
    state.tip.contents_id = "empty"
    rec = state.log(
        "tip_tilt_leak",
        tip_angle_deg=float(tip_angle_deg),
        lost_ul=lost,
    )
    return {**rec, "leaked": True, "lost_ul": lost}


# Color-coded tip racks commonly paired with P20/P200/P1000.
TIP_COMPAT: dict[str, frozenset[str]] = {
    "p20": frozenset({"yellow", "clear_10", "clear_20"}),
    "p200": frozenset({"yellow", "clear_200"}),
    "p1000": frozenset({"blue", "clear_1000"}),
}


def check_tip_compat(
    state: ElectricPipetteState,
    tip_kind: str,
) -> dict[str, Any]:
    """Refuse / audit a tip whose rack color does not match the pipette family."""
    allowed = TIP_COMPAT.get(state.spec.key, frozenset())
    # Fail closed: a pipette with no compatibility entry accepts no tip.
    ok = tip_kind in allowed
    if ok:
        rec = state.log("tip_compat_ok", tip_kind=tip_kind, pipette=state.spec.key)
        return {**rec, "ok": True}
    rec = state.log(
        "tip_mismatch",
        tip_kind=tip_kind,
        pipette=state.spec.key,
        allowed=sorted(allowed),
    )
    return {**rec, "ok": False}


def attach_tip(state: ElectricPipetteState, seat: TipSeatReport) -> dict[str, Any]:
    """Apply a seating verdict to pipette tip state."""
    if state.tip.attached:
        rec = state.log("attach_reject", reason="tip_already_on")
        return {**rec, "ok": False, "seated": True}
    if not seat.seated:
        rec = state.log(
            "attach_fail",
            reason=seat.reason,
            depth_m=seat.depth_m,
            angle_deg=seat.angle_deg,
            lateral_m=seat.lateral_m,
        )
        return {**rec, "ok": False, "seated": False}
    state.tip = TipState(attached=True)
    rec = state.log(
        "attach_ok",
        depth_m=seat.depth_m,
        angle_deg=seat.angle_deg,
        lateral_m=seat.lateral_m,
    )
    return {**rec, "ok": True, "seated": True}


def detect_violations(
    events: list[dict[str, Any]],
    *,
    kinds: frozenset[str] | None = None,
) -> list[dict[str, Any]]:
    """Filter audit events that are lab-correctness violations."""
    default = frozenset(
        {
            "volume_oor",
            "tip_reuse_contamination",
            "cross_contamination",
            "well_overflow",
            "attach_fail",
            "no_tip",
            "tip_tilt_leak",
            "tip_mismatch",
            "tip_carryover",
        }
    )
    want = kinds or default
    out: list[dict[str, Any]] = []
    for e in events:
        ev = e.get("event", "")
        if ev in want:
            out.append(e)
            continue
        viol = e.get("violations") or []
        if any(v in want for v in viol):
            out.append(e)
    return out
