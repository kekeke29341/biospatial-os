"""Misuse guards: parser output limits, fail-closed pipette gates, audit forgery."""
import json
import math

import pytest

from biospatial_os.compliance.audit import AuditLog
from biospatial_os.config import LABWARE
from biospatial_os.labrules.pipette import (
    P200, ElectricPipetteState, PipetteSpec, WellState, check_tip_compat, dispense,
    seat_tip,
)
from biospatial_os.protocol import parser
from biospatial_os.protocol.schema import MAX_STEPS, SchemaError, task_graph_from_dict

LABEL = next(iter(LABWARE.values())).label


def _prim(**kw):
    return {"kind": "pick", "target_label": LABEL, **kw}


# --- protocol parser ---------------------------------------------------------
def test_llm_params_are_rejected():
    with pytest.raises(SchemaError):
        task_graph_from_dict("x", {"steps": [{"intent": "i", "primitives": [
            _prim(params={"speed": 99.0})]}]}, "claude")


@pytest.mark.parametrize("data", [
    {"steps": "nope"},
    {"steps": ["nope"]},
    {"steps": [{"intent": "i", "primitives": ["nope"]}]},
    {"steps": [{"intent": "i", "primitives": [_prim(target_label=["list"])]}]},
    {"steps": [{"intent": 5, "primitives": [_prim()]}]},
    {"steps": [{"intent": "i", "primitives": [_prim()]}] * (MAX_STEPS + 1)},
    {"steps": [{"intent": "i", "primitives": [_prim()] * 9}]},
])
def test_malformed_or_oversize_graph_fails_closed(data):
    with pytest.raises(SchemaError):
        task_graph_from_dict("x", data, "claude")


def test_instruction_length_and_empty_rejected():
    with pytest.raises(SchemaError):
        parser.parse("", prefer_claude=False)
    with pytest.raises(SchemaError):
        parser.parse("move the plate " * 500, prefer_claude=False)


# --- pipette gates -----------------------------------------------------------
@pytest.mark.parametrize("kw", [
    {"depth_m": math.nan}, {"depth_m": math.inf},
    {"depth_m": 0.006, "angle_deg": math.nan},
    {"depth_m": 0.006, "lateral_m": math.nan},
])
def test_seat_tip_non_finite_is_not_seated(kw):
    r = seat_tip(P200, **kw)
    assert not r.seated and r.reason == "invalid_input"


def test_unknown_pipette_accepts_no_tip():
    spec = PipetteSpec(key="custom", label="custom", vmin_ul=1.0, vmax_ul=10.0,
                       sys_err_rel=0.01)
    assert not check_tip_compat(ElectricPipetteState(spec=spec), "yellow")["ok"]


@pytest.mark.parametrize("v", [math.nan, -5.0, math.inf])
def test_dispense_rejects_bad_volume(v):
    st = ElectricPipetteState(spec=P200)
    st.tip.attached = True
    st.tip.volume_ul = 50.0
    r = dispense(st, WellState("A1"), volume_ul=v)
    assert not r.ok and "volume_oor" in r.violations


# --- audit log ---------------------------------------------------------------
def _write(path, key=None, n=3):
    log = AuditLog(str(path), key=key)
    for i in range(n):
        log.log("step", i=i)
    return log


def test_reserved_fields_cannot_be_overwritten():
    log = AuditLog()
    for k in ("seq", "ts", "prev", "hash", "mac"):
        with pytest.raises(ValueError):
            log.log("x", **{k: 1})


def test_unkeyed_chain_is_forgeable_but_keyed_is_not(tmp_path):
    for key, forged_ok in ((None, True), ("s3cret", False)):
        p = tmp_path / f"a_{key}.jsonl"
        _write(p, key=key)
        recs = [json.loads(l) for l in p.read_text().splitlines()]
        # Attacker edits record 2 and recomputes the plain SHA-256 chain.
        prev = recs[0]["hash"]
        for r in recs[1:]:
            r.pop("mac", None)
            r["i"] = 99
            r["prev"] = prev
            r["hash"] = AuditLog._hash(r)
            prev = r["hash"]
        p.write_text("\n".join(json.dumps(r) for r in recs) + "\n")
        assert AuditLog.verify(str(p), key=key)[0] is forged_ok


def test_keyed_log_needs_key_and_right_key(tmp_path, monkeypatch):
    monkeypatch.delenv("BIOSPATIAL_AUDIT_KEY", raising=False)
    p = tmp_path / "k.jsonl"
    _write(p, key="k1")
    assert AuditLog.verify(str(p), key="k1") == (True, None)
    assert AuditLog.verify(str(p))[0] is False
    assert AuditLog.verify(str(p), key="k2")[0] is False


def test_truncation_detected_with_anchor(tmp_path):
    p = tmp_path / "t.jsonl"
    log = _write(p, n=4)
    head = log.last_hash
    assert AuditLog.verify(str(p), expected_last_hash=head) == (True, None)
    lines = p.read_text().splitlines()
    p.write_text("\n".join(lines[:-1]) + "\n")
    assert AuditLog.verify(str(p))[0] is True          # undetectable without anchor
    assert AuditLog.verify(str(p), expected_last_hash=head)[0] is False
