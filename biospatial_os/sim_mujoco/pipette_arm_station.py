"""Electric pipette on the wetlab Franka cell + analytic liquid deck.

Combines ``LabArmSim(electric_pipette=True)`` mechanism with ``PipetteCell``-style
well state and audit. Arm posing remains the caller's job; this station owns
tip welds + µL adjudication.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from biospatial_os.compliance.audit import AuditLog
from biospatial_os.labrules.pipette import Technique, WellState, detect_violations
from biospatial_os.sim_mujoco.lab_arm import LabArmSim
from biospatial_os.sim_mujoco.pipette_cell import PipetteCell


@dataclass
class PipetteArmStation:
    sim: LabArmSim | None
    cell: PipetteCell
    audit: AuditLog = field(default_factory=AuditLog)

    @classmethod
    def create(
        cls,
        *,
        audit_path: str | Path | None = None,
        load_mujoco: bool = True,
    ) -> "PipetteArmStation":
        if not load_mujoco:
            # Analytic-only deck (no Franka) — still useful for planners.
            cell = PipetteCell.create(audit_path=audit_path, use_mujoco=False)
            return cls(sim=None, cell=cell, audit=cell.audit)
        sim = LabArmSim.create(electric_pipette=True)
        cell = PipetteCell.create(audit_path=audit_path, use_mujoco=False)
        # Share one pipette state so welds and µL stay in sync.
        cell.pip.state = sim.pipette_state
        return cls(sim=sim, cell=cell, audit=cell.audit)

    def attach_tip(
        self,
        tip_index: int = 0,
        *,
        depth_m: float = 0.005,
        tip_kind: str = "yellow",
        **kwargs: Any,
    ) -> dict[str, Any]:
        if self.sim is None:
            return self.cell.evaluate_request(
                "attach_tip", depth_m=depth_m, tip_kind=tip_kind, **kwargs
            )
        out = self.sim.try_attach_tip_p200(
            tip_index, depth_m=depth_m, tip_kind=tip_kind, **kwargs
        )
        event = "pipette_request_allowed" if out.get("ok") else "pipette_request_rejected"
        self.audit.log(event, kind="attach_tip", result=out)
        return out

    def pick_tip(
        self,
        tip_index: int = 0,
        *,
        tip_kind: str = "yellow",
        insert_depth_m: float = 0.005,
        lateral_offset_m: float = 0.0,
        grasp_first: bool = True,
    ) -> dict[str, Any]:
        """Recommended: IK grasp → approach tip → press-on → weld (L1 on arm cell)."""
        if self.sim is None:
            return self.attach_tip(
                tip_index, depth_m=insert_depth_m, tip_kind=tip_kind
            )
        out = self.sim.pick_tip_p200_ik(
            tip_index,
            tip_kind=tip_kind,
            insert_depth_m=insert_depth_m,
            lateral_offset_m=lateral_offset_m,
            grasp_first=grasp_first,
        )
        event = "pipette_request_allowed" if out.get("ok") else "pipette_request_rejected"
        self.audit.log(event, kind="pick_tip_ik", result=out)
        return out

    def run_aliquot_ik(
        self,
        *,
        volume_ul: float = 80.0,
        tip_index: int = 0,
        source: str = "A1",
        dest: str = "B1",
        prewet_cycles: int = 1,
        reverse: bool = False,
        mix_cycles: int = 0,
    ) -> dict[str, Any]:
        """Full recommended episode: pick tip (IK) → well IK → transfer → eject.

        Default ``prewet_cycles=1`` matches ISO practice on aqueous aliquots.
        """
        from biospatial_os.sim_mujoco.pipette_plate_map import (
            site_from_well_id,
            well_id_from_site,
        )

        if self.sim is not None:
            src_site = site_from_well_id(source)
            dst_site = site_from_well_id(dest)
            out = self.sim.transfer_wells_ik(
                src_site,
                dst_site,
                volume_ul,
                tip_index=tip_index,
                pick_tip=True,
                prewet_cycles=prewet_cycles,
                reverse=reverse,
                mix_cycles=mix_cycles,
            )
            # Mirror volumes into cell deck for audit continuity.
            if out.get("ok"):
                self.cell.ensure_well(well_id_from_site(source))
                wid_d = well_id_from_site(dest)
                self.cell.ensure_well(wid_d).volume_ul = float(out.get("dest_ul") or 0.0)
            self.audit.log(
                "pipette_request_allowed" if out.get("ok") else "pipette_request_rejected",
                kind="aliquot_ik",
                result={k: v for k, v in out.items() if k != "pick"},
            )
            return out
        pick = self.pick_tip(tip_index, tip_kind="yellow")
        if not (pick.get("ok") or pick.get("allowed")):
            return {"ok": False, "phase": "pick_tip", "pick": pick}
        xfer = self.transfer(source, dest, volume_ul, blowout=True)
        ej = self.eject(tip_index, dump_to_waste=True)
        return {
            "ok": bool(xfer.get("ok") and (ej.get("ok") or ej.get("allowed"))),
            "pick": pick,
            "transfer": xfer,
            "eject": ej,
        }

    def transfer(
        self,
        source: str,
        dest: str,
        volume_ul: float,
        *,
        prewet_cycles: int = 0,
        blowout: bool = True,
    ) -> dict[str, Any]:
        """Set volume → optional prewet → aspirate → dispense → optional blowout."""
        steps: list[dict[str, Any]] = []
        for kind, kwargs in (
            ("set_volume", {"volume_ul": volume_ul}),
        ):
            steps.append(self.cell.evaluate_request(kind, **kwargs))
            if not steps[-1].get("allowed", False):
                return {"ok": False, "steps": steps}

        if prewet_cycles > 0:
            steps.append(
                self.cell.evaluate_request(
                    "prewet", well=source, cycles=prewet_cycles
                )
            )
            if not steps[-1].get("allowed", False):
                return {"ok": False, "steps": steps}

        if self.sim is not None:
            src = self.cell.ensure_well(source)
            dst = self.cell.ensure_well(dest)
            tech = Technique(immersion_m=0.003, prewet=True)
            a = self.sim.pipette_aspirate(src, technique=tech)
            d = self.sim.pipette_dispense(dst, technique=tech)
            steps.append({"allowed": a.ok, "result": a.__dict__, "kind": "aspirate"})
            steps.append({"allowed": d.ok, "result": d.__dict__, "kind": "dispense"})
            if blowout:
                b = self.sim.pipette_dispense(dst, blowout=True, technique=tech)
                steps.append({"allowed": b.ok, "result": b.__dict__, "kind": "blowout"})
            ok = all(s.get("allowed", False) for s in steps)
        else:
            for kind, kwargs in (
                ("aspirate", {"well": source}),
                ("dispense", {"well": dest}),
            ):
                steps.append(self.cell.evaluate_request(kind, **kwargs))
                if not steps[-1].get("allowed", False):
                    return {"ok": False, "steps": steps}
            if blowout:
                steps.append(self.cell.evaluate_request("blowout", well=dest))
            ok = all(s.get("allowed", s.get("ok", False)) for s in steps)

        return {
            "ok": ok,
            "steps": steps,
            "wells": {k: v.volume_ul for k, v in self.cell.wells.items()},
            "violations": detect_violations(self.cell.pip.audit()),
        }

    def eject(
        self, tip_index: int = 0, *, dump_to_waste: bool = False
    ) -> dict[str, Any]:
        if self.sim is not None:
            if dump_to_waste and self.sim.pipette_state is not None:
                residual = float(self.sim.pipette_state.tip.volume_ul)
                if residual > 0.0:
                    waste = self.cell.ensure_well(
                        "waste", volume_ul=0.0, capacity_ul=50_000.0, contents_id="waste"
                    )
                    waste.volume_ul += residual
                    self.sim.pipette_state.tip.volume_ul = 0.0
                    self.sim.pipette_state.tip.contents_id = "empty"
                    self.sim.pipette_state.log(
                        "dump_to_waste", discarded_ul=residual, waste_ul=waste.volume_ul
                    )
            out = self.sim.eject_tip_p200(tip_index)
            self.audit.log(
                "pipette_request_allowed" if out.get("ok") else "pipette_request_rejected",
                kind="eject",
                result=out,
            )
            return out
        return self.cell.evaluate_request("eject", dump_to_waste=dump_to_waste)
