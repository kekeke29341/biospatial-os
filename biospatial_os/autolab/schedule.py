"""Scheduler: when each step runs, on which instrument, without collisions.

One arm, a few instruments, plates that can only be in one place. An incubation
does not hold the arm, so work on another plate fits inside it; an unload that
finds the arm busy leaves the plate in the instrument longer than the protocol
asked. Both are decided here, before anything moves, so a plan that would
over-incubate a plate or miss a ``max_delay_s`` window is rejected at pre-flight
instead of being discovered at 3 a.m.

The algorithm is a serial schedule: steps in protocol order, each at the
earliest time its dependencies, plates and instrument allow, with the arm
filling gaps in its own calendar. It is not optimal. It is deterministic.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from .devices import (
    T_ASPIRATE, T_DISPENSE, T_DOOR, T_DROP, T_MIX_CYCLE, T_READ, T_TIP, T_TRANSPORT,
)
from .protocol import INSTRUMENT_KIND, Protocol, Step


@dataclass(frozen=True)
class Slot:
    step_id: str
    phase: str            # liquid | wait | load | run | unload
    start: float
    end: float
    instrument: str | None = None


@dataclass
class Schedule:
    slots: list[Slot] = field(default_factory=list)
    issues: list[dict[str, Any]] = field(default_factory=list)

    @property
    def makespan_s(self) -> float:
        return max((s.end for s in self.slots), default=0.0)

    def ordered(self) -> list[Slot]:
        return sorted(self.slots, key=lambda s: s.start)  # stable: ties keep plan order

    def window(self, step_id: str) -> tuple[float, float]:
        mine = [s for s in self.slots if s.step_id == step_id]
        return min(s.start for s in mine), max(s.end for s in mine)


def liquid_duration(step: Step) -> float:
    p = step.params
    if step.kind == "mix":
        return len(p["wells"]) * (T_TIP + p["cycles"] * T_MIX_CYCLE + T_DROP)
    n = len(p["pairs"])
    tips = 1 if p["new_tip"] == "once" else n
    return n * (T_ASPIRATE + T_DISPENSE + p["mix_cycles"] * T_MIX_CYCLE) + tips * (T_TIP + T_DROP)


def handling_duration(step: Step) -> float:
    """Door open, move every plate, door closed."""
    return len(step.params["labware"]) * T_TRANSPORT + 2 * T_DOOR


def _fit(busy: list[tuple[float, float]], earliest: float, dur: float) -> float:
    t = earliest
    for s, e in sorted(busy):
        if t + dur <= s:
            break
        t = max(t, e)
    return t


def build_schedule(protocol: Protocol, instruments: dict[str, list[str]]) -> Schedule:
    """`instruments` maps a kind ('incubator') to the ids available in the cell."""
    sched = Schedule()
    arm: list[tuple[float, float]] = []
    free: dict[str, float] = {}          # labware / instrument id -> free from
    done: dict[str, float] = {}          # step id -> end

    for step in protocol.steps:
        ready = max((done[a] for a in step.after), default=0.0)
        t0 = max([ready] + [free.get(lw, 0.0) for lw in step.labware])

        if step.kind == "wait":
            start, end = ready, ready + step.params["duration_s"]
            begins = start
            sched.slots.append(Slot(step.id, "wait", start, end))
        elif step.kind in ("transfer", "mix"):
            dur = liquid_duration(step)
            start = _fit(arm, t0, dur)
            end = start + dur
            arm.append((start, end))
            begins = start
            sched.slots.append(Slot(step.id, "liquid", start, end))
        else:
            kind = INSTRUMENT_KIND[step.kind]
            ids = instruments.get(kind, [])
            if not ids:
                sched.issues.append({"code": "no_instrument", "step": step.id, "kind": kind})
                done[step.id] = ready
                continue
            inst = min(ids, key=lambda i: free.get(i, 0.0))
            handle = handling_duration(step)
            run = T_READ if step.kind == "read" else step.params["duration_s"]
            start = _fit(arm, max(t0, free.get(inst, 0.0)), handle)
            arm.append((start, start + handle))
            begins = start + handle       # the instrument starts once it is loaded
            run_end = begins + run
            unload = _fit(arm, run_end, handle)
            end = unload + handle
            arm.append((unload, end))
            free[inst] = end
            sched.slots += [Slot(step.id, "load", start, start + handle, inst),
                            Slot(step.id, "run", start + handle, run_end, inst),
                            Slot(step.id, "unload", unload, end, inst)]
            limit = step.params.get("max_overrun_s")
            if limit is not None and unload - run_end > limit + 1e-9:
                sched.issues.append({"code": "overrun", "step": step.id,
                                     "overrun_s": unload - run_end, "max_overrun_s": limit})

        for lw in step.labware:
            free[lw] = end
        done[step.id] = end
        # max_delay_s: dependencies finished -> this step's liquid moves / instrument starts.
        if step.max_delay_s is not None and step.after and begins - ready > step.max_delay_s + 1e-9:
            sched.issues.append({"code": "max_delay_exceeded", "step": step.id,
                                 "delay_s": begins - ready, "max_delay_s": step.max_delay_s})
    return sched
