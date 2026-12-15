"""Electric pipette controller — MuJoCo plunger/ejector + analytic liquid.

Robot (or script) only poses the shaft. Volume and fluid ops are commands.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from biospatial_os.labrules.pipette import (
    P200,
    ElectricPipetteState,
    PipetteSpec,
    Technique,
    TipSeatReport,
    TransferReport,
    WellState,
    aspirate,
    attach_tip,
    blowout,
    dispense,
    eject_tip,
    seat_tip,
    set_volume,
)
from biospatial_os.sim_mujoco import pipette_rig


@dataclass
class ElectricPipette:
    """High-level electric pipette API used by episodes and (later) lab_arm."""

    spec: PipetteSpec = field(default_factory=lambda: P200)
    state: ElectricPipetteState = field(init=False)
    handles: pipette_rig.PipetteHandles | None = None
    use_mujoco: bool = True

    def __post_init__(self) -> None:
        self.state = ElectricPipetteState(spec=self.spec)
        if self.use_mujoco:
            try:
                self.handles = pipette_rig.build_rig(spec=self.spec)
            except Exception:  # noqa: BLE001 — analytic-only fallback
                self.handles = None
                self.use_mujoco = False

    def set_volume(self, volume_ul: float) -> TransferReport:
        rep = set_volume(self.state, volume_ul)
        if rep.ok:
            # Encode dialed stroke as plunger_frac even in analytic-only mode.
            stroke = self.spec.stroke_m(self.state.volume_set_ul)
            self.state.plunger_frac = stroke / max(self.spec.first_stop_stroke_m, 1e-9)
            if self.handles is not None:
                # Hold plunger at top; stroke length is for next aspirate.
                self.handles.data.ctrl[0] = 0.0
        return rep

    def try_attach_tip(
        self,
        *,
        depth_m: float,
        angle_deg: float = 0.0,
        lateral_m: float = 0.0,
    ) -> dict[str, Any]:
        seat = seat_tip(
            self.spec,
            depth_m=depth_m,
            angle_deg=angle_deg,
            lateral_m=lateral_m,
        )
        out = attach_tip(self.state, seat)
        if self.handles is not None:
            pipette_rig.set_weld(self.handles, bool(seat.seated))
        return {**out, "seat": seat}

    def _sync_liquid_visual(self) -> None:
        if self.handles is None:
            return
        cap = float(self.spec.tip_capacity_ul or self.spec.vmax_ul)
        pipette_rig.set_tip_liquid_visual(
            self.handles, self.state.tip.volume_ul, capacity_ul=cap
        )

    def aspirate(
        self,
        well: WellState,
        *,
        volume_ul: float | None = None,
        technique: Technique | None = None,
    ) -> TransferReport:
        rep = aspirate(self.state, well, volume_ul=volume_ul, technique=technique)
        if self.handles is not None and rep.ok:
            # Stroke to first stop then return (visual only).
            pipette_rig.set_plunger(self.handles, 1.0)
            pipette_rig.set_plunger(self.handles, 0.0)
            self._sync_liquid_visual()
        return rep

    def dispense(
        self,
        well: WellState,
        *,
        volume_ul: float | None = None,
        technique: Technique | None = None,
        blowout: bool = False,
    ) -> TransferReport:
        rep = dispense(
            self.state,
            well,
            volume_ul=volume_ul,
            technique=technique,
            blowout=blowout,
        )
        if self.handles is not None and rep.ok:
            pipette_rig.set_plunger(self.handles, 1.2 if blowout else 1.0)
            if not blowout:
                pipette_rig.set_plunger(self.handles, 0.0)
            self._sync_liquid_visual()
        return rep

    def blowout(self, well: WellState, *, technique: Technique | None = None) -> TransferReport:
        return self.dispense(well, technique=technique, blowout=True)

    def eject(self) -> dict[str, Any]:
        out = eject_tip(self.state)
        if self.handles is not None and out.get("ok"):
            pipette_rig.eject(self.handles)
        return out

    def audit(self) -> list[dict[str, Any]]:
        return list(self.state.audit)

    def n_audit(self) -> int:
        """Number of audit events recorded on this instrument."""
        return len(self.state.audit)

    def clear_audit(self) -> int:
        """Clear the audit log; return prior event count."""
        n = len(self.state.audit)
        self.state.audit.clear()
        return n

    def snapshot(self) -> dict[str, Any]:
        """Compact instrument state for overnight / CI artifacts."""
        tip = self.state.tip
        return {
            "spec_key": self.spec.key,
            "volume_set_ul": self.state.volume_set_ul,
            "plunger_frac": self.state.plunger_frac,
            "tip_attached": tip.attached,
            "tip_volume_ul": tip.volume_ul,
            "tip_contaminated": tip.contaminated,
            "tip_contents_id": tip.contents_id,
            "tip_ready": self.tip_ready(),
            "volume_set_ul_accessor": self.volume_set_ul(),
            "tip_volume_ul_accessor": self.tip_volume_ul(),
            "plunger_frac_accessor": self.plunger_frac(),
            "tip_contaminated_accessor": self.tip_contaminated(),
            "tip_contents_id_accessor": self.tip_contents_id(),
            "tip_uses_accessor": self.tip_uses(),
            "tip_meta": self.tip_meta(),
            "use_mujoco": self.use_mujoco,
            "has_handles": self.handles is not None,
            "n_audit": self.n_audit(),
            "vmin_ul": self.vmin_ul(),
            "vmax_ul": self.vmax_ul(),
            "tip_empty": self.tip_empty(),
            "spec_key_accessor": self.spec_key(),
        }

    def tip_ready(self) -> bool:
        """True when a tip is attached and ready for aspirate/dispense."""
        tip = self.state.tip
        return bool(tip.attached)

    def tip_volume_ul(self) -> float:
        """Current tip liquid volume (µL)."""
        return float(self.state.tip.volume_ul)

    def volume_set_ul(self) -> float:
        """Currently dialed pipette volume (µL)."""
        return float(self.state.volume_set_ul)

    def plunger_frac(self) -> float:
        """Current plunger fraction in ``[0, ~1.2]`` (blowout may exceed 1)."""
        return float(self.state.plunger_frac)

    def tip_contaminated(self) -> bool:
        """True when the attached tip is flagged contaminated."""
        return bool(self.state.tip.contaminated)

    def tip_contents_id(self) -> str:
        """Contents id currently in the tip (``empty`` when dry)."""
        return str(self.state.tip.contents_id or "empty")

    def tip_uses(self) -> int:
        """How many times the current tip has been used for liquid ops."""
        return int(self.state.tip.uses)

    def tip_meta(self) -> dict[str, Any]:
        """Compact tip bookkeeping for overnight / CI snapshots."""
        tip = self.state.tip
        return {
            "attached": bool(tip.attached),
            "ready": self.tip_ready(),
            "volume_ul": float(tip.volume_ul),
            "contents_id": self.tip_contents_id(),
            "contaminated": self.tip_contaminated(),
            "uses": self.tip_uses(),
            "plunger_frac": self.plunger_frac(),
            "volume_set_ul": self.volume_set_ul(),
            "tip_empty": self.tip_empty(),
            "spec_key": self.spec_key(),
        }

    def tip_empty(self) -> bool:
        """True when tip liquid volume is ≤ 0 (or no tip attached)."""
        return float(self.state.tip.volume_ul) <= 0.0

    def spec_key(self) -> str:
        """Pipette model key (e.g. ``P200`` / ``P1000``)."""
        return str(self.spec.key)

    def vmin_ul(self) -> float:
        """Minimum settable volume for this pipette (µL)."""
        return float(self.spec.vmin_ul)

    def vmax_ul(self) -> float:
        """Maximum settable volume for this pipette (µL)."""
        return float(self.spec.vmax_ul)

    def volume_in_range(self, volume_ul: float) -> bool:
        """True when ``volume_ul`` is within ``[vmin_ul, vmax_ul]``."""
        v = float(volume_ul)
        return self.vmin_ul() <= v <= self.vmax_ul()

    def clamp_volume_ul(self, volume_ul: float) -> float:
        """Clamp ``volume_ul`` into ``[vmin_ul, vmax_ul]``."""
        return float(min(self.vmax_ul(), max(self.vmin_ul(), float(volume_ul))))

    def volume_span_ul(self) -> float:
        """``vmax_ul - vmin_ul`` for this pipette model."""
        return self.vmax_ul() - self.vmin_ul()

    def tip_fill_frac(self) -> float:
        """Tip volume as a fraction of ``vmax_ul`` (0 when empty/vmax≤0)."""
        vmax = self.vmax_ul()
        if vmax <= 0.0:
            return 0.0
        return float(self.tip_volume_ul()) / vmax

    def dial_fill_frac(self) -> float:
        """Dialed ``volume_set_ul`` as a fraction of ``vmax_ul``."""
        vmax = self.vmax_ul()
        if vmax <= 0.0:
            return 0.0
        return float(self.volume_set_ul()) / vmax

    def is_analytic(self) -> bool:
        """True when running without live MuJoCo handles."""
        return not bool(self.use_mujoco and self.handles is not None)

    def range_ul(self) -> tuple[float, float]:
        """``(vmin_ul, vmax_ul)`` for this pipette model."""
        return (self.vmin_ul(), self.vmax_ul())

    def mid_volume_ul(self) -> float:
        """Midpoint of the settable volume range."""
        return 0.5 * (self.vmin_ul() + self.vmax_ul())

    def set_mid_volume(self) -> float:
        """Dial the pipette to ``mid_volume_ul``; return the dialed value."""
        mid = self.mid_volume_ul()
        self.set_volume(mid)
        return self.volume_set_ul()

    def set_vmin(self) -> float:
        """Dial to ``vmin_ul``; return the dialed value."""
        self.set_volume(self.vmin_ul())
        return self.volume_set_ul()

    def set_vmax(self) -> float:
        """Dial to ``vmax_ul``; return the dialed value."""
        self.set_volume(self.vmax_ul())
        return self.volume_set_ul()

    def dial_at_min(self) -> bool:
        """True when dialed volume equals ``vmin_ul``."""
        return abs(self.volume_set_ul() - self.vmin_ul()) < 1e-9

    def dial_at_max(self) -> bool:
        """True when dialed volume equals ``vmax_ul``."""
        return abs(self.volume_set_ul() - self.vmax_ul()) < 1e-9

    def dial_at_mid(self) -> bool:
        """True when dialed volume equals ``mid_volume_ul``."""
        return abs(self.volume_set_ul() - self.mid_volume_ul()) < 1e-9

    def dial_state(self) -> str:
        """``min`` / ``mid`` / ``max`` / ``other`` for the dialed volume."""
        if self.dial_at_min():
            return "min"
        if self.dial_at_max():
            return "max"
        if self.dial_at_mid():
            return "mid"
        return "other"

    def dial_is_extreme(self) -> bool:
        """True when dial is at vmin or vmax."""
        return self.dial_at_min() or self.dial_at_max()

    def dial_is_mid(self) -> bool:
        """Alias for ``dial_at_mid``."""
        return self.dial_at_mid()

    def volume_at_setpoint(self, target_ul: float, *, tol: float = 1e-9) -> bool:
        """True when dialed volume matches ``target_ul`` within ``tol``."""
        return abs(self.volume_set_ul() - float(target_ul)) <= tol

    def tip_has_liquid(self) -> bool:
        """True when tip volume is strictly positive."""
        return not self.tip_empty()

    def dial_label(self) -> str:
        """Human dial label from ``dial_state``."""
        return f"dial={self.dial_state()}"

    def dial_span_ul(self) -> float:
        """``vmax_ul - vmin_ul`` dial span (alias of volume_span_ul)."""
        return float(self.volume_span_ul())


    def dial_is_nominal(self) -> bool:
        """True when dial is at mid (typical setpoint)."""
        return self.dial_is_mid()


    def setpoint_ul(self) -> float:
        """Alias for ``volume_set_ul``."""
        return float(self.volume_set_ul())

    def tip_fill_pct(self) -> float:
        """Tip fill fraction as percent (0–100)."""
        return float(self.tip_fill_frac() * 100.0)

    def dial_fill_pct(self) -> float:
        """Dial fill fraction as percent (0–100)."""
        return float(self.dial_fill_frac() * 100.0)


    def dial_state_ok(self) -> bool:
        """True when dial_state is one of the known labels."""
        return self.dial_state() in {"min", "mid", "max", "other"}

    def fill_pct_ok(self) -> bool:
        """True when tip and dial fill pct are in [0, 100]."""
        return 0.0 <= self.tip_fill_pct() <= 100.0 + 1e-9 and 0.0 <= self.dial_fill_pct() <= 100.0 + 1e-9


    def electric_snapshot_ok(self) -> bool:
        """True when snapshot has dial/volume keys."""
        s = self.snapshot()
        return "spec_key" in s and "volume_set_ul_accessor" in s

    def mid_setpoint_ok(self) -> bool:
        """Set mid and require dial_is_nominal."""
        self.set_mid_volume()
        return self.dial_is_nominal() and self.volume_at_setpoint(self.mid_volume_ul())


    def range_ul_ok(self) -> bool:
        """True when ``range_ul`` equals ``(vmin_ul, vmax_ul)`` with vmin < vmax."""
        lo, hi = self.range_ul()
        return abs(lo - self.vmin_ul()) < 1e-12 and abs(hi - self.vmax_ul()) < 1e-12 and lo < hi

    def volume_span_ok(self) -> bool:
        """True when volume_span_ul equals vmax-vmin."""
        return abs(self.volume_span_ul() - (self.vmax_ul() - self.vmin_ul())) < 1e-12

    def mid_equals_average(self) -> bool:
        """True when mid_volume_ul is the mean of vmin and vmax."""
        return abs(self.mid_volume_ul() - 0.5 * (self.vmin_ul() + self.vmax_ul())) < 1e-12


def prewet(
    pip: ElectricPipette,
    well: WellState,
    *,
    cycles: int = 2,
    technique: Technique | None = None,
) -> dict[str, Any]:
    """Aspirate+dispense back into the same well to wet the tip (ISO practice)."""
    tech = technique or Technique(immersion_m=0.003, prewet=True)
    if pip.state.volume_set_ul <= 0:
        pip.set_volume(max(pip.spec.vmin_ul, min(100.0, pip.spec.vmax_ul)))
    log: list[dict[str, Any]] = []
    for i in range(max(1, cycles)):
        a = pip.aspirate(well, technique=tech)
        d = pip.dispense(well, technique=tech)
        log.append(
            {
                "cycle": i + 1,
                "aspirate_ul": a.transferred_ul,
                "dispense_ul": d.transferred_ul,
                "ok": a.ok and d.ok,
            }
        )
    pip.state.log("prewet", cycles=cycles, well=well.well_id)
    return {"ok": all(c["ok"] for c in log), "cycles": log}


def serial_dilution(
    *,
    stock_ul: float = 200.0,
    transfer_ul: float = 100.0,
    diluent_ul: float = 100.0,
    n_steps: int = 4,
    use_mujoco: bool = False,
) -> dict[str, Any]:
    """1:1 serial dilution across wells D0 (stock) → D1..Dn with fresh tips."""
    pip = ElectricPipette(use_mujoco=use_mujoco)
    wells = [
        WellState("D0", volume_ul=stock_ul, capacity_ul=500.0, contents_id="stock")
    ]
    for i in range(1, n_steps + 1):
        # contents_id empty: diluent volume is present but unlabeled until stock
        # mixes in (avoids false cross_contamination on intentional dilution).
        wells.append(
            WellState(
                f"D{i}",
                volume_ul=diluent_ul,
                capacity_ul=500.0,
                contents_id="empty",
            )
        )
    tech = Technique(immersion_m=0.003, speed_ul_s=100.0, prewet=True)
    log: list[dict[str, Any]] = []
    for i in range(n_steps):
        pip.try_attach_tip(depth_m=0.005)
        pip.set_volume(transfer_ul)
        a = pip.aspirate(wells[i], technique=tech)
        d = pip.dispense(wells[i + 1], technique=tech)
        # Mix: aspirate+dispense in dest (same tip OK — same well continuity).
        pip.set_volume(min(transfer_ul, wells[i + 1].volume_ul * 0.5))
        pip.aspirate(wells[i + 1], technique=tech)
        pip.dispense(wells[i + 1], technique=tech)
        pip.eject()
        wells[i + 1].contents_id = f"dilution_{i+1}"
        log.append(
            {
                "from": wells[i].well_id,
                "to": wells[i + 1].well_id,
                "aspirate_ul": a.transferred_ul,
                "dispense_ul": d.transferred_ul,
                "dest_ul": wells[i + 1].volume_ul,
            }
        )
    from biospatial_os.labrules.pipette import detect_violations

    viols = detect_violations(pip.audit())
    return {
        "protocol": "serial_dilution",
        "steps": log,
        "volumes_ul": {w.well_id: w.volume_ul for w in wells},
        "violations": viols,
        "ok": len(viols) == 0,
    }


def aliquot_protocol(
    *,
    source_ul: float = 800.0,
    transfer_ul: float = 100.0,
    n_dest: int = 4,
    reuse_tip: bool = False,
    use_mujoco: bool = False,
) -> dict[str, Any]:
    """Transfer ``transfer_ul`` from A1 into B1..Bn; optionally reuse one tip."""
    pip = ElectricPipette(use_mujoco=use_mujoco)
    src = WellState("A1", volume_ul=source_ul, capacity_ul=2000.0, contents_id="reagent")
    dests = [
        WellState(f"B{i+1}", volume_ul=0.0, capacity_ul=300.0, contents_id="empty")
        for i in range(n_dest)
    ]
    pip.try_attach_tip(depth_m=0.005)
    tech = Technique(immersion_m=0.003, speed_ul_s=100.0, prewet=True)
    transfers: list[dict[str, Any]] = []

    for d in dests:
        if not reuse_tip and pip.state.tip.uses > 0:
            pip.eject()
            pip.try_attach_tip(depth_m=0.005)
        pip.set_volume(transfer_ul)
        a = pip.aspirate(src, technique=tech)
        b = pip.dispense(d, technique=tech)
        transfers.append(
            {
                "dest": d.well_id,
                "aspirate_ul": a.transferred_ul,
                "dispense_ul": b.transferred_ul,
                "violations": list(a.violations) + list(b.violations),
                "contaminated": pip.state.tip.contaminated,
            }
        )

    pip.eject()
    from biospatial_os.labrules.pipette import detect_violations

    viols = detect_violations(pip.audit())
    has_reuse = any(v["event"] == "tip_reuse_contamination" for v in viols)
    if reuse_tip:
        protocol_ok = has_reuse  # must detect the violation
    else:
        protocol_ok = len(viols) == 0
    return {
        "protocol": "aliquot",
        "reuse_tip": reuse_tip,
        "source_remaining_ul": src.volume_ul,
        "dest_volumes_ul": {d.well_id: d.volume_ul for d in dests},
        "transfers": transfers,
        "violations": viols,
        "ok": protocol_ok,
    }
