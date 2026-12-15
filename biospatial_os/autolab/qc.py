"""Acceptance criteria: turn a plate read into accept / repeat / escalate.

An unattended run that finishes is not yet a result. The protocol declares what
a believable read looks like (blank is low, replicates agree, a dilution series
actually dilutes), and the run ends with a decision a scheduler or a person can
act on:

* ``accept``   — every criterion passed and the run had no deviations.
* ``repeat``   — a criterion failed; the data should not be used.
* ``escalate`` — the run deviated from its protocol (a timing window was missed
  or a person intervened); the data may be fine, but someone must judge it.
"""
from __future__ import annotations

import statistics
from typing import Any

_CHECKS = {
    "blank_max": {"wells", "max"},
    "replicate_cv": {"wells", "max"},
    "monotonic": {"wells", "direction"},
    "dilution_factor": {"wells", "blank", "expected", "tolerance"},
    "z_prime": {"positive", "negative", "min"},
}
_WELL_KEYS = ("wells", "blank", "positive", "negative")


def validate_acceptance(raw: Any, protocol: Any) -> list[dict[str, Any]]:
    from .protocol import ProtocolError, expand_wells

    if not isinstance(raw, list):
        raise ProtocolError("acceptance: must be a list")
    out = []
    for i, c in enumerate(raw):
        where = f"acceptance[{i}]"
        if not isinstance(c, dict) or c.get("check") not in _CHECKS:
            raise ProtocolError(f"{where}: 'check' must be one of {sorted(_CHECKS)}")
        keys = _CHECKS[c["check"]]
        if set(c) != keys | {"read", "check"}:
            raise ProtocolError(f"{where}: needs exactly {sorted(keys | {'read', 'check'})}")
        step = next((s for s in protocol.steps if s.id == c["read"] and s.kind == "read"), None)
        if step is None:
            raise ProtocolError(f"{where}: 'read' must name a read step")
        norm = dict(c)
        for k in keys:
            if k in _WELL_KEYS:
                refs = expand_wells(c[k], protocol.labware, where,
                                    default_labware=step.params["labware"][0])
                if any(lw != step.params["labware"][0] for lw, _ in refs):
                    raise ProtocolError(f"{where}: wells must be on the plate that was read")
                norm[k] = [w for _, w in refs]
            elif k == "direction":
                if c[k] not in ("increasing", "decreasing"):
                    raise ProtocolError(f"{where}: direction must be increasing|decreasing")
            elif isinstance(c[k], bool) or not isinstance(c[k], (int, float)):
                raise ProtocolError(f"{where}: '{k}' must be a number")
        if c["check"] in ("monotonic", "dilution_factor", "replicate_cv") and len(norm["wells"]) < 2:
            raise ProtocolError(f"{where}: needs at least two wells")
        out.append(norm)
    return out


def _check(c: dict[str, Any], data: dict[str, float]) -> tuple[bool, Any]:
    def vals(key: str) -> list[float]:
        return [data[w] for w in c[key]]  # KeyError -> an expected well was never read

    kind = c["check"]
    if kind == "blank_max":
        v = max(vals("wells"))
        return v <= c["max"], v
    if kind == "replicate_cv":
        v = vals("wells")
        mean = statistics.fmean(v)
        cv = statistics.stdev(v) / mean if mean > 0 else float("inf")
        return cv <= c["max"], cv
    if kind == "monotonic":
        v = vals("wells")
        sign = 1.0 if c["direction"] == "increasing" else -1.0
        return all(sign * (b - a) > 0 for a, b in zip(v, v[1:])), v
    if kind == "dilution_factor":
        blank = statistics.fmean(vals("blank"))
        v = [x - blank for x in vals("wells")]
        if any(x <= 0 for x in v):
            return False, None
        ratios = [a / b for a, b in zip(v, v[1:])]
        worst = max(abs(r / c["expected"] - 1.0) for r in ratios)
        return worst <= c["tolerance"], [round(r, 4) for r in ratios]
    pos, neg = vals("positive"), vals("negative")
    gap = abs(statistics.fmean(pos) - statistics.fmean(neg))
    z = 1.0 - 3.0 * (statistics.pstdev(pos) + statistics.pstdev(neg)) / gap if gap > 0 \
        else float("-inf")
    return z >= c["min"], z


def evaluate(acceptance: tuple[dict[str, Any], ...] | list[dict[str, Any]],
             reads: dict[str, dict[str, float]],
             deviations: list[dict[str, Any]]) -> dict[str, Any]:
    results = []
    for c in acceptance:
        try:
            ok, value = _check(c, reads[c["read"]])
            results.append({"check": c["check"], "read": c["read"], "ok": bool(ok),
                            "value": value})
        except KeyError as exc:
            results.append({"check": c["check"], "read": c["read"], "ok": False,
                            "value": None, "missing": str(exc)})
    passed = all(r["ok"] for r in results)
    decision = "repeat" if not passed else ("escalate" if deviations else "accept")
    return {"decision": decision, "passed": passed, "checks": results}
