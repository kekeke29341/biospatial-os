"""Unattended-experiment layer: every gate is exercised on its failing side too.

A pre-flight that never rejects, a retry that never fires and a resume that
never refuses are not evidence, so each test below either injects the fault or
breaks the protocol and checks the layer says no.
"""
from __future__ import annotations

import copy
import json

import pytest

from biospatial_os.app import run_experiment
from biospatial_os.autolab import (
    DeviceError, ExperimentRunner, FaultPlan, LabState, ProtocolError, ResumeError,
    build_schedule, evaluate, load_protocol, make_sim_devices, plan_buckets,
)
from biospatial_os.autolab.protocol import expand_wells
from biospatial_os.compliance.audit import AuditLog
from biospatial_os.labrules.rotor import A_4_62_MTP

PROTOCOL_PATH = "experiments/protocols/dye_serial_dilution.json"
CELL = {
    "centrifuge_1": {"kind": "centrifuge"},
    "incubator_1": {"kind": "incubator"},
    "thermocycler_1": {"kind": "thermocycler"},
    "reader_1": {"kind": "reader", "extinction": {"dye": 2.0}},
}


def base() -> dict:
    with open(PROTOCOL_PATH, encoding="utf-8") as fh:
        return json.load(fh)


def edit(**changes) -> dict:
    d = base()
    d.update(changes)
    return d


def step(d: dict, sid: str) -> dict:
    return next(s for s in d["steps"] if s["id"] == sid)


def make(data: dict | None = None, *, faults=None, cell=CELL, tmp_path=None, **kw):
    proto = load_protocol(data or base())
    state = LabState.from_protocol(proto)
    if tmp_path is not None:
        kw.setdefault("audit", AuditLog(str(tmp_path / "audit.jsonl")))
        kw.setdefault("checkpoint_path", str(tmp_path / "ckpt.json"))
    return ExperimentRunner(proto, state, make_sim_devices(state, config=cell, faults=faults), **kw)


def events(runner, name):
    return [e for e in runner.audit.events if e["event"] == name]


# --- step 1: protocol ---------------------------------------------------------
def test_protocol_loads_and_is_identified():
    proto = load_protocol(base())
    assert [s.kind for s in proto.steps] == ["transfer"] * 3 + ["centrifuge", "incubate", "read"]
    assert proto.tips_needed() == {"p200": 9}          # 1 (once) + 1 + 7
    assert proto.step("dilute").after == ("stock",)    # default: after the previous step
    changed = base()
    step(changed, "spin")["rpm"] = 1001
    assert load_protocol(changed).digest() != proto.digest()


def test_expand_wells_rectangle_row_major():
    lw = load_protocol(base()).labware
    assert expand_wells("plate/A11:B12", lw, "t") == [
        ("plate", "A11"), ("plate", "A12"), ("plate", "B11"), ("plate", "B12")]


def _bad(mut):
    d = base()
    mut(d)
    return d


@pytest.mark.parametrize("mut", [
    lambda d: step(d, "spin").update(kind="shake"),                 # unknown kind
    lambda d: step(d, "spin").update(params={"x": 1}),              # smuggled key
    lambda d: step(d, "stock").update(volume_ul=float("nan")),
    lambda d: step(d, "stock").update(volume_ul=True),
    lambda d: step(d, "stock").update(volume_ul=0.5),               # no pipette covers it
    lambda d: step(d, "stock").update(dest="ghost/A1"),
    lambda d: step(d, "stock").update(dest="plate/A13"),            # outside the plate
    lambda d: step(d, "stock").update(dest="plate/B2:A1"),          # reversed range
    lambda d: step(d, "stock").update(dest="res/A2"),               # source == dest
    lambda d: step(d, "buffer").update(after=["od"]),               # forward dependency
    lambda d: step(d, "stock").update(id="buffer"),                 # duplicate id
    lambda d: step(d, "spin").update(labware=["plate", "res_tubes"]),
    lambda d: step(d, "incubate").update(duration_s=1e12),
    lambda d: d["initial"][0].update(volume_ul=50000),              # over well capacity
    lambda d: d["tips"].update(p5000=1),
    lambda d: d["acceptance"][0].update(read="spin"),               # not a read step
    lambda d: d["acceptance"][0].update(wells="res/A1"),            # not the plate read
    lambda d: d.update(notes="free text"),
])
def test_protocol_rejects_fail_closed(mut):
    with pytest.raises(ProtocolError):
        load_protocol(_bad(mut))


