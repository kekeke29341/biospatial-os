"""Device layer: the command/state surface an unattended run talks to.

The rest of the repository has *physics twins* of instruments (does the rotor
shake, does the tip seat). A run needs something different from each device:
commands, a status, interlocks that refuse, and errors it can classify. This
module defines that surface and a simulated implementation of every device, so
the executor, the pre-flight dry run and the tests all drive the same code. A
real driver replaces a `Sim*` class and keeps the method names.

Error contract (what the executor relies on):

* ``DeviceError(transient=True)``  — the device changed nothing; retrying the
  same command is safe (tip did not seat, grasp verify failed, start refused).
* ``DeviceError(transient=False)`` — a rule or interlock refused, or state may
  have changed. Never retried automatically; the run pauses for a person.

`FaultPlan` injects failures by key so the recovery paths are tested, not hoped.
"""
from __future__ import annotations

import itertools
from dataclasses import dataclass, field
from typing import Any

from ..labrules.pipette import (
    PIPETTE_SPECS, ElectricPipetteState, Technique, aspirate, attach_tip, dispense,
    eject_tip, seat_tip,
)
from ..labrules.rotor import A_4_62_MTP, BucketLoad, ImbalanceReport, RotorSpec, imbalance
from .protocol import WellRef
from .state import DECK, LabState

# Nominal durations (s). The scheduler plans with the same numbers the simulated
# devices take, so a fault-free simulated run lands exactly on its plan.
T_TIP, T_ASPIRATE, T_DISPENSE, T_DROP = 4.0, 4.0, 4.0, 3.0
T_MIX_CYCLE = T_ASPIRATE + T_DISPENSE
T_TRANSPORT, T_DOOR, T_READ = 25.0, 3.0, 30.0


class DeviceError(Exception):
    def __init__(self, code: str, *, transient: bool = False, **detail: Any):
        super().__init__(f"{code} {detail}" if detail else code)
        self.code, self.transient, self.detail = code, transient, detail


class SimClock:
    """Simulated wall clock. A real cell passes a clock that actually sleeps."""

    def __init__(self, now: float = 0.0):
        self.now = float(now)

    def advance(self, dt: float) -> None:
        self.now += max(0.0, float(dt))

    def sleep_until(self, t: float) -> None:
        self.now = max(self.now, float(t))


@dataclass
class FaultPlan:
    """``{"tip_attach": 2}`` fails the next two tip attaches, then behaves."""
    remaining: dict[str, int] = field(default_factory=dict)
    after: dict[str, int] = field(default_factory=dict)  # let this many pass first

    def trip(self, key: str) -> bool:
        if self.after.get(key, 0) > 0:
            self.after[key] -= 1
            return False
        if self.remaining.get(key, 0) > 0:
            self.remaining[key] -= 1
            return True
        return False


