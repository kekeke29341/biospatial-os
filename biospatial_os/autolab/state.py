"""Lab state: where every plate is, what is in every well, how it got there.

The pipette rules (`labrules.pipette`) adjudicate one aspirate or dispense.
An experiment needs the bookkeeping around them: volumes that persist across
steps, a per-well composition (so a reader model and a sample-lineage query have
something to read), consumable counts, and a location for each plate so nothing
pipettes into a plate that is sitting in the incubator.

Everything here serialises to JSON, because a run that cannot write its state
down cannot be resumed after a crash.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from ..labrules.pipette import WellState
from .protocol import LABWARE_TYPES, LabwareType, Protocol, WellRef

DECK = "deck"


@dataclass
class Well:
    liquid: WellState
    composition: dict[str, float] = field(default_factory=dict)  # component -> uL
    history: list[dict[str, Any]] = field(default_factory=list)  # lineage records

    def fraction(self, component: str) -> float:
        total = sum(self.composition.values())
        return self.composition.get(component, 0.0) / total if total > 0 else 0.0


@dataclass
class Labware:
    name: str
    type: LabwareType
    location: str = DECK
    mass_override_g: float | None = None
    wells: dict[str, Well] = field(default_factory=dict)

    def well(self, well: str) -> Well:
        if well not in self.wells:
            if not self.type.has_well(well):
                raise KeyError(f"{self.name}/{well} is outside {self.type.key}")
            # contents_id stays "empty": composition is tracked here, and the
            # pipette rules then judge tips by which *well* they touched.
            self.wells[well] = Well(WellState(f"{self.name}/{well}", 0.0,
                                              self.type.well_capacity_ul))
        return self.wells[well]

    def mass_g(self) -> float:
        """Total mass. 1 uL of aqueous liquid is 1 mg."""
        if self.mass_override_g is not None:
            return self.mass_override_g
        return self.type.empty_mass_g + sum(w.liquid.volume_ul for w in self.wells.values()) / 1000.0


@dataclass
class LabState:
    labware: dict[str, Labware] = field(default_factory=dict)
    tips: dict[str, int] = field(default_factory=dict)
    tips_used: dict[str, int] = field(default_factory=dict)
    # Liquid that left the bench inside a discarded tip (film the blow-out did
    # not clear, or a full tip dropped for a safe state). Wells + this = input.
    tip_waste_ul: float = 0.0

    @classmethod
    def from_protocol(cls, protocol: Protocol) -> "LabState":
        st = cls(tips=dict(protocol.tips))
        for name, decl in protocol.labware.items():
            st.labware[name] = Labware(name, decl["type"], mass_override_g=decl["mass_g"])
        for (lw, well), contents, vol in protocol.initial:
            w = st.labware[lw].well(well)
            w.liquid.volume_ul += vol
            w.composition[contents] = w.composition.get(contents, 0.0) + vol
            w.history.append({"step": "initial", "contents": contents, "ul": vol})
        return st

    def well(self, ref: WellRef) -> Well:
        return self.labware[ref[0]].well(ref[1])

    def volumes(self) -> dict[str, float]:
        return {f"{lw.name}/{k}": round(w.liquid.volume_ul, 4)
                for lw in self.labware.values() for k, w in sorted(lw.wells.items())}

    def lineage(self, ref: WellRef) -> list[dict[str, Any]]:
        """Every well that contributed liquid to `ref`, depth-first, oldest first."""
        out: list[dict[str, Any]] = []
        seen: set[str] = set()

        def walk(r: WellRef) -> None:
            key = f"{r[0]}/{r[1]}"
            if key in seen:
                return
            seen.add(key)
            for rec in self.well(r).history:
                if "from" in rec:
                    lw, _, w = rec["from"].partition("/")
                    walk((lw, w))
                out.append({"well": key, **rec})

        walk(ref)
        return out

    def to_dict(self) -> dict[str, Any]:
        return {
            "tips": dict(self.tips), "tips_used": dict(self.tips_used),
            "tip_waste_ul": self.tip_waste_ul,
            "labware": {n: {
                "type": lw.type.key, "location": lw.location, "mass_g": lw.mass_override_g,
                "wells": {k: {"ul": w.liquid.volume_ul, "composition": w.composition,
                              "history": w.history} for k, w in lw.wells.items()},
            } for n, lw in self.labware.items()},
        }

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> "LabState":
        st = cls(tips=dict(d["tips"]), tips_used=dict(d["tips_used"]),
                 tip_waste_ul=float(d.get("tip_waste_ul", 0.0)))
        for n, rec in d["labware"].items():
            lw = Labware(n, LABWARE_TYPES[rec["type"]], rec["location"], rec["mass_g"])
            for k, wrec in rec["wells"].items():
                w = lw.well(k)
                w.liquid.volume_ul = float(wrec["ul"])
                w.composition = {c: float(v) for c, v in wrec["composition"].items()}
                w.history = list(wrec["history"])
            st.labware[n] = lw
        return st