def test_tube_rack_cannot_enter_an_instrument():
    d = base()
    d["labware"]["tubes"] = {"type": "tube_rack_24"}
    step(d, "spin")["labware"] = ["plate", "tubes"]
    with pytest.raises(ProtocolError, match="not an SBS plate"):
        load_protocol(d)


# --- step 2: pre-flight -------------------------------------------------------
def test_preflight_passes_and_predicts_the_outcome():
    r = make()
    rep = r.preflight()
    assert rep.ok and not rep.issues
    assert rep.makespan_s == r.schedule.makespan_s > 600
    assert rep.predicted_qc["decision"] == "accept"
    assert rep.predicted_volumes["plate/A8"] == pytest.approx(200.0, rel=0.02)
    # The dry run used a copy: nothing on the real bench moved.
    assert r.state.volumes()["res/A1"] == 5000.0 and r.state.tips == {"p200": 24}
    assert all(lw.location == "deck" for lw in r.state.labware.values())


def _issue_codes(data, cell=CELL):
    return [i["code"] for i in make(data, cell=cell).preflight().issues]


def test_preflight_catches_reagent_shortfall_at_the_step_it_bites():
    d = base()
    d["initial"][0]["volume_ul"] = 450          # 8 x 100 uL of buffer are needed
    rep = make(d).preflight()
    assert not rep.ok
    (issue,) = rep.issues
    assert issue["code"] == "well_empty" and issue["op"] == "buffer#4"
    assert issue["found_by"] == "dry_run"


def test_preflight_catches_tip_shortfall_and_warns_on_zero_spare():
    assert _issue_codes(edit(tips={"p200": 8})) == ["tips_short"]
    rep = make(edit(tips={"p200": 9})).preflight()
    assert rep.ok and rep.warnings[0]["code"] == "no_spare_tips"


def test_preflight_catches_overflow():
    d = base()
    d["initial"].append({"well": "plate/A1", "contents": "buffer", "volume_ul": 150})
    assert _issue_codes(d) == ["well_overflow"]


def test_preflight_refuses_unbalanced_rotor_and_overspeed():
    d = base()
    step(d, "spin")["labware"] = ["plate"]      # ~50 g against an empty bucket
    rep = make(d).preflight()
    assert [i["code"] for i in rep.issues] == ["imbalance"]
    assert rep.issues[0]["detail"]["equiv_g"] > A_4_62_MTP.max_imbalance_g
    d = base()
    step(d, "spin")["rpm"] = 6000
    assert _issue_codes(d) == ["rpm_over_rated"]


def test_preflight_refuses_missing_instrument_and_bad_setpoint():
    no_reader = {k: v for k, v in CELL.items() if v["kind"] != "reader"}
    assert _issue_codes(base(), cell=no_reader) == ["no_instrument"]
    d = base()
    step(d, "incubate")["temperature_c"] = 80
    assert _issue_codes(d) == ["temperature_out_of_range"]


def test_one_tip_distribute_is_clean_only_into_empty_wells():
    d = base()
    d["steps"] = d["steps"][:1]
    d["acceptance"] = []
    assert make(d).preflight().ok               # empty wells: tip never touches liquid
    d["initial"].append({"well": "plate/A2:A3", "contents": "dye", "volume_ul": 50})
    rep = make(d).preflight()                   # wet wells, then back to the reservoir
    assert [i["code"] for i in rep.issues] == ["tip_reuse_contamination"]
    step(d, "buffer")["new_tip"] = "always"
    assert make(d).preflight().ok


def test_run_refuses_to_start_without_a_passing_preflight():
    d = base()
    step(d, "spin")["labware"] = ["plate"]
    r = make(d)
    res = r.run()
    assert res.status == "rejected" and res.decision is None
    assert r.state.volumes()["res/A1"] == 5000.0 and not r.completed
    assert events(r, "experiment_rejected") and not events(r, "op")


# --- step 3: scheduling -------------------------------------------------------
TWO_PLATES = {
    "name": "two plates",
    "labware": {"res": {"type": "reservoir_12"}, "p1": {"type": "plate_96"},
                "p2": {"type": "plate_96"}},
    "initial": [{"well": "res/A1", "contents": "buffer", "volume_ul": 9000}],
    "tips": {"p200": 96},
    "steps": [
        {"id": "fill1", "kind": "transfer", "source": "res/A1", "dest": "p1/A1:A4",
         "volume_ul": 100},
        {"id": "inc1", "kind": "incubate", "labware": "p1", "temperature_c": 37,
         "duration_s": 600, "max_overrun_s": 30},
        {"id": "fill2", "kind": "transfer", "source": "res/A1", "dest": "p2/A1:A12",
         "volume_ul": 100, "after": []},
    ],
}