class SimLiquidHandler:
    """Electric pipettes over `LabState`, adjudicated by `labrules.pipette`."""

    def __init__(self, state: LabState, clock: SimClock, faults: FaultPlan):
        self.state, self.clock, self.faults = state, clock, faults
        self.pipettes = {k: ElectricPipetteState(spec=s) for k, s in PIPETTE_SPECS.items()}
        self._tip_comp: dict[str, dict[str, float]] = {k: {} for k in PIPETTE_SPECS}

    def _technique(self, pipette: str, **kw: Any) -> Technique:
        # Plunger speed inside each pipette's own envelope: a P20 driven at a
        # P200's speed under-delivers by several percent in the rules model.
        return Technique(speed_ul_s=0.5 * self.pipettes[pipette].spec.aspirate_speed_max_ul_s,
                         **kw)

    def has_tip(self, pipette: str) -> bool:
        return self.pipettes[pipette].tip.attached

    def pick_tip(self, pipette: str) -> None:
        st = self.pipettes[pipette]
        if self.state.tips.get(pipette, 0) <= 0:
            raise DeviceError("tips_exhausted", pipette=pipette)
        # A tip that fails to seat is still spent: it is not put back in the rack.
        self.state.tips[pipette] -= 1
        self.state.tips_used[pipette] = self.state.tips_used.get(pipette, 0) + 1
        self.clock.advance(T_TIP)
        depth = 0.002 if self.faults.trip("tip_attach") else 0.005
        if not attach_tip(st, seat_tip(st.spec, depth_m=depth))["ok"]:
            raise DeviceError("tip_attach_failed", transient=True, pipette=pipette)

    def _well(self, ref: WellRef):
        lw = self.state.labware[ref[0]]
        if lw.location != DECK:
            raise DeviceError("labware_not_on_deck", labware=ref[0], location=lw.location)
        return lw.well(ref[1])

    def aspirate(self, pipette: str, ref: WellRef, volume_ul: float) -> dict[str, Any]:
        st, well = self.pipettes[pipette], self._well(ref)
        before = well.liquid.volume_ul
        rep = aspirate(st, well.liquid, volume_ul=volume_ul, technique=self._technique(pipette))
        self.clock.advance(T_ASPIRATE)
        comp = self._tip_comp[pipette]
        if before > 0:
            for c in list(well.composition):
                moved = well.composition[c] * rep.transferred_ul / before
                well.composition[c] -= moved
                comp[c] = comp.get(c, 0.0) + moved
        if self.faults.trip("crash_after_aspirate"):
            raise RuntimeError("simulated controller crash with liquid in the tip")
        if rep.violations:
            raise DeviceError(rep.violations[0], well="/".join(ref), requested_ul=volume_ul,
                              got_ul=rep.transferred_ul, violations=list(rep.violations))
        return {"ul": rep.transferred_ul, "relative_error": rep.relative_error,
                "within_iso": rep.within_iso}

    def dispense(self, pipette: str, ref: WellRef, *, touches_liquid: bool,
                 source: str = "", step: str = "") -> dict[str, Any]:
        """Empty the tip into a well (blow-out + touch-off).

        ``touches_liquid=False`` is a dispense into an empty well that is not
        mixed afterwards: the tip stays clean, so it may return to its source
        (the standard one-tip distribute). Otherwise the tip now belongs to
        this well and the pipette rules flag any other well it visits.
        """
        st, well = self.pipettes[pipette], self._well(ref)
        last, tip_before = st.tip.last_well_id, st.tip.volume_ul
        rep = dispense(st, well.liquid, blowout=True,
                       technique=self._technique(pipette, touch_off=True))
        self.clock.advance(T_DISPENSE)
        if not touches_liquid:
            st.tip.last_well_id = last
        comp = self._tip_comp[pipette]
        if tip_before > 0:
            for c in list(comp):
                moved = comp[c] * min(1.0, rep.transferred_ul / tip_before)
                comp[c] -= moved
                well.composition[c] = well.composition.get(c, 0.0) + moved
        # The rules model keeps only a cling film in the tip; whatever else did
        # not reach the well is film that leaves with the tip. Account for it.
        self.state.tip_waste_ul += max(0.0, tip_before - rep.transferred_ul - st.tip.volume_ul)
        left = sum(comp.values())
        for c in list(comp):
            comp[c] = comp[c] * st.tip.volume_ul / left if left > 0 else 0.0
        if source:
            well.history.append({"step": step, "from": source,
                                 "ul": round(rep.transferred_ul, 4)})
        if rep.violations:
            raise DeviceError(rep.violations[0], well="/".join(ref),
                              violations=list(rep.violations))
        return {"ul": rep.transferred_ul, "well_ul": well.liquid.volume_ul}

    def mix(self, pipette: str, ref: WellRef, volume_ul: float, cycles: int) -> None:
        for _ in range(cycles):
            self.aspirate(pipette, ref, volume_ul)
            self.dispense(pipette, ref, touches_liquid=True)

    def drop_tip(self, pipette: str) -> None:
        self.state.tip_waste_ul += self.pipettes[pipette].tip.volume_ul
        eject_tip(self.pipettes[pipette])
        self._tip_comp[pipette] = {}
        self.clock.advance(T_DROP)

    def safe(self) -> None:
        """Safe state before a pause: no tip (and no liquid) left on a pipette."""
        for key in self.pipettes:
            if self.has_tip(key):
                self.drop_tip(key)


class SimTransport:
    """Plate mover. The real one is the pick / place / verify / retry stack."""

    def __init__(self, state: LabState, clock: SimClock, faults: FaultPlan):
        self.state, self.clock, self.faults = state, clock, faults

    def move(self, labware: str, dest: str) -> None:
        self.clock.advance(T_TRANSPORT)
        if self.faults.trip("transport"):
            raise DeviceError("grasp_failed", transient=True, labware=labware, dest=dest)
        self.state.labware[labware].location = dest


