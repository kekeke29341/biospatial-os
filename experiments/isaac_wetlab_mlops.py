"""Run the Isaac wet-lab cell and promote or hold on the declared gates.

Default path boots Isaac, then scores ``report.json``. ``--score-only`` scores
a report that already exists, which is how the gate logic is checked without
the GPU.

    .venv-isaac\\Scripts\\python.exe experiments\\isaac_wetlab_reach.py
is launched by this script; do not import Isaac here.
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from biospatial_os.learning.registry import LocalRegistry, default_registry_root
from biospatial_os.learning.wetlab_isaac_ops import (
    evaluate_reach,
    load_reach_report,
    register_reach,
)

ROOT = Path(__file__).resolve().parents[1]
REACH = ROOT / "experiments" / "isaac_wetlab_reach.py"
REPORT = ROOT / "docs" / "benchmarks" / "2026-11-16" / "isaac_wetlab_reach" / "report.json"
NARRATIVE = REPORT.parent / "REPORT.md"
ISAAC_PY = ROOT / ".venv-isaac" / "Scripts" / "python.exe"
GPU_CLAIMS = Path(os.environ.get("BIOSPATIAL_GPU_CLAIMS", str(Path.home() / "biospatial-gpu-claims")))
GPU_CLAIM = GPU_CLAIMS / "biospatial.json"
_MARK_START = "<!-- mlops-run -->"
_MARK_END = "<!-- /mlops-run -->"


def _reserve_gpu() -> None:
    """One shared RTX 4090. A live claim from another project blocks this run."""
    now = time.time()
    if GPU_CLAIMS.is_dir():
        for path in GPU_CLAIMS.glob("*.json"):
            if path.resolve() == GPU_CLAIM.resolve():
                continue
            try:
                rec = json.loads(path.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError):
                continue
            if float(rec.get("until", 0)) > now:
                raise SystemExit(f"GPU reserved by {path.name} until {rec.get('until')}")
    GPU_CLAIMS.mkdir(parents=True, exist_ok=True)
    payload = {
        "project": "biospatial",
        "priority": 10,
        "pid": os.getpid(),
        "until": int(now) + 1200,
        "note": "isaac wetlab mlops",
    }
    GPU_CLAIM.write_text(json.dumps(payload, indent=2), encoding="utf-8")


def _release_gpu() -> None:
    GPU_CLAIM.unlink(missing_ok=True)


def _run_reach() -> int:
    if not ISAAC_PY.is_file():
        print(f"Isaac interpreter missing: {ISAAC_PY}", file=sys.stderr)
        return 2
    proc = subprocess.run(
        [str(ISAAC_PY), str(REACH)],
        cwd=str(ROOT),
        check=False,
    )
    return int(proc.returncode)


def _narrative_block(cycle_id: str, evaluation: dict, registry_uri: str) -> str:
    status = "PROMOTE" if evaluation["promoted"] else "HOLD"
    lines = [
        _MARK_START,
        f"## MLOps {cycle_id}",
        "",
        f"判定は **{status}**。Isaac プロセスの終了コードは使っていません。",
        f"レジストリ: `{registry_uri}`",
        "",
        "| ゲート | 値 | 条件 | |",
        "|---|---:|---|---|",
    ]
    for row in evaluation["gates"]:
        mark = "PASS" if row["pass"] else "FAIL"
        value = "欠測" if row["value"] is None else f"{row['value']:.4g}"
        lines.append(
            f"| {row['name']} | {value} | {row['op']} {row['threshold']} | {mark} |"
        )
    lines.append("")
    lines.append(_MARK_END)
    lines.append("")
    return "\n".join(lines)


def _write_narrative(cycle_id: str, evaluation: dict, registry_uri: str) -> None:
    block = _narrative_block(cycle_id, evaluation, registry_uri)
    NARRATIVE.parent.mkdir(parents=True, exist_ok=True)
    if NARRATIVE.is_file():
        text = NARRATIVE.read_text(encoding="utf-8")
    else:
        text = (
            "# Isaac 腕セル\n\n"
            "到達の正本は同じフォルダの `report.json` です。\n"
            "下の節は `experiments/isaac_wetlab_mlops.py` が置き換えます。\n\n"
        )
    start = text.find(_MARK_START)
    end = text.find(_MARK_END)
    if start >= 0 and end > start:
        end = end + len(_MARK_END)
        # Keep a single trailing newline boundary.
        text = text[:start] + block.rstrip() + "\n" + text[end:].lstrip("\n")
        if not text.endswith("\n"):
            text += "\n"
    else:
        if not text.endswith("\n"):
            text += "\n"
        text = text + "\n" + block
    NARRATIVE.write_text(text, encoding="utf-8")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--score-only", action="store_true",
                        help="do not boot Isaac; score the reach report on disk")
    parser.add_argument("--report", type=Path, default=REPORT)
    parser.add_argument("--registry", type=Path, default=None)
    args = parser.parse_args(argv)

    isaac_code: int | None = None
    if not args.score_only:
        _reserve_gpu()
    try:
        if not args.score_only:
            isaac_code = _run_reach()
            print(f"isaac_exit={isaac_code} (not used for promotion)")
    finally:
        if not args.score_only:
            _release_gpu()

    if not args.report.is_file():
        print(f"HOLD  reach report missing: {args.report}", file=sys.stderr)
        return 1

    report = load_reach_report(args.report)
    evaluation = evaluate_reach(report)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    cycle_id = f"isaac-wetlab-{stamp}"
    root = args.registry or default_registry_root()
    registry = LocalRegistry(root)
    uri = register_reach(
        registry, evaluation, cycle_id=cycle_id, reach_uri=str(args.report),
    )
    _write_narrative(cycle_id, evaluation, uri)

    status = "PROMOTE" if evaluation["promoted"] else "HOLD"
    print(f"[{status}] cycle={cycle_id}")
    for row in evaluation["gates"]:
        mark = "PASS" if row["pass"] else "FAIL"
        print(f"  gate {mark}: {row['name']} {row['metric']}={row['value']} "
              f"({row['op']} {row['threshold']})")
    print(f"  registry: {uri}")
    summary = {
        "cycle_id": cycle_id,
        "promoted": evaluation["promoted"],
        "isaac_exit": isaac_code,
        "registry": uri,
    }
    print(json.dumps(summary))
    return 0 if evaluation["promoted"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
