"""Run an experiment protocol unattended against the simulated cell.

    python -m biospatial_os.app.run_experiment experiments/protocols/dye_serial_dilution.json \
        --cell experiments/protocols/cell_sim.json --dry-run
    python -m biospatial_os.app.run_experiment PROTOCOL --cell CELL \
        --audit run.jsonl --checkpoint run.ckpt.json --inject tip_attach=1
    python -m biospatial_os.app.run_experiment PROTOCOL --checkpoint run.ckpt.json \
        --audit run.jsonl --resume --in-progress redo

Exit code: 0 completed and accepted, 2 rejected at pre-flight, 3 paused for a
person, 4 completed but not accepted (repeat / escalate), 1 bad input.
"""
from __future__ import annotations

import argparse
import json
import sys

from ..autolab import (
    ExperimentRunner, LabState, ProtocolError, ResumeError, load_protocol_file,
    make_sim_devices,
)
from ..compliance.audit import AuditLog


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="BioSpatial unattended experiment (simulated cell)")
    ap.add_argument("protocol")
    ap.add_argument("--cell", help="cell config JSON (instrument ids and kinds)")
    ap.add_argument("--dry-run", action="store_true", help="pre-flight only")
    ap.add_argument("--audit", metavar="PATH", help="append-only audit log")
    ap.add_argument("--checkpoint", metavar="PATH")
    ap.add_argument("--resume", action="store_true", help="continue from --checkpoint")
    ap.add_argument("--in-progress", choices=("ask", "redo", "skip"), default="ask")
    ap.add_argument("--restock", action="append", default=[], metavar="PIPETTE=N")
    ap.add_argument("--inject", action="append", default=[], metavar="FAULT=N",
                    help="fail the next N occurrences, e.g. tip_attach=1, transport=3")
    ap.add_argument("--max-retries", type=int, default=2)
    args = ap.parse_args(argv)

    try:
        pairs = lambda items: {k: int(v) for k, v in (i.split("=", 1) for i in items)}
        faults, restock = pairs(args.inject), pairs(args.restock)
        protocol = load_protocol_file(args.protocol)
        if args.resume:
            if not args.checkpoint:
                raise ValueError("--resume needs --checkpoint")
            runner = ExperimentRunner.resume(
                protocol, args.checkpoint, audit_path=args.audit,
                in_progress=args.in_progress, faults=faults, restock=restock,
                max_retries=args.max_retries)
        else:
            cell = None
            if args.cell:
                with open(args.cell, encoding="utf-8") as fh:
                    cell = json.load(fh)
            state = LabState.from_protocol(protocol)
            runner = ExperimentRunner(
                protocol, state, make_sim_devices(state, config=cell, faults=faults),
                audit=AuditLog(args.audit), checkpoint_path=args.checkpoint,
                max_retries=args.max_retries)
    except (ProtocolError, ResumeError, ValueError, OSError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1

    if args.dry_run:
        rep = runner.preflight()
        print(json.dumps(rep.to_dict(), indent=2))
        return 0 if rep.ok else 2

    result = runner.run()
    print(json.dumps({
        "status": result.status, "decision": result.decision,
        "elapsed_s": result.elapsed_s, "planned_s": runner.schedule.makespan_s,
        "retries": result.retries, "deviations": result.deviations,
        "pause": result.pause, "qc": result.qc,
        "preflight_issues": result.preflight.issues if result.preflight else None,
        "tips_used": runner.state.tips_used,
        "audit_head": runner.audit.last_hash,
    }, indent=2))
    if result.status == "rejected":
        return 2
    if result.status == "paused":
        return 3
    return 0 if result.decision == "accept" else 4


if __name__ == "__main__":
    sys.exit(main())