class SimInstrument:
    kind = ""
    capacity = 1

    def __init__(self, id: str, state: LabState, clock: SimClock, faults: FaultPlan,
                 **cfg: Any):
        self.id, self.state, self.clock, self.faults, self.cfg = id, state, clock, faults, cfg
        self.door_open = False
        self.loaded: list[str] = []
        self.run_end: float | None = None
        self.run_id: str | None = None   # which operation started the last run

    def running(self) -> bool:
        return self.run_end is not None and self.clock.now < self.run_end

    def open(self) -> None:
        if self.running():
            raise DeviceError("interlock_running", instrument=self.id)
        if not self.door_open:
            self.clock.advance(T_DOOR)
        self.door_open = True

    def close(self) -> None:
        if self.door_open:
            self.clock.advance(T_DOOR)
        self.door_open = False

    def load(self, labware: str) -> None:
        if not self.door_open:
            raise DeviceError("door_closed", instrument=self.id)
        if labware not in self.loaded:
            if len(self.loaded) >= self.capacity:
                raise DeviceError("instrument_full", instrument=self.id)
            self.loaded.append(labware)

    def unload(self, labware: str) -> None:
        if not self.door_open:
            raise DeviceError("door_closed", instrument=self.id)
        if labware in self.loaded:
            self.loaded.remove(labware)

    def check(self, params: dict[str, Any]) -> None:
        """Refuse set-points the instrument cannot or must not run."""

    def start(self, params: dict[str, Any], run_id: str | None = None) -> None:
        if self.door_open:
            raise DeviceError("door_open", instrument=self.id)
        if self.running():
            raise DeviceError("already_running", instrument=self.id)
        if not self.loaded:
            raise DeviceError("nothing_loaded", instrument=self.id)
        if self.faults.trip(f"{self.kind}.start"):
            raise DeviceError("start_failed", transient=True, instrument=self.id)
        self.check(params)
        self.run_end = self.clock.now + float(params["duration_s"])
        self.run_id = run_id

    def snapshot(self) -> dict[str, Any]:
        return {"door_open": self.door_open, "loaded": list(self.loaded),
                "run_end": self.run_end, "run_id": self.run_id}

    def restore(self, d: dict[str, Any]) -> None:
        self.door_open, self.loaded, self.run_end = d["door_open"], list(d["loaded"]), d["run_end"]
        self.run_id = d.get("run_id")


def plan_buckets(rotor: RotorSpec, masses_g: dict[str, float]
                 ) -> tuple[dict[str, int], ImbalanceReport]:
    """Best bucket for each plate (exhaustive; a rotor has a handful of buckets)."""
    names = list(masses_g)
    if len(names) > rotor.n_buckets:
        raise DeviceError("instrument_full", plates=len(names), buckets=rotor.n_buckets)
    best: tuple[dict[str, int], ImbalanceReport] | None = None
    for perm in itertools.permutations(range(rotor.n_buckets), len(names)):
        rep = imbalance(rotor, [BucketLoad(b, masses_g[n], label=n)
                                for n, b in zip(names, perm)], apply_seating=False)
        if best is None or rep.equiv_g < best[1].equiv_g - 1e-12:
            best = (dict(zip(names, perm)), rep)
    assert best is not None
    return best


class SimCentrifuge(SimInstrument):
    kind = "centrifuge"

    def __init__(self, *a: Any, **cfg: Any):
        super().__init__(*a, **cfg)
        self.rotor: RotorSpec = A_4_62_MTP
        self.capacity = self.rotor.n_buckets
        self.buckets: dict[str, int] = {}

    def report(self) -> ImbalanceReport:
        return imbalance(self.rotor, [
            BucketLoad(self.buckets[n], self.state.labware[n].mass_g(), label=n)
            for n in self.loaded], apply_seating=False)

    def check(self, params: dict[str, Any]) -> None:
        if params["rpm"] > self.rotor.rated_rpm:
            raise DeviceError("rpm_over_rated", rpm=params["rpm"], rated=self.rotor.rated_rpm)
        rep = self.report()
        if not rep.within_limit:
            raise DeviceError("imbalance", equiv_g=round(rep.equiv_g, 2), limit_g=rep.limit_g)

    def snapshot(self) -> dict[str, Any]:
        return {**super().snapshot(), "buckets": dict(self.buckets)}

    def restore(self, d: dict[str, Any]) -> None:
        super().restore(d)
        self.buckets = dict(d.get("buckets", {}))


