"""Experiment runner: pre-flight, execute, recover, checkpoint, resume, decide.

The loop an unattended run needs around the devices:

1. **Pre-flight.** Schedule the protocol, count consumables, then execute the
   whole thing on a copy of the lab state with fault-free simulated devices.
   A run that would run out of buffer in step 14, overflow a well, spin an
   unbalanced rotor or over-incubate a plate is refused before anything moves.
   `run()` will not start without a passing pre-flight.
2. **Execute** the scheduled phases in order. Each atomic operation is audited.
3. **Recover.** A transient device error is retried a bounded number of times.
   Anything else drops tips, writes a checkpoint and **pauses for a person**;
   the runner never guesses its way past a refusal.
4. **Checkpoint** after every operation (atomic file replace): lab state,
   instrument state, clock, results, the audit chain head.
5. **Resume** from the checkpoint. An operation that was interrupted mid-way
   and is not idempotent (liquid already left a well) needs an explicit
   ``redo`` or ``skip`` from whoever inspected the bench.
6. **Decide** from the acceptance criteria: accept / repeat / escalate.
"""
from __future__ import annotations

import copy
import json
import os
from dataclasses import dataclass, field
from typing import Any, Callable

from ..compliance.audit import AuditLog
from .devices import DeviceError, Devices, SimCentrifuge, SimClock, make_sim_devices, plan_buckets
from .protocol import Protocol, Step
from .qc import evaluate
from .schedule import Schedule, Slot, build_schedule
from .state import DECK, LabState

CHECKPOINT_VERSION = 1


class ResumeError(RuntimeError):
    """The checkpoint cannot be resumed as asked."""


class _Pause(Exception):
    def __init__(self, reason: dict[str, Any]):
        super().__init__(reason.get("code", "pause"))
        self.reason = reason


@dataclass
class PreflightReport:
    ok: bool
    issues: list[dict[str, Any]] = field(default_factory=list)
    warnings: list[dict[str, Any]] = field(default_factory=list)
    makespan_s: float = 0.0
    tips_needed: dict[str, int] = field(default_factory=dict)
    predicted_volumes: dict[str, float] = field(default_factory=dict)
    predicted_qc: dict[str, Any] | None = None

    def to_dict(self) -> dict[str, Any]:
        return dict(self.__dict__)


@dataclass
class RunResult:
    status: str                       # completed | paused | rejected
    preflight: PreflightReport | None = None
    reads: dict[str, dict[str, float]] = field(default_factory=dict)
    deviations: list[dict[str, Any]] = field(default_factory=list)
    qc: dict[str, Any] | None = None
    pause: dict[str, Any] | None = None
    elapsed_s: float = 0.0
    retries: int = 0

    @property
    def decision(self) -> str | None:
        return self.qc["decision"] if self.qc else None


