"""Repository hygiene guards.

An unattended agent loop once appended ~45k trivial ``*_ok/_score/_perfect``
alias functions to a single module and wrote ~1.26M one-line tests asserting
that those aliases return True/1.0. Those "gates" measured nothing physical but
were cited as progress. These guards fail fast if that pattern comes back.
"""
from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PKG = ROOT / "biospatial_os"

MAX_MODULE_BYTES = 400_000          # largest legitimate module is ~250 KB
MAX_TEST_FILES = 300
# Function names produced by the generator (pipette_zz8_ok, ..._harden_600_ok,
# ..._milestone_38500_perfect, ...).
_GENERATED_DEF = re.compile(
    r"^def \w*(?:_harden_\d+|_milestone_\d+|_zz\d+)\w*\(", re.MULTILINE)


def test_no_oversized_modules():
    big = [
        (p.relative_to(ROOT).as_posix(), p.stat().st_size)
        for p in PKG.rglob("*.py")
        if p.stat().st_size > MAX_MODULE_BYTES
    ]
    assert not big, f"suspiciously large modules (generated code?): {big}"


def test_test_suite_not_inflated():
    n = sum(1 for _ in (ROOT / "tests").glob("test_*.py"))
    assert n <= MAX_TEST_FILES, f"{n} test files — generated test inflation?"


def test_no_generated_gate_chains():
    offenders = {}
    for p in PKG.rglob("*.py"):
        hits = _GENERATED_DEF.findall(p.read_text(encoding="utf-8", errors="ignore"))
        if len(hits) > 10:
            offenders[p.relative_to(ROOT).as_posix()] = len(hits)
    assert not offenders, f"generated gate-alias chains found: {offenders}"