class SimIncubator(SimInstrument):
    kind = "incubator"
    capacity = 4

    def check(self, params: dict[str, Any]) -> None:
        lo, hi = self.cfg.get("min_c", 4.0), self.cfg.get("max_c", 60.0)
        if not lo <= params["temperature_c"] <= hi:
            raise DeviceError("temperature_out_of_range", temperature_c=params["temperature_c"],
                              range_c=[lo, hi])


class SimThermocycler(SimInstrument):
    kind = "thermocycler"

    def check(self, params: dict[str, Any]) -> None:
        for stage in params["profile"]:
            if not 4.0 <= stage["temperature_c"] <= 100.0:
                raise DeviceError("temperature_out_of_range",
                                  temperature_c=stage["temperature_c"], range_c=[4.0, 100.0])


class SimPlateReader(SimInstrument):
    """Absorbance = blank + sum(extinction[c] * volume fraction of c).

    A stand-in for the optics, enough to make acceptance criteria depend on
    what the liquid handler actually delivered.
    """
    kind = "reader"

    def start(self, params: dict[str, Any], run_id: str | None = None) -> None:
        super().start({**params, "duration_s": T_READ}, run_id)

    def read(self) -> dict[str, float]:
        if self.faults.trip("reader.read"):
            raise DeviceError("read_failed", transient=True, instrument=self.id)
        ext, blank = self.cfg.get("extinction", {}), self.cfg.get("blank", 0.04)
        lw = self.state.labware[self.loaded[0]]
        return {k: round(blank + sum(e * w.fraction(c) for c, e in ext.items()), 5)
                for k, w in sorted(lw.wells.items()) if w.liquid.volume_ul > 0}


_SIM = {c.kind: c for c in (SimCentrifuge, SimIncubator, SimThermocycler, SimPlateReader)}

DEFAULT_CELL: dict[str, dict[str, Any]] = {
    "centrifuge_1": {"kind": "centrifuge"},
    "incubator_1": {"kind": "incubator"},
    "thermocycler_1": {"kind": "thermocycler"},
    "reader_1": {"kind": "reader"},
}


@dataclass
class Devices:
    config: dict[str, dict[str, Any]]
    clock: SimClock
    liquid: SimLiquidHandler
    transport: SimTransport
    instruments: dict[str, SimInstrument]

    def by_kind(self) -> dict[str, list[str]]:
        out: dict[str, list[str]] = {}
        for iid, inst in self.instruments.items():
            out.setdefault(inst.kind, []).append(iid)
        return out

    def snapshot(self) -> dict[str, Any]:
        return {iid: inst.snapshot() for iid, inst in self.instruments.items()}

    def restore(self, d: dict[str, Any]) -> None:
        for iid, snap in d.items():
            self.instruments[iid].restore(snap)


def validate_cell(config: Any) -> dict[str, dict[str, Any]]:
    if not isinstance(config, dict) or not config:
        raise ValueError("cell config must be a non-empty object")
    for iid, cfg in config.items():
        if not isinstance(cfg, dict) or cfg.get("kind") not in _SIM:
            raise ValueError(f"cell '{iid}': 'kind' must be one of {sorted(_SIM)}")
    return config


def make_sim_devices(state: LabState, clock: SimClock | None = None,
                     config: dict[str, dict[str, Any]] | None = None,
                     faults: FaultPlan | dict[str, int] | None = None) -> Devices:
    clock = clock or SimClock()
    config = validate_cell(config or DEFAULT_CELL)
    if not isinstance(faults, FaultPlan):
        faults = FaultPlan(dict(faults or {}))
    instruments = {
        iid: _SIM[cfg["kind"]](iid, state, clock, faults,
                               **{k: v for k, v in cfg.items() if k != "kind"})
        for iid, cfg in config.items()}
    return Devices(config, clock, SimLiquidHandler(state, clock, faults),
                   SimTransport(state, clock, faults), instruments)