class ExperimentRunner:
    def __init__(self, protocol: Protocol, state: LabState | None = None,
                 devices: Devices | None = None, *, audit: AuditLog | None = None,
                 checkpoint_path: str | None = None, max_retries: int = 2,
                 notifier: Callable[[dict[str, Any]], None] | None = None):
        self.protocol = protocol
        self.state = state if state is not None else LabState.from_protocol(protocol)
        self.devices = devices if devices is not None else make_sim_devices(self.state)
        if self.devices.liquid.state is not self.state:
            raise ValueError("devices must operate on the runner's LabState")
        self.clock = self.devices.clock
        self.audit = audit if audit is not None else AuditLog(None)
        self.checkpoint_path = checkpoint_path
        self.max_retries = max_retries
        self.notifier = notifier
        self.schedule: Schedule = build_schedule(protocol, self.devices.by_kind())
        self.completed: set[str] = set()
        self.in_progress: str | None = None
        self.reads: dict[str, dict[str, float]] = {}
        self.deviations: list[dict[str, Any]] = []
        self.actual: dict[str, dict[str, float]] = {}
        self.retries = 0
        self._preflight: PreflightReport | None = None
        self._resumed = False

    # --- pre-flight -----------------------------------------------------------
    def preflight(self) -> PreflightReport:
        rep = PreflightReport(ok=False, makespan_s=self.schedule.makespan_s,
                              tips_needed=self.protocol.tips_needed())
        rep.issues += self.schedule.issues
        # After a resume part of the plan is already spent; the dry run below
        # still catches a shortage, it just names the step instead of the total.
        for pipette, need in ({} if self._resumed else rep.tips_needed).items():
            have = self.state.tips.get(pipette, 0)
            if need > have:
                rep.issues.append({"code": "tips_short", "pipette": pipette,
                                   "need": need, "have": have})
            elif need == have:
                rep.warnings.append({"code": "no_spare_tips", "pipette": pipette,
                                     "note": "one failed tip seat would stop the run"})
        if not rep.issues:
            # Dry run: same executor, a copy of the state, fault-free devices.
            twin_state = copy.deepcopy(self.state)
            twin = ExperimentRunner(
                self.protocol, twin_state,
                make_sim_devices(twin_state, SimClock(self.clock.now), self.devices.config),
                max_retries=0)
            twin.devices.restore(self.devices.snapshot())
            twin.completed = set(self.completed)
            twin.reads = dict(self.reads)
            twin.actual = copy.deepcopy(self.actual)
            try:
                twin._execute()
                rep.predicted_volumes = twin_state.volumes()
                rep.warnings += twin._warnings
                if self.protocol.acceptance:
                    rep.predicted_qc = evaluate(self.protocol.acceptance, twin.reads, [])
            except _Pause as p:
                rep.issues.append({**p.reason, "found_by": "dry_run"})
        rep.ok = not rep.issues
        self._preflight = rep
        self.audit.log("preflight", ok=rep.ok, issues=rep.issues, warnings=rep.warnings,
                       makespan_s=rep.makespan_s, protocol_digest=self.protocol.digest())
        return rep

    # --- execution ------------------------------------------------------------
    _warnings: list[dict[str, Any]]

    def run(self) -> RunResult:
        rep = self.preflight()
        if not rep.ok:
            self.audit.log("experiment_rejected", issues=rep.issues)
            return RunResult(status="rejected", preflight=rep)
        self.audit.log("experiment_resume" if self._resumed else "experiment_start",
                       name=self.protocol.name, protocol_digest=self.protocol.digest(),
                       completed_ops=len(self.completed))
        try:
            self._execute()
        except _Pause as p:
            try:
                self.devices.liquid.safe()
            except Exception as exc:  # safe state is best effort; say so
                p.reason["safe_state_error"] = repr(exc)
            self.audit.log("experiment_paused", **p.reason)
            self._checkpoint("paused", pause=p.reason)
            if self.notifier:
                self.notifier(p.reason)
            return RunResult(status="paused", preflight=rep, reads=self.reads,
                             deviations=self.deviations, pause=p.reason,
                             elapsed_s=self.clock.now, retries=self.retries)
        qc = evaluate(self.protocol.acceptance, self.reads, self.deviations)
        self.audit.log("experiment_complete", decision=qc["decision"], qc=qc,
                       deviations=self.deviations, elapsed_s=self.clock.now,
                       tips_used=self.state.tips_used)
        self._checkpoint("completed")
        return RunResult(status="completed", preflight=rep, reads=self.reads,
                         deviations=self.deviations, qc=qc, elapsed_s=self.clock.now,
                         retries=self.retries)

    def _execute(self) -> None:
        self._warnings = []
        for slot in self.schedule.ordered():
            step = self.protocol.step(slot.step_id)
            if slot.phase != "unload":      # an unload waits for its instrument instead
                self.clock.sleep_until(slot.start)
            if slot.phase in ("liquid", "wait", "run"):
                self._mark_start(step)
            getattr(self, f"_phase_{slot.phase}")(step, slot)
            if slot.phase in ("liquid", "wait", "unload"):
                self.actual.setdefault(step.id, {}).setdefault("end", self.clock.now)

    def _mark_start(self, step: Step) -> None:
        """Liquid starts moving / the instrument is about to start: check max_delay_s.

        Measured here rather than at load, so a slow or retried plate move
        counts against the window, as it does for the sample.
        """
        if step.id in self.actual:
            return
        self.actual[step.id] = {"start": self.clock.now}
        ends = [self.actual[a]["end"] for a in step.after if "end" in self.actual.get(a, {})]
        if step.max_delay_s is not None and ends:
            delay = self.clock.now - max(ends)
            if delay > step.max_delay_s + 1e-9:
                self._deviate("max_delay_exceeded", step.id, delay_s=delay,
                              max_delay_s=step.max_delay_s)

    def _deviate(self, code: str, step_id: str, **detail: Any) -> None:
        rec = {"code": code, "step": step_id, **detail}
        self.deviations.append(rec)
        self.audit.log("deviation", **rec)

    def _attempt(self, op: str, fn: Callable[[], dict[str, Any] | None]) -> None:
        """Run one atomic operation with bounded retry; checkpoint around it."""
        if op in self.completed:
            return
        self.in_progress = op
        self._checkpoint("running")
        tries = 0
        while True:
            try:
                detail = fn() or {}
                break
            except DeviceError as exc:
                tries += 1
                reason = {"op": op, "code": exc.code, "detail": exc.detail, "attempt": tries}
                if exc.transient and tries <= self.max_retries:
                    self.retries += 1
                    self.audit.log("retry", **reason)
                    continue
                raise _Pause({**reason, "transient": exc.transient}) from exc
        self.audit.log("op", op=op, t=self.clock.now, attempts=tries + 1, **detail)
        self.completed.add(op)
        self.in_progress = None
        self._checkpoint("running")

    # --- phases ---------------------------------------------------------------
    def _phase_wait(self, step: Step, slot: Slot) -> None:
        self.clock.sleep_until(self.actual[step.id]["start"] + step.params["duration_s"])

    def _phase_liquid(self, step: Step, slot: Slot) -> None:
        p, liquid = step.params, self.devices.liquid
        pipette = p["pipette"]
        if step.kind == "mix":
            for i, ref in enumerate(p["wells"]):
                def do_mix(ref=ref) -> dict[str, Any]:
                    if not liquid.has_tip(pipette):
                        liquid.pick_tip(pipette)
                    liquid.mix(pipette, ref, p["volume_ul"], p["cycles"])
                    liquid.drop_tip(pipette)
                    return {"mix": "/".join(ref)}
                self._attempt(f"{step.id}#{i}", do_mix)
            return
        last = len(p["pairs"]) - 1
        for i, (src, dst) in enumerate(p["pairs"]):
            def do_pair(i=i, src=src, dst=dst) -> dict[str, Any]:
                if not liquid.has_tip(pipette):   # first pair, 'always', or after a resume
                    liquid.pick_tip(pipette)
                wet = p["mix_cycles"] > 0 or self.state.well(dst).liquid.volume_ul > 1e-9
                a = liquid.aspirate(pipette, src, p["volume_ul"])
                d = liquid.dispense(pipette, dst, touches_liquid=wet,
                                    source="/".join(src), step=step.id)
                if p["mix_cycles"]:
                    liquid.mix(pipette, dst, p["volume_ul"], p["mix_cycles"])
                if p["new_tip"] == "always" or i == last:
                    liquid.drop_tip(pipette)
                error = d["ul"] / p["volume_ul"] - 1.0       # delivered vs requested
                if not a["within_iso"]:
                    self._warnings.append({"code": "outside_iso", "step": step.id,
                                           "well": "/".join(dst), "pipette": pipette,
                                           "relative_error": round(error, 6)})
                return {"src": "/".join(src), "dst": "/".join(dst), "pipette": pipette,
                        "ul": round(d["ul"], 4), "relative_error": round(error, 6)}
            self._attempt(f"{step.id}#{i}", do_pair)

    def _phase_load(self, step: Step, slot: Slot) -> None:
        inst = self.devices.instruments[slot.instrument]
        names = step.params["labware"]

        def do_load() -> dict[str, Any]:
            detail: dict[str, Any] = {"instrument": inst.id, "labware": names}
            if isinstance(inst, SimCentrifuge):
                # Refuse an unbalanced load before any plate leaves the deck.
                masses = {n: self.state.labware[n].mass_g() for n in names}
                buckets, rep = plan_buckets(inst.rotor, masses)
                if not rep.within_limit:
                    raise DeviceError("imbalance", equiv_g=round(rep.equiv_g, 2),
                                      limit_g=rep.limit_g, masses_g=masses,
                                      hint="add a counterweight plate of matching mass")
                inst.buckets = buckets
                detail.update(buckets=buckets, imbalance_g=round(rep.equiv_g, 3))
            inst.open()
            for n in names:
                if self.state.labware[n].location != inst.id:
                    self.devices.transport.move(n, inst.id)
                inst.load(n)
            inst.close()
            return detail
        self._attempt(f"{step.id}:load", do_load)

    def _phase_run(self, step: Step, slot: Slot) -> None:
        inst = self.devices.instruments[slot.instrument]
        op = f"{step.id}:run"

        def do_run() -> dict[str, Any]:
            if inst.run_id != op:         # started before a crash: never start it twice
                inst.start(step.params, run_id=op)
            detail = {"instrument": inst.id, "run_end": inst.run_end}
            if step.kind == "read":
                self.clock.sleep_until(inst.run_end)
                self.reads[step.id] = inst.read()
                detail["wells_read"] = len(self.reads[step.id])
            return detail
        self._attempt(op, do_run)

    def _phase_unload(self, step: Step, slot: Slot) -> None:
        inst = self.devices.instruments[slot.instrument]

        def do_unload() -> dict[str, Any]:
            self.clock.sleep_until(max(slot.start, inst.run_end or 0.0))
            overrun = self.clock.now - (inst.run_end or self.clock.now)
            limit = step.params.get("max_overrun_s")
            if limit is not None and overrun > limit + 1e-9 \
                    and not any(d["step"] == step.id and d["code"] == "overrun"
                                for d in self.deviations):
                self._deviate("overrun", step.id, overrun_s=overrun, max_overrun_s=limit)
            inst.open()
            for n in step.params["labware"]:
                if self.state.labware[n].location != DECK:
                    self.devices.transport.move(n, DECK)
                inst.unload(n)
            inst.close()
            return {"instrument": inst.id, "overrun_s": round(overrun, 3)}
        self._attempt(f"{step.id}:unload", do_unload)

    # --- checkpoint / resume --------------------------------------------------
    def _checkpoint(self, status: str, pause: dict[str, Any] | None = None) -> None:
        if not self.checkpoint_path:
            return
        data = {
            "version": CHECKPOINT_VERSION, "status": status,
            "protocol_digest": self.protocol.digest(), "cell": self.devices.config,
            "clock": self.clock.now, "completed": sorted(self.completed),
            "in_progress": self.in_progress, "pause": pause,
            "state": self.state.to_dict(), "devices": self.devices.snapshot(),
            "reads": self.reads, "deviations": self.deviations, "actual": self.actual,
            "retries": self.retries, "audit_head": self.audit.last_hash,
        }
        tmp = self.checkpoint_path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as fh:
            json.dump(data, fh)
            fh.flush()
            os.fsync(fh.fileno())
        os.replace(tmp, self.checkpoint_path)

    @classmethod
    def resume(cls, protocol: Protocol, checkpoint_path: str, *,
               audit_path: str | None = None, audit_key: str | bytes | None = None,
               in_progress: str = "ask", faults: dict[str, int] | None = None,
               restock: dict[str, int] | None = None,
               devices_factory: Callable[[LabState, SimClock, dict], Devices] | None = None,
               **kw: Any) -> "ExperimentRunner":
        """Rebuild a runner from a checkpoint.

        ``in_progress`` decides an operation that was interrupted mid-way:
        ``"ask"`` (default) raises `ResumeError` unless the operation is
        idempotent; ``"redo"`` runs it again; ``"skip"`` marks it done. Only a
        person who looked at the bench can know which is right for a transfer.
        ``restock`` adds tips a person put on the deck while the run was paused.
        """
        if in_progress not in ("ask", "redo", "skip"):
            raise ValueError("in_progress must be ask|redo|skip")
        with open(checkpoint_path, encoding="utf-8") as fh:
            cp = json.load(fh)
        if cp.get("version") != CHECKPOINT_VERSION:
            raise ResumeError(f"unsupported checkpoint version {cp.get('version')!r}")
        if cp["protocol_digest"] != protocol.digest():
            raise ResumeError("checkpoint belongs to a different protocol")
        if cp["status"] == "completed":
            raise ResumeError("run already completed")
        if audit_path:
            _check_audit(audit_path, audit_key, cp["audit_head"])

        state = LabState.from_dict(cp["state"])
        clock = SimClock(cp["clock"])
        devices = devices_factory(state, clock, cp["cell"]) if devices_factory \
            else make_sim_devices(state, clock, cp["cell"], faults)
        devices.restore(cp["devices"])
        runner = cls(protocol, state, devices,
                     audit=AuditLog(audit_path, key=audit_key),
                     checkpoint_path=checkpoint_path, **kw)
        runner.completed = set(cp["completed"])
        runner.reads, runner.deviations = cp["reads"], cp["deviations"]
        runner.actual, runner.retries = cp["actual"], cp["retries"]
        runner._resumed = True
        for pipette, n in (restock or {}).items():
            if pipette not in state.tips or isinstance(n, bool) or not isinstance(n, int) or n < 0:
                raise ResumeError(f"bad restock entry {pipette!r}: {n!r}")
            state.tips[pipette] += n
            runner.audit.log("restock", pipette=pipette, added=n, now=state.tips[pipette])

        op = cp["in_progress"]
        decision = None
        if op is not None:
            idempotent = "#" not in op   # load / run / unload re-check device state
            if in_progress == "skip":
                runner.completed.add(op)
                decision = "skip"
            elif in_progress == "redo" or idempotent:
                decision = "redo"
            else:
                raise ResumeError(
                    f"operation {op!r} was interrupted and may have moved liquid; "
                    "inspect the bench, then resume with in_progress='redo' or 'skip'")
            runner._deviate("resumed_in_progress", op.split("#")[0].split(":")[0],
                            op=op, decision=decision)
        runner.audit.log("resume_loaded", previous_chain_head=cp["audit_head"],
                         in_progress=op, decision=decision, pause=cp.get("pause"))
        return runner


def _check_audit(path: str, key: str | bytes | None, head: str) -> None:
    """The log must verify, and must still contain the record the checkpoint saw."""
    ok, bad = AuditLog.verify(path, key=key)
    if not ok:
        raise ResumeError(f"audit log fails verification at line {bad}")
    with open(path, encoding="utf-8") as fh:
        if not any(json.loads(line).get("hash") == head for line in fh if line.strip()):
            raise ResumeError("audit log is missing the record the checkpoint was taken at "
                              "(truncated or replaced)")