def test_scheduler_overlaps_other_plates_with_an_incubation():
    proto = load_protocol(TWO_PLATES)
    sched = build_schedule(proto, {"incubator": ["incubator_1"]})
    assert not sched.issues
    run = next(s for s in sched.slots if s.step_id == "inc1" and s.phase == "run")
    fill2 = sched.window("fill2")
    assert run.start <= fill2[0] and fill2[1] <= run.end      # inside the incubation
    serial = copy.deepcopy(TWO_PLATES)
    serial["steps"][2].pop("after")
    assert sched.makespan_s < build_schedule(
        load_protocol(serial), {"incubator": ["incubator_1"]}).makespan_s
    # And the overlapped plan really executes on its plan, with no collision.
    r = make(TWO_PLATES)
    res = r.run()
    assert res.status == "completed" and res.elapsed_s == sched.makespan_s
    assert not res.deviations


def test_scheduler_rejects_a_plan_that_would_over_incubate():
    d = copy.deepcopy(TWO_PLATES)
    # The arm is committed to a long transfer exactly when p1 is due out.
    d["steps"] = [
        {"id": "w", "kind": "wait", "duration_s": 100, "after": []},
        {"id": "fill2", "kind": "transfer", "source": "res/A1", "dest": "p2/A1:A12",
         "volume_ul": 100, "after": ["w"]},
        {"id": "inc1", "kind": "incubate", "labware": "p1", "temperature_c": 37,
         "duration_s": 100, "max_overrun_s": 10, "after": []},
    ]
    r = make(d)
    (issue,) = r.schedule.issues
    assert issue["code"] == "overrun" and issue["overrun_s"] > 10
    assert r.run().status == "rejected"


def test_scheduler_rejects_a_missed_max_delay_window():
    d = base()
    step(d, "od")["max_delay_s"] = 20           # one plate move alone takes longer
    assert _issue_codes(d) == ["max_delay_exceeded"]


# --- step 4: devices ----------------------------------------------------------
def test_instrument_interlocks_refuse():
    state = LabState.from_protocol(load_protocol(base()))
    dev = make_sim_devices(state, config=CELL)
    inc = dev.instruments["incubator_1"]
    with pytest.raises(DeviceError, match="door_closed"):
        inc.load("plate")
    inc.open()
    inc.load("plate")
    with pytest.raises(DeviceError, match="door_open"):
        inc.start({"temperature_c": 37, "duration_s": 60})
    inc.close()
    inc.start({"temperature_c": 37, "duration_s": 60})
    with pytest.raises(DeviceError, match="interlock_running"):
        inc.open()
    dev.clock.advance(60)
    inc.open()                                   # finished: door releases


def test_pipette_refuses_a_plate_that_is_not_on_the_deck():
    state = LabState.from_protocol(load_protocol(base()))
    dev = make_sim_devices(state, config=CELL)
    dev.transport.move("res", "incubator_1")
    dev.liquid.pick_tip("p200")
    with pytest.raises(DeviceError, match="labware_not_on_deck"):
        dev.liquid.aspirate("p200", ("res", "A1"), 100)


def test_plan_buckets_puts_equal_plates_opposite():
    buckets, rep = plan_buckets(A_4_62_MTP, {"a": 80.0, "b": 80.0})
    assert abs(buckets["a"] - buckets["b"]) == 2 and rep.equiv_g < 1e-6
    _, rep3 = plan_buckets(A_4_62_MTP, {"a": 80.0, "b": 80.0, "c": 80.0})
    assert rep3.equiv_g == pytest.approx(80.0) and not rep3.within_limit


def test_fault_plan_counts_down():
    f = FaultPlan({"x": 2})
    assert [f.trip("x"), f.trip("x"), f.trip("x"), f.trip("y")] == [True, True, False, False]


