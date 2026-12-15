"""BioCompliance-Guard audit-trail tests (append-only JSONL, no network)."""
import json

from biospatial_os.compliance.audit import AuditLog


def test_events_get_monotonic_sequence_and_timestamp():
    log = AuditLog()  # in-memory only (no path)
    r1 = log.log("protocol", instruction="pick the plate")
    r2 = log.log("grasp_attempt", attempt=0, success=True)

    assert r1["seq"] == 1
    assert r2["seq"] == 2
    assert r1["event"] == "protocol"
    assert r1["instruction"] == "pick the plate"
    assert r2["success"] is True
    # ISO-8601 UTC timestamp is present and parseable
    assert r1["ts"].endswith("+00:00")
    assert len(log.events) == 2


def test_writes_append_only_jsonl(tmp_path):
    path = tmp_path / "audit_trail.jsonl"
    log = AuditLog(str(path))
    log.log("protocol", instruction="x")
    log.log("pose_estimate", confidence=0.9)
    log.log("protocol_complete", success=True)

    lines = path.read_text(encoding="utf-8").strip().splitlines()
    assert len(lines) == 3
    records = [json.loads(ln) for ln in lines]
    assert [r["seq"] for r in records] == [1, 2, 3]
    assert [r["event"] for r in records] == [
        "protocol", "pose_estimate", "protocol_complete",
    ]


def test_second_log_appends_rather_than_truncating(tmp_path):
    path = tmp_path / "nested" / "audit.jsonl"  # dir is created on init
    first = AuditLog(str(path))
    first.log("protocol")
    # a fresh logger writing the same path must not clobber prior lines
    second = AuditLog(str(path))
    second.log("protocol")

    lines = path.read_text(encoding="utf-8").strip().splitlines()
    assert len(lines) == 2


def test_hash_chain_links_records(tmp_path):
    from biospatial_os.compliance.audit import GENESIS
    log = AuditLog()
    r1 = log.log("protocol", instruction="x")
    r2 = log.log("grasp_attempt", success=True)

    assert r1["prev"] == GENESIS
    assert r2["prev"] == r1["hash"]
    assert r1["hash"] != r2["hash"]


def test_verify_accepts_untampered_file(tmp_path):
    path = tmp_path / "audit.jsonl"
    log = AuditLog(str(path))
    log.log("protocol", instruction="x")
    log.log("pose_estimate", confidence=0.9)
    log.log("protocol_complete", success=True)

    ok, bad = AuditLog.verify(str(path))
    assert ok and bad is None


def test_verify_accepts_multiple_appended_runs(tmp_path):
    path = tmp_path / "audit.jsonl"
    for _ in range(2):  # two separate runs appending to the same trail
        log = AuditLog(str(path))
        log.log("protocol")
        log.log("protocol_complete", success=True)

    ok, bad = AuditLog.verify(str(path))
    assert ok and bad is None


def test_verify_detects_edited_record(tmp_path):
    path = tmp_path / "audit.jsonl"
    log = AuditLog(str(path))
    log.log("protocol", instruction="x")
    log.log("grasp_attempt", success=False)
    log.log("protocol_complete", success=False)

    lines = path.read_text(encoding="utf-8").strip().splitlines()
    doctored = json.loads(lines[1])
    doctored["success"] = True  # rewrite history: the grasp "succeeded"
    lines[1] = json.dumps(doctored)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")

    ok, bad = AuditLog.verify(str(path))
    assert not ok and bad == 2


def test_verify_detects_deleted_record(tmp_path):
    path = tmp_path / "audit.jsonl"
    log = AuditLog(str(path))
    log.log("protocol")
    log.log("grasp_attempt", success=False)
    log.log("protocol_complete", success=False)

    lines = path.read_text(encoding="utf-8").strip().splitlines()
    del lines[1]  # drop the failed grasp
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")

    ok, bad = AuditLog.verify(str(path))
    assert not ok and bad == 2
