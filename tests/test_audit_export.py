"""CL2 audit → episode export."""
from __future__ import annotations

from pathlib import Path

from biospatial_os.compliance.audit import AuditLog
from biospatial_os.learning.audit_export import export_audit_file, tag_rate_summary
from biospatial_os.learning.types import FailureTag


def _write_run(path: Path, *, grasp_ok_first: bool, place_ok: bool, success: bool) -> None:
    log = AuditLog(str(path))
    log.log("protocol", instruction="pick plate", source="test", graph={})
    log.log("pose_estimate", target="plate", attempt=0, translation=[0, 0, 0],
            rpy=[0, 0, 0], confidence=0.9, fused_observations=1)
    log.log("grasp_attempt", target="plate", attempt=0, attached=grasp_ok_first,
            lifted=grasp_ok_first, xy_error=0.04 if not grasp_ok_first else 0.002,
            ee_xy_error=0.0, success=grasp_ok_first)
    if not grasp_ok_first:
        log.log("grasp_attempt", target="plate", attempt=1, attached=True,
                lifted=True, xy_error=0.002, ee_xy_error=0.0, success=True)
    log.log("place_verify", target="plate", destination="centrifuge", attempt=1,
            verified=place_ok, xy_offset=0.01, tolerance=0.075, elevated=True,
            placed_z=0.4)
    log.log("protocol_complete", success=success)


def test_tag_retry_recovered(tmp_path: Path):
    path = tmp_path / "a.jsonl"
    _write_run(path, grasp_ok_first=False, place_ok=True, success=True)
    eps = export_audit_file(path)
    assert len(eps) == 1
    assert eps[0].tag == FailureTag.RETRY_RECOVERED
    assert eps[0].success


def test_tag_grasp_fail(tmp_path: Path):
    path = tmp_path / "b.jsonl"
    log = AuditLog(str(path))
    log.log("protocol", instruction="x", source="t", graph={})
    log.log("grasp_attempt", target="plate", attempt=0, attached=False,
            lifted=False, xy_error=0.05, ee_xy_error=0.0, success=False)
    log.log("protocol_complete", success=False)
    eps = export_audit_file(path)
    assert eps[0].tag == FailureTag.GRASP_FAIL
    assert not eps[0].success
    assert eps[0].score["n_grasp_fail"] == 1.0


def test_split_multiple_runs(tmp_path: Path):
    path = tmp_path / "c.jsonl"
    _write_run(path, grasp_ok_first=True, place_ok=True, success=True)
    _write_run(path, grasp_ok_first=True, place_ok=True, success=True)
    eps = export_audit_file(path)
    assert len(eps) == 2
    summary = tag_rate_summary(eps)
    assert summary["n_episodes"] == 2.0
    assert summary["success_rate"] == 1.0


def test_repo_audit_retry_exports():
    path = Path("audit_retry.jsonl")
    if not path.exists():
        return
    eps = export_audit_file(path)
    assert len(eps) >= 1
    assert all(ep.domain.value == "lab" for ep in eps)