# --- step 5: execution, recovery, resume --------------------------------------
def test_nominal_run_lands_on_plan_and_conserves_liquid(tmp_path):
    r = make(tmp_path=tmp_path)
    res = r.run()
    assert (res.status, res.decision, res.retries) == ("completed", "accept", 0)
    assert res.elapsed_s == r.schedule.makespan_s
    assert r.state.tips_used == {"p200": 9}
    in_wells = sum(r.state.volumes().values())
    assert 0 < r.state.tip_waste_ul < 10                         # film left in discarded tips
    assert in_wells + r.state.tip_waste_ul == pytest.approx(6000.0, abs=0.01)
    for lw in r.state.labware.values():
        assert lw.location == "deck"
        for w in lw.wells.values():
            assert sum(w.composition.values()) == pytest.approx(w.liquid.volume_ul, abs=1e-6)
    assert AuditLog.verify(str(tmp_path / "audit.jsonl"),
                           expected_last_hash=r.audit.last_hash) == (True, None)
    assert json.load(open(tmp_path / "ckpt.json"))["status"] == "completed"


def test_lineage_traces_a_well_back_to_its_reagents():
    r = make()
    r.run()
    wells = {rec["well"] for rec in r.state.lineage(("plate", "A3"))}
    assert {"plate/A3", "plate/A2", "plate/A1", "res/A1", "res/A2"} <= wells
    assert "plate/A4" not in wells              # downstream wells are not ancestors


def test_transient_fault_is_retried_and_audited():
    r = make(faults={"tip_attach": 1, "centrifuge.start": 1, "reader.read": 1})
    res = r.run()
    assert (res.status, res.decision, res.retries) == ("completed", "accept", 3)
    assert r.state.tips_used == {"p200": 10}    # the tip that failed to seat is spent
    assert [e["code"] for e in events(r, "retry")] == [
        "tip_attach_failed", "start_failed", "read_failed"]


def test_exhausted_retries_pause_then_resume_completes(tmp_path):
    seen = []
    r = make(faults={"transport": 3}, tmp_path=tmp_path, notifier=seen.append)
    res = r.run()
    assert res.status == "paused" and res.pause["code"] == "grasp_failed"
    assert res.pause["op"] == "spin:load" and seen == [res.pause]
    assert not r.devices.liquid.has_tip("p200")     # safe state
    cp = json.load(open(tmp_path / "ckpt.json"))
    assert cp["status"] == "paused" and cp["in_progress"] == "spin:load"

    r2 = ExperimentRunner.resume(load_protocol(base()), str(tmp_path / "ckpt.json"),
                                 audit_path=str(tmp_path / "audit.jsonl"))
    res2 = r2.run()
    assert res2.status == "completed" and res2.qc["passed"]
    # A person-level interruption happened: the data is flagged, not silently accepted.
    assert res2.decision == "escalate"
    assert res2.deviations[0]["code"] == "resumed_in_progress"
    assert AuditLog.verify(str(tmp_path / "audit.jsonl")) == (True, None)
    ops = [json.loads(l) for l in open(tmp_path / "audit.jsonl")]
    done = [e["op"] for e in ops if e["event"] == "op"]
    assert len(done) == len(set(done))          # no operation ran twice across the two sessions


def test_crash_mid_transfer_needs_a_human_decision(tmp_path):
    r = make(faults={"crash_after_aspirate": 1}, tmp_path=tmp_path)
    with pytest.raises(RuntimeError, match="simulated controller crash"):
        r.run()
    ckpt, audit = str(tmp_path / "ckpt.json"), str(tmp_path / "audit.jsonl")
    proto = load_protocol(base())
    with pytest.raises(ResumeError, match="may have moved liquid"):
        ExperimentRunner.resume(proto, ckpt, audit_path=audit)

    # redo: the run closes, flagged. (The 100 uL that was in the tip is gone and
    # the checkpoint cannot know it; that is why a person has to decide.)
    redo = ExperimentRunner.resume(proto, ckpt, audit_path=audit, in_progress="redo")
    res = redo.run()
    assert (res.status, res.decision) == ("completed", "escalate")
    assert res.deviations[0] == {"code": "resumed_in_progress", "step": "buffer",
                                 "op": "buffer#0", "decision": "redo"}


def test_wrong_skip_is_caught_by_preflight_when_the_rest_cannot_run(tmp_path):
    r = make(faults={"crash_after_aspirate": 1}, tmp_path=tmp_path)
    with pytest.raises(RuntimeError):
        r.run()
    skip = ExperimentRunner.resume(load_protocol(base()), str(tmp_path / "ckpt.json"),
                                   in_progress="skip")
    res = skip.run()                            # A2 never got its buffer: cannot be mixed
    assert res.status == "rejected"
    assert res.preflight.issues[0]["code"] == "well_empty"
    assert res.preflight.issues[0]["op"] == "dilute#0"


