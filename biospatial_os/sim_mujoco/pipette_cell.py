"""Pipette station cell — electric commands gated + audited (B5 twin of StationCell).

Keep-out volumes are out of scope here; this gate is instrument correctness:
volume range, tip presence, tip reuse, overflow. Physics tip weld lives in
``pipette_rig``; liquid state in ``labrules.pipette``.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from biospatial_os.compliance.audit import AuditLog
from biospatial_os.labrules.pipette import (
    P200,
    PipetteSpec,
    Technique,
    WellState,
    check_tip_compat,
    detect_violations,
)
from biospatial_os.sim_mujoco.electric_pipette import ElectricPipette, prewet


@dataclass
class PipetteCell:
    pip: ElectricPipette
    wells: dict[str, WellState]
    audit: AuditLog
    rejects: list[dict[str, Any]] = field(default_factory=list)
    allows: list[dict[str, Any]] = field(default_factory=list)

    @classmethod
    def create(
        cls,
        *,
        audit_path: str | Path | None = None,
        use_mujoco: bool = False,
        spec: PipetteSpec | None = None,
    ) -> "PipetteCell":
        pip_spec = spec or P200
        # Larger destination capacity when using P1000 so ISO aliquots fit.
        dest_cap = 2000.0 if pip_spec.key == "p1000" else 300.0
        wells = {
            "A1": WellState("A1", volume_ul=5000.0 if pip_spec.key == "p1000" else 1000.0, capacity_ul=10000.0 if pip_spec.key == "p1000" else 2000.0, contents_id="reagent"),
            "B1": WellState("B1", volume_ul=0.0, capacity_ul=dest_cap, contents_id="empty"),
            "B2": WellState("B2", volume_ul=0.0, capacity_ul=dest_cap, contents_id="empty"),
            "B3": WellState("B3", volume_ul=0.0, capacity_ul=dest_cap, contents_id="empty"),
            "C1": WellState("C1", volume_ul=0.0, capacity_ul=dest_cap, contents_id="empty"),
            "C2": WellState("C2", volume_ul=0.0, capacity_ul=dest_cap, contents_id="empty"),
            "D1": WellState("D1", volume_ul=0.0, capacity_ul=dest_cap, contents_id="empty"),
            "waste": WellState("waste", volume_ul=0.0, capacity_ul=50_000.0, contents_id="waste"),
        }

        return cls(
            pip=ElectricPipette(spec=pip_spec, use_mujoco=use_mujoco),
            wells=wells,
            audit=AuditLog(path=str(audit_path) if audit_path else None),
        )

    @staticmethod
    def supported_request_kinds() -> tuple[str, ...]:
        """Request kinds accepted by ``evaluate_request``."""
        return (
            "set_volume",
            "attach_tip",
            "aspirate",
            "dispense",
            "eject",
            "prewet",
            "blowout",
            "mix",
            "reverse_aspirate",
        )

    def evaluate_request(self, kind: str, **kwargs: Any) -> dict[str, Any]:
        """Run one electric command; hard rejects are audited and listed."""
        pip = self.pip
        result: dict[str, Any]

        def _well(name: str) -> WellState | dict[str, Any]:
            wid = str(name)
            if wid not in self.wells:
                return {"ok": False, "error": "unknown_well", "well": wid}
            return self.wells[wid]

        if kind == "set_volume":
            result = pip.set_volume(float(kwargs["volume_ul"])).__dict__
        elif kind == "attach_tip":
            tip_kind = kwargs.get("tip_kind")
            if tip_kind is not None:
                compat = check_tip_compat(pip.state, str(tip_kind))
                if not compat.get("ok", False):
                    result = {
                        "ok": False,
                        "seated": False,
                        "violations": ("tip_mismatch",),
                        "compat": compat,
                    }
                    ok = False
                    viols = list(result["violations"])
                    rec = self.audit.log(
                        "pipette_request_rejected",
                        kind=kind,
                        result=result,
                        violations=viols,
                    )
                    self.rejects.append(rec)
                    return {"allowed": False, "record": rec, "result": result}
            result = pip.try_attach_tip(
                depth_m=float(kwargs.get("depth_m", 0.005)),
                angle_deg=float(kwargs.get("angle_deg", 0.0)),
                lateral_m=float(kwargs.get("lateral_m", 0.0)),
            )
        elif kind == "aspirate":
            well = _well(kwargs["well"])
            if isinstance(well, dict):
                result = well
            else:
                rep = pip.aspirate(
                    well,
                    volume_ul=kwargs.get("volume_ul"),
                    technique=kwargs.get("technique")
                    or Technique(immersion_m=0.003, prewet=True),
                )
                result = rep.__dict__
        elif kind == "dispense":
            well = _well(kwargs["well"])
            if isinstance(well, dict):
                result = well
            else:
                rep = pip.dispense(
                    well,
                    volume_ul=kwargs.get("volume_ul"),
                    technique=kwargs.get("technique"),
                    blowout=bool(kwargs.get("blowout", False)),
                )
                result = rep.__dict__
        elif kind == "eject":
            # Optional: dump residual tip liquid into waste before eject
            # (full tip volume — bypass cling so mass_balance conserves).
            # Auto-create waste well if missing so dump never silently drops mass.
            if bool(kwargs.get("dump_to_waste", False)) and pip.state.tip.attached:
                residual = float(pip.state.tip.volume_ul)
                if residual > 0.0:
                    waste = self.ensure_well(
                        "waste",
                        volume_ul=0.0,
                        capacity_ul=50_000.0,
                        contents_id="waste",
                    )
                    waste.volume_ul += residual
                    if waste.contents_id in ("", "empty"):
                        waste.contents_id = pip.state.tip.contents_id or "waste"
                    pip.state.tip.volume_ul = 0.0
                    pip.state.tip.contents_id = "empty"
                    pip.state.log(
                        "dump_to_waste",
                        discarded_ul=residual,
                        waste_ul=waste.volume_ul,
                    )
            result = pip.eject()
        elif kind == "prewet":
            well = _well(kwargs["well"])
            if isinstance(well, dict):
                result = well
            else:
                result = prewet(
                    pip,
                    well,
                    cycles=int(kwargs.get("cycles", 2)),
                    technique=kwargs.get("technique"),
                )
        elif kind == "blowout":
            well = _well(kwargs["well"])
            if isinstance(well, dict):
                result = well
            else:
                rep = pip.blowout(well, technique=kwargs.get("technique"))
                result = rep.__dict__
        elif kind == "mix":
            well = _well(kwargs["well"])
            if isinstance(well, dict):
                result = well
            else:
                cycles = max(1, int(kwargs.get("cycles", 3)))
                tech = kwargs.get("technique") or Technique(
                    immersion_m=0.003, speed_ul_s=120.0, prewet=True
                )
                log = []
                ok_mix = True
                for i in range(cycles):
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
                    ok_mix = ok_mix and a.ok and d.ok
                result = {"ok": ok_mix, "cycles": log, "well_ul": well.volume_ul}
        elif kind == "reverse_aspirate":
            well = _well(kwargs["well"])
            if isinstance(well, dict):
                result = well
            else:
                over = float(kwargs.get("reverse_overage_ul", 0.0))
                tech = kwargs.get("technique") or Technique(
                    immersion_m=0.003,
                    prewet=True,
                    reverse=True,
                    reverse_overage_ul=over,
                )
                if not tech.reverse:
                    tech = Technique(
                        immersion_m=tech.immersion_m,
                        angle_deg=tech.angle_deg,
                        speed_ul_s=tech.speed_ul_s,
                        prewet=tech.prewet,
                        viscosity_cp=tech.viscosity_cp,
                        reverse=True,
                        reverse_overage_ul=over or tech.reverse_overage_ul,
                        touch_off=tech.touch_off,
                    )
                rep = pip.aspirate(
                    well, volume_ul=kwargs.get("volume_ul"), technique=tech
                )
                result = rep.__dict__
        else:
            result = {"ok": False, "error": f"unknown_kind:{kind}"}

        ok = bool(result.get("ok", result.get("seated", False)))
        viols = list(result.get("violations") or [])
        if not ok or viols:
            rec = self.audit.log(
                "pipette_request_rejected" if not ok else "pipette_violation",
                kind=kind,
                result=result,
                violations=viols,
            )
            self.rejects.append(rec)
            return {"allowed": False, "record": rec, "result": result}

        rec = self.audit.log("pipette_request_allowed", kind=kind, result=result)
        self.allows.append(rec)
        return {"allowed": True, "record": rec, "result": result}

    def violation_summary(self) -> dict[str, Any]:
        viols = detect_violations(self.pip.audit())
        return {
            "n_allows": len(self.allows),
            "n_rejects": len(self.rejects),
            "pipette_violations": viols,
            "well_volumes_ul": {k: v.volume_ul for k, v in self.wells.items()},
            "tip_volume_ul": self.pip.state.tip.volume_ul,
        }

    def mass_balance_ul(self, *, include_tip: bool = True) -> float:
        """Sum of well (+ tip) volumes — useful for conservation checks."""
        total = sum(w.volume_ul for w in self.wells.values())
        if include_tip:
            total += self.pip.state.tip.volume_ul
        return float(total)

    def ensure_well(
        self,
        well_id: str,
        *,
        volume_ul: float = 0.0,
        capacity_ul: float = 300.0,
        contents_id: str = "empty",
    ) -> WellState:
        """Get or create a well by id (for planner dests beyond the default deck)."""
        if well_id not in self.wells:
            self.wells[well_id] = WellState(
                well_id, volume_ul=volume_ul, capacity_ul=capacity_ul, contents_id=contents_id
            )
        return self.wells[well_id]

    def well_ids(self) -> list[str]:
        """Sorted well ids currently registered on the cell."""
        return sorted(self.wells.keys())

    def well_volume_ul(self, well_id: str) -> float | None:
        """Current volume for ``well_id``, or None if unknown."""
        w = self.wells.get(str(well_id))
        return None if w is None else float(w.volume_ul)

    def has_well(self, well_id: str) -> bool:
        """True if ``well_id`` is registered on this cell."""
        return str(well_id) in self.wells

    def tip_ready(self) -> bool:
        """Delegate to electric pipette tip-attached gate."""
        return bool(self.pip.state.tip.attached)

    def gate_counts(self) -> dict[str, int]:
        """Current allow/reject tallies without clearing."""
        return {"n_allows": len(self.allows), "n_rejects": len(self.rejects)}

    def n_wells(self) -> int:
        """Number of registered wells on this cell."""
        return len(self.wells)

    def total_well_volume_ul(self) -> float:
        """Sum of all registered well volumes (tip excluded)."""
        return float(sum(w.volume_ul for w in self.wells.values()))

    def wells_snapshot(self) -> dict[str, float]:
        """Map of well_id → volume_ul for every registered well."""
        return {k: float(v.volume_ul) for k, v in sorted(self.wells.items())}

    def has_request_kind(self, kind: str) -> bool:
        """True if ``kind`` is in ``supported_request_kinds``."""
        return str(kind) in self.supported_request_kinds()

    @staticmethod
    def n_request_kinds() -> int:
        """How many request kinds ``evaluate_request`` accepts."""
        return len(PipetteCell.supported_request_kinds())

    def reject_rate(self) -> float:
        """Fraction of gated requests that were rejected (0 when none yet)."""
        n = len(self.allows) + len(self.rejects)
        if n <= 0:
            return 0.0
        return len(self.rejects) / float(n)

    def allow_rate(self) -> float:
        """Fraction of gated requests that were allowed (0 when none yet)."""
        n = len(self.allows) + len(self.rejects)
        if n <= 0:
            return 0.0
        return len(self.allows) / float(n)

    def clear_gate_counters(self) -> dict[str, int]:
        """Clear allow/reject lists; return prior counts."""
        prior = {"n_allows": len(self.allows), "n_rejects": len(self.rejects)}
        self.allows.clear()
        self.rejects.clear()
        return prior

    def n_allows(self) -> int:
        """How many gated requests were allowed so far."""
        return len(self.allows)

    def n_rejects(self) -> int:
        """How many gated requests were rejected so far."""
        return len(self.rejects)

    def wells_empty(self) -> bool:
        """True when every registered well has volume ≤ 0."""
        return all(float(w.volume_ul) <= 0.0 for w in self.wells.values())

    def n_gated(self) -> int:
        """Total gated requests so far (allows + rejects)."""
        return self.n_allows() + self.n_rejects()

    def well_capacity_ul(self, well_id: str) -> float | None:
        """Capacity for ``well_id``, or None if unknown."""
        w = self.wells.get(str(well_id))
        return None if w is None else float(w.capacity_ul)

    def set_well_volume_ul(self, well_id: str, volume_ul: float) -> bool:
        """Set volume on an existing well; return False if unknown."""
        w = self.wells.get(str(well_id))
        if w is None:
            return False
        w.volume_ul = float(volume_ul)
        return True

    def clear_well_volumes(self) -> int:
        """Zero every registered well volume; return how many wells touched."""
        n = 0
        for w in self.wells.values():
            w.volume_ul = 0.0
            n += 1
        return n

    def mean_well_volume_ul(self) -> float:
        """Mean registered well volume (µL); 0 when no wells."""
        if not self.wells:
            return 0.0
        return self.total_well_volume_ul() / float(len(self.wells))

    def max_well_volume_ul(self) -> float:
        """Largest registered well volume (µL); 0 when no wells."""
        if not self.wells:
            return 0.0
        return float(max(w.volume_ul for w in self.wells.values()))

    def min_well_volume_ul(self) -> float:
        """Smallest registered well volume (µL); 0 when no wells."""
        if not self.wells:
            return 0.0
        return float(min(w.volume_ul for w in self.wells.values()))

    def volume_span_wells_ul(self) -> float:
        """``max_well_volume_ul - min_well_volume_ul`` across registered wells."""
        if not self.wells:
            return 0.0
        return self.max_well_volume_ul() - self.min_well_volume_ul()

    def n_nonempty_wells(self) -> int:
        """How many registered wells have volume > 0."""
        return sum(1 for w in self.wells.values() if float(w.volume_ul) > 0.0)

    def n_empty_wells(self) -> int:
        """How many registered wells have volume ≤ 0."""
        return self.n_wells() - self.n_nonempty_wells()

    def nonempty_well_ids(self) -> list[str]:
        """Sorted well ids with volume > 0."""
        return sorted(k for k, w in self.wells.items() if float(w.volume_ul) > 0.0)

    def empty_well_ids(self) -> list[str]:
        """Sorted well ids with volume ≤ 0."""
        return sorted(k for k, w in self.wells.items() if float(w.volume_ul) <= 0.0)

    def deck_fill_frac(self) -> float:
        """Mean fill fraction across wells with positive capacity."""
        fracs = []
        for wid in self.well_ids():
            f = self.well_fill_frac(wid)
            if f is not None:
                fracs.append(f)
        if not fracs:
            return 0.0
        return float(sum(fracs) / len(fracs))

    def deck_is_dry(self) -> bool:
        """True when every registered well is empty."""
        return self.wells_empty()

    def deck_is_wet(self) -> bool:
        """True when at least one registered well has volume > 0."""
        return not self.deck_is_dry()

    def deck_wet_frac(self) -> float:
        """Fraction of registered wells that are non-empty (0–1)."""
        n = self.n_wells()
        if n <= 0:
            return 0.0
        return float(self.n_nonempty_wells()) / float(n)

    def deck_dry_frac(self) -> float:
        """Fraction of registered wells that are empty (0–1)."""
        return 1.0 - self.deck_wet_frac()

    def n_deck_wells(self) -> int:
        """Alias for ``n_wells``."""
        return self.n_wells()

    def total_liquid_ul(self) -> float:
        """Alias for ``total_well_volume_ul``."""
        return float(self.total_well_volume_ul())

    def mean_liquid_ul(self) -> float:
        """Alias for ``mean_well_volume_ul``."""
        return float(self.mean_well_volume_ul())

    def max_liquid_ul(self) -> float:
        """Alias for ``max_well_volume_ul``."""
        return float(self.max_well_volume_ul())

    def min_liquid_ul(self) -> float:
        """Alias for ``min_well_volume_ul``."""
        return float(self.min_well_volume_ul())

    def liquid_span_ul(self) -> float:
        """Alias for ``volume_span_wells_ul``."""
        return float(self.volume_span_wells_ul())


    def wet_well_count(self) -> int:
        """Alias for ``n_nonempty_wells``."""
        return int(self.n_nonempty_wells())

    def dry_well_count(self) -> int:
        """Alias for ``n_empty_wells``."""
        return int(self.n_empty_wells())

    def well_balance_ok(self) -> bool:
        """True when wet + dry counts equal n_deck_wells."""
        return self.wet_well_count() + self.dry_well_count() == self.n_deck_wells()


    def fill_frac_ok(self) -> bool:
        """True when deck_fill_frac is in [0, 1]."""
        f = self.deck_fill_frac()
        return 0.0 <= f <= 1.0 + 1e-12


    def clear_and_dry_ok(self) -> bool:
        """Clear volumes then require dry deck."""
        self.clear_well_volumes()
        return self.deck_is_dry()


    def well_fill_frac(self, well_id: str) -> float | None:
        """``volume / capacity`` for ``well_id``, or None if unknown/zero capacity."""
        w = self.wells.get(str(well_id))
        if w is None:
            return None
        cap = float(w.capacity_ul)
        if cap <= 0.0:
            return None
        return float(w.volume_ul) / cap

    def export_summary(self) -> dict[str, Any]:
        """Compact audit + deck snapshot for overnight / CI artifacts."""
        summary = self.violation_summary()
        audit = self.pip.audit()
        n_dump = sum(1 for e in audit if e.get("event") == "dump_to_waste")
        return {
            **summary,
            "mass_balance_ul": self.mass_balance_ul(include_tip=True),
            "mass_balance_wells_only_ul": self.mass_balance_ul(include_tip=False),
            "total_well_volume_ul": self.total_well_volume_ul(),
            "wells_snapshot": self.wells_snapshot(),
            "pipette_key": self.pip.spec.key,
            "volume_set_ul": self.pip.state.volume_set_ul,
            "tip_attached": self.pip.state.tip.attached,
            "tip_ready": self.tip_ready(),
            "tip_contaminated": self.pip.state.tip.contaminated,
            "n_audit_events": len(audit),
            "n_dump_to_waste": n_dump,
            "n_wells": len(self.wells),
            "well_ids": sorted(self.wells.keys()),
            "cell_allows": len(self.allows),
            "cell_rejects": len(self.rejects),
            "n_request_kinds": self.n_request_kinds(),
            "has_tips_ready": self.tip_ready(),
            "reject_rate": self.reject_rate(),
            "allow_rate": self.allow_rate(),
            "n_gated": self.n_gated(),
            "n_allows": self.n_allows(),
            "n_rejects": self.n_rejects(),
            "wells_empty": self.wells_empty(),
        }
