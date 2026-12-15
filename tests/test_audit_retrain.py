"""CL2.1 / CL2.2 — audit retrain + tag agreement."""
from __future__ import annotations

from pathlib import Path

from biospatial_os.compliance.audit import AuditLog
from biospatial_os.learning.audit_export import export_audit_file
from biospatial_os.learning.audit_retrain import (
    prefer_action,
    run_audit_retrain,
    train_recovery_from_episodes,
)
from biospatial_os.learning.registry import LocalRegistry
from biospatial_os.learning.tag_agreement import agreement_report, load_gold
from biospatial_os.learning.types import Domain, FailureTag


def _retry_audit(path: Path) -> None:
    log = AuditLog(str(path))
    log.log("protocol", instruction="x", source="t", graph={})
    log.log("grasp_attempt", target="plate", attempt=0, attached=False,
            lifted=False, xy_error=0.04, ee_xy_error=0.0, success=False)
    log.log("grasp_attempt", target="plate", attempt=1, attached=True,
            lifted=True, xy_error=0.002, ee_xy_error=0.0, success=True)
    log.log("place_verify", target="plate", destination="c", attempt=1,
            verified=True, xy_offset=0.01, tolerance=0.07, elevated=True,
            placed_z=0.4)
    log.log("protocol_complete", success=True)


def test_recovery_prefers_retry_on_high_error(tmp_path: Path):
    path = tmp_path / "a.jsonl"
    _retry_audit(path)
    eps = [e.to_dict() for e in export_audit_file(path)]
    policy = train_recovery_from_episodes(eps, min_count=1)
    assert prefer_action(policy, 0, 0.04) == "retry"


def test_run_audit_retrain_registers(tmp_path: Path):
    path = tmp_path / "a.jsonl"
    _retry_audit(path)
    reg = LocalRegistry(tmp_path / "reg")
    eps = export_audit_file(path)
    ds = reg.save_episodes(Domain.LAB, eps, dataset_id="t")
    report = run_audit_retrain(reg, ds.uri, model_id="t-rec")
    assert report["gate_CL2_1_retry_on_high_error"]
    assert Path(report["model_uri"]).exists()


def test_gold_agreement_on_repo_audits():
    gold_path = Path("docs/benchmarks/2026-11-09/audit_gold_labels.json")
    if not gold_path.exists():
        return
    gold = load_gold(gold_path)
    eps = []
    for name in ("audit_trail.jsonl", "audit_retry.jsonl", "audit_trail_isaac.jsonl"):
        p = Path(name)
        if p.exists():
            eps.extend(export_audit_file(p))
    report = agreement_report(eps, gold)
    assert report["agreement"] >= 0.80
    assert report["gate_CL2_2"]