def test_wrong_skip_is_caught_by_acceptance_when_the_rest_can_run(tmp_path):
    # Crash on the 8th buffer aspirate: the one bound for the blank well A12.
    faults = FaultPlan({"crash_after_aspirate": 1}, after={"crash_after_aspirate": 7})
    r = make(faults=faults, tmp_path=tmp_path)
    with pytest.raises(RuntimeError):
        r.run()
    skip = ExperimentRunner.resume(load_protocol(base()), str(tmp_path / "ckpt.json"),
                                   in_progress="skip")
    res = skip.run()
    assert (res.status, res.decision) == ("completed", "repeat")
    assert "A12" in res.qc["checks"][0]["missing"]


def test_resume_refuses_other_protocol_and_tampered_or_truncated_audit(tmp_path):
    r = make(faults={"transport": 3}, tmp_path=tmp_path)
    assert r.run().status == "paused"
    ckpt, audit = str(tmp_path / "ckpt.json"), tmp_path / "audit.jsonl"
    other = base()
    step(other, "spin")["rpm"] = 900
    with pytest.raises(ResumeError, match="different protocol"):
        ExperimentRunner.resume(load_protocol(other), ckpt)

    lines = audit.read_text(encoding="utf-8").splitlines()
    audit.write_text("\n".join(lines[:-3]) + "\n", encoding="utf-8")
    with pytest.raises(ResumeError, match="truncated or replaced"):
        ExperimentRunner.resume(load_protocol(base()), ckpt, audit_path=str(audit))
    lines[5] = lines[5].replace('"ul": 100', '"ul": 101').replace('"ul": 99', '"ul": 98')
    audit.write_text("\n".join(lines) + "\n", encoding="utf-8")
    with pytest.raises(ResumeError, match="fails verification"):
        ExperimentRunner.resume(load_protocol(base()), ckpt, audit_path=str(audit))


def test_running_out_of_tips_pauses_and_restock_resumes(tmp_path):
    r = make(edit(tips={"p200": 9}), faults={"tip_attach": 1}, tmp_path=tmp_path)
    res = r.run()
    assert res.status == "paused" and res.pause["code"] == "tips_exhausted"
    proto = load_protocol(edit(tips={"p200": 9}))
    ckpt = str(tmp_path / "ckpt.json")
    stuck = ExperimentRunner.resume(proto, ckpt, in_progress="redo")
    assert stuck.run().status == "rejected"     # still no tips: pre-flight says so
    r2 = ExperimentRunner.resume(proto, ckpt, in_progress="redo", restock={"p200": 8})
    res2 = r2.run()
    assert res2.status == "completed" and res2.qc["passed"]
    assert events(r2, "restock")[0]["added"] == 8


def test_slow_plate_moves_break_a_timing_window_and_escalate():
    d = copy.deepcopy(TWO_PLATES)
    d["steps"] = d["steps"][:2]
    d["steps"][1]["max_delay_s"] = 60           # start incubating within 60 s of filling
    assert make(d).run().decision == "accept"
    r = make(d, faults={"transport": 3}, max_retries=5)
    res = r.run()
    assert res.status == "completed" and res.decision == "escalate"
    (dev,) = res.deviations
    assert dev["code"] == "max_delay_exceeded" and dev["delay_s"] > 60
    assert events(r, "deviation")


def test_an_instrument_run_is_never_started_twice_on_resume(tmp_path):
    r = make(TWO_PLATES, tmp_path=tmp_path)
    r.run()
    cp = json.load(open(tmp_path / "ckpt.json"))
    # Rewind the checkpoint to "crashed right after the incubator started".
    cp.update(status="running", in_progress="inc1:run",
              completed=[op for op in cp["completed"] if not op.startswith(("inc1:run", "inc1:unload"))])
    run_end = cp["devices"]["incubator_1"]["run_end"]
    cp["clock"] = run_end + 5.0                  # the controller was down past the end
    cp["devices"]["incubator_1"]["loaded"] = ["p1"]
    cp["state"]["labware"]["p1"]["location"] = "incubator_1"
    (tmp_path / "ckpt.json").write_text(json.dumps(cp), encoding="utf-8")
    r2 = ExperimentRunner.resume(load_protocol(TWO_PLATES), str(tmp_path / "ckpt.json"))
    res = r2.run()
    assert res.status == "completed"
    assert r2.devices.instruments["incubator_1"].run_end == run_end   # not restarted
    assert r2.state.labware["p1"].location == "deck"


# --- step 6: acceptance -------------------------------------------------------
def test_acceptance_decisions():
    reads = {"od": {"A1": 1.0, "A2": 1.02, "A3": 0.98, "B1": 0.05, "B2": 0.06, "B3": 0.05}}
    crit = [{"read": "od", "check": "replicate_cv", "wells": ["A1", "A2", "A3"], "max": 0.05},
            {"read": "od", "check": "z_prime", "positive": ["A1", "A2", "A3"],
             "negative": ["B1", "B2", "B3"], "min": 0.5}]
    out = evaluate(crit, reads, [])
    assert out["decision"] == "accept" and out["checks"][1]["value"] > 0.9
    assert evaluate(crit, reads, [{"code": "overrun"}])["decision"] == "escalate"
    noisy = {"od": {**reads["od"], "A3": 0.4}}
    assert evaluate(crit, noisy, [])["decision"] == "repeat"
    missing = {"od": {k: v for k, v in reads["od"].items() if k != "B3"}}
    out = evaluate(crit, missing, [])
    assert out["decision"] == "repeat" and "missing" in out["checks"][1]


def test_wrong_dye_strength_fails_acceptance_not_the_run():
    weak = {**CELL, "reader_1": {"kind": "reader", "extinction": {"dye": 2.0}, "blank": 0.5}}
    res = make(cell=weak).run()
    assert res.status == "completed" and res.decision == "repeat"
    assert res.qc["checks"][0] == {"check": "blank_max", "read": "od", "ok": False, "value": 0.5}


# --- CLI ----------------------------------------------------------------------
def test_cli_exit_codes(tmp_path, capsys):
    cell = tmp_path / "cell.json"
    cell.write_text(json.dumps(CELL), encoding="utf-8")
    common = [PROTOCOL_PATH, "--cell", str(cell)]
    assert run_experiment.main(common + ["--dry-run"]) == 0
    bad = tmp_path / "bad.json"
    d = base()
    step(d, "spin")["labware"] = ["plate"]
    bad.write_text(json.dumps(d), encoding="utf-8")
    assert run_experiment.main([str(bad), "--cell", str(cell)]) == 2
    bad.write_text("{not json", encoding="utf-8")
    assert run_experiment.main([str(bad)]) == 1


# --- remaining step kinds -----------------------------------------------------
PCR = {
    "name": "pcr prep",
    "labware": {"res": {"type": "reservoir_12"}, "pcr": {"type": "pcr_96"}},
    "initial": [{"well": "res/A1", "contents": "mastermix", "volume_ul": 2000},
                {"well": "res/A2", "contents": "template", "volume_ul": 500}],
    "tips": {"p20": 24, "p200": 24},
    "steps": [
        {"id": "mm", "kind": "transfer", "source": "res/A1", "dest": "pcr/A1:A4",
         "volume_ul": 45, "new_tip": "once"},
        {"id": "tmpl", "kind": "transfer", "source": "res/A2", "dest": "pcr/A1:A4",
         "volume_ul": 5},
        {"id": "mix", "kind": "mix", "wells": "pcr/A1:A4", "volume_ul": 25, "cycles": 2},
        {"id": "hold", "kind": "wait", "duration_s": 30},
        {"id": "cycle", "kind": "thermocycle", "labware": "pcr", "cycles": 3,
         "profile": [{"temperature_c": 95, "duration_s": 15},
                     {"temperature_c": 60, "duration_s": 30}]},
    ],
}


def test_mix_wait_and_thermocycle_run_on_plan():
    r = make(PCR)
    res = r.run()
    assert res.status == "completed" and res.decision == "accept"   # no criteria, no deviation
    assert res.elapsed_s == r.schedule.makespan_s
    assert r.state.tips_used == {"p200": 5, "p20": 4}               # pipette chosen per volume
    well = r.state.well(("pcr", "A1"))
    assert well.fraction("template") == pytest.approx(0.1, rel=0.02)
    assert not r.preflight().warnings                               # every transfer inside ISO
    worst = max(abs(e["relative_error"]) for e in events(r, "op") if "ul" in e)
    assert worst < 0.01
    run = next(s for s in r.schedule.slots if s.step_id == "cycle" and s.phase == "run")
    assert run.end - run.start == 3 * 45
    assert r.schedule.window("cycle")[0] - r.schedule.window("mix")[1] == 30

    hot = copy.deepcopy(PCR)
    hot["steps"][4]["profile"][0]["temperature_c"] = 105            # block cannot reach it
    assert _issue_codes(hot) == ["temperature_out_of_range"]
