"""Naive electric-pipette step planner: tip hygiene + volume + well targets.

Outputs a list of PipetteCell request dicts. Does not move the arm — only the
instrument command sequence the robot would execute after posing.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class TransferStep:
    source: str
    dest: str
    volume_ul: float


def plan_transfers(
    steps: list[TransferStep],
    *,
    fresh_tip_each: bool = True,
    attach_depth_m: float = 0.005,
    prewet_cycles: int = 0,
    tip_kind: str | None = None,
    blowout: bool = True,
    reverse: bool = False,
    reverse_overage_ul: float = 0.0,
    mix_cycles: int = 0,
    dump_to_waste: bool = False,
) -> list[dict[str, Any]]:
    """Compile transfer steps into gated electric-pipette requests."""
    reqs: list[dict[str, Any]] = []
    tip_on = False
    for i, step in enumerate(steps):
        if float(step.volume_ul) <= 0.0:
            # Skip no-ops so estimate_tips and plan stay aligned.
            continue
        if fresh_tip_each or not tip_on:
            if tip_on:
                mid_ej: dict[str, Any] = {"kind": "eject"}
                if dump_to_waste:
                    mid_ej["dump_to_waste"] = True
                reqs.append(mid_ej)
                tip_on = False
            attach: dict[str, Any] = {
                "kind": "attach_tip",
                "depth_m": attach_depth_m,
                "angle_deg": 0.0,
                "lateral_m": 0.0,
            }
            if tip_kind is not None:
                attach["tip_kind"] = tip_kind
            reqs.append(attach)
            tip_on = True
        reqs.append({"kind": "set_volume", "volume_ul": step.volume_ul})
        if prewet_cycles > 0 and (fresh_tip_each or i == 0):
            reqs.append(
                {
                    "kind": "prewet",
                    "well": step.source,
                    "cycles": prewet_cycles,
                }
            )
        if reverse:
            over = reverse_overage_ul if reverse_overage_ul > 0 else 0.1 * step.volume_ul
            reqs.append(
                {
                    "kind": "reverse_aspirate",
                    "well": step.source,
                    "reverse_overage_ul": over,
                }
            )
            reqs.append(
                {
                    "kind": "dispense",
                    "well": step.dest,
                    "volume_ul": step.volume_ul,
                }
            )
            # Mix before waste dump so tip last_well stays the dest (no false reuse).
            if mix_cycles > 0:
                reqs.append(
                    {"kind": "mix", "well": step.dest, "cycles": int(mix_cycles)}
                )
            reqs.append({"kind": "blowout", "well": "waste"})
        else:
            reqs.append({"kind": "aspirate", "well": step.source})
            reqs.append({"kind": "dispense", "well": step.dest})
            if blowout:
                reqs.append({"kind": "blowout", "well": step.dest})
            if mix_cycles > 0:
                reqs.append(
                    {"kind": "mix", "well": step.dest, "cycles": int(mix_cycles)}
                )
    if tip_on:
        ej: dict[str, Any] = {"kind": "eject"}
        if dump_to_waste:
            ej["dump_to_waste"] = True
        reqs.append(ej)
    return reqs


def count_skipped_nonpositive(steps: list[TransferStep]) -> int:
    """How many TransferSteps have volume_ul ≤ 0 (plan_transfers skips these)."""
    return sum(1 for s in steps if float(s.volume_ul) <= 0.0)


def plan_is_empty(reqs: list[dict[str, Any]]) -> bool:
    """True when a compiled plan has no requests (e.g. all volumes ≤ 0)."""
    return len(reqs) == 0


def positive_steps(steps: list[TransferStep]) -> list[TransferStep]:
    """Filter TransferSteps to those with volume_ul > 0."""
    return [s for s in steps if float(s.volume_ul) > 0.0]


def n_positive_steps(steps: list[TransferStep]) -> int:
    """Count of TransferSteps with volume_ul > 0."""
    return len(positive_steps(steps))


def steps_total_ul(steps: list[TransferStep]) -> float:
    """Alias for ``total_volume_ul`` — sum of positive transfer volumes."""
    return total_volume_ul(steps)


def mean_step_ul(steps: list[TransferStep]) -> float:
    """Mean positive step volume (µL); 0 when no positive steps."""
    pos = positive_steps(steps)
    if not pos:
        return 0.0
    return total_volume_ul(steps) / float(len(pos))


def max_step_ul(steps: list[TransferStep]) -> float:
    """Largest positive step volume (µL); 0 when none."""
    pos = positive_steps(steps)
    return max((float(s.volume_ul) for s in pos), default=0.0)


def min_step_ul(steps: list[TransferStep]) -> float:
    """Smallest positive step volume (µL); 0 when none."""
    pos = positive_steps(steps)
    return min((float(s.volume_ul) for s in pos), default=0.0)


def volume_span_ul(steps: list[TransferStep]) -> float:
    """``max_step_ul - min_step_ul`` among positive steps (0 when none)."""
    pos = positive_steps(steps)
    if not pos:
        return 0.0
    return max_step_ul(steps) - min_step_ul(steps)


def n_unique_sources(steps: list[TransferStep]) -> int:
    """Count of distinct source wells among positive steps."""
    return len(unique_wells(steps)["sources"])


def n_unique_dests(steps: list[TransferStep]) -> int:
    """Count of distinct destination wells among positive steps."""
    return len(unique_wells(steps)["dests"])


def n_unique_wells(steps: list[TransferStep]) -> int:
    """Count of distinct wells appearing as source or dest (positive steps)."""
    wells = unique_wells(steps)
    return len(set(wells["sources"]) | set(wells["dests"]))


def steps_from_pairs(
    pairs: list[tuple[str, str, float]] | list[list[Any]],
) -> list[TransferStep]:
    """Build ``TransferStep`` list from ``(source, dest, volume_ul)`` triples."""
    out: list[TransferStep] = []
    for row in pairs:
        src, dst, vol = row[0], row[1], row[2]
        out.append(TransferStep(source=str(src), dest=str(dst), volume_ul=float(vol)))
    return out


def compile_and_summarize(
    steps: list[TransferStep],
    *,
    fresh_tip_each: bool = True,
) -> dict[str, Any]:
    """``plan_transfers`` + ``summarize_plan`` + ``plan_stats`` in one shot."""
    reqs = plan_transfers(steps, fresh_tip_each=fresh_tip_each)
    return {
        "stats": plan_stats(steps, fresh_tip_each=fresh_tip_each),
        "summary": summarize_plan(reqs),
        "n_requests": len(reqs),
        "plan_empty": plan_is_empty(reqs),
    }


def estimate_tips(steps: list[TransferStep], *, fresh_tip_each: bool = True) -> int:
    """How many tips a plan will consume."""
    if not steps:
        return 0
    # Non-positive volumes never consume a tip in execute_plan (caller filters).
    positive = [s for s in steps if float(s.volume_ul) > 0.0]
    if not positive:
        return 0
    if fresh_tip_each:
        return len(positive)
    return 1


def total_volume_ul(steps: list[TransferStep]) -> float:
    """Sum of positive transfer volumes (µL); non-positive steps ignored."""
    return float(sum(float(s.volume_ul) for s in steps if float(s.volume_ul) > 0.0))


def volume_by_dest_ul(steps: list[TransferStep]) -> dict[str, float]:
    """Aggregate positive volumes keyed by destination well id."""
    out: dict[str, float] = {}
    for s in steps:
        v = float(s.volume_ul)
        if v <= 0.0:
            continue
        out[s.dest] = out.get(s.dest, 0.0) + v
    return out


def volume_by_source_ul(steps: list[TransferStep]) -> dict[str, float]:
    """Aggregate positive volumes keyed by source well id."""
    out: dict[str, float] = {}
    for s in steps:
        v = float(s.volume_ul)
        if v <= 0.0:
            continue
        out[s.source] = out.get(s.source, 0.0) + v
    return out


def unique_wells(steps: list[TransferStep]) -> dict[str, list[str]]:
    """Sorted unique source and dest well ids among positive steps."""
    sources: set[str] = set()
    dests: set[str] = set()
    for s in positive_steps(steps):
        sources.add(s.source)
        dests.add(s.dest)
    return {"sources": sorted(sources), "dests": sorted(dests)}


def estimate_request_count(
    steps: list[TransferStep],
    *,
    fresh_tip_each: bool = True,
    blowout: bool = True,
    prewet_cycles: int = 0,
    mix_cycles: int = 0,
    reverse: bool = False,
    dump_to_waste: bool = False,
) -> int:
    """How many PipetteCell requests ``plan_transfers`` would emit."""
    reqs = plan_transfers(
        steps,
        fresh_tip_each=fresh_tip_each,
        blowout=blowout,
        prewet_cycles=prewet_cycles,
        mix_cycles=mix_cycles,
        reverse=reverse,
        dump_to_waste=dump_to_waste,
    )
    return len(reqs)


def plan_stats(
    steps: list[TransferStep],
    *,
    fresh_tip_each: bool = True,
) -> dict[str, Any]:
    """Compact planning stats: tips, volume, wells, request count."""
    pos = positive_steps(steps)
    return {
        "n_steps": len(steps),
        "n_positive": len(pos),
        "n_positive_steps": n_positive_steps(steps),
        "n_skipped_nonpositive": count_skipped_nonpositive(steps),
        "n_tips": estimate_tips(steps, fresh_tip_each=fresh_tip_each),
        "total_ul": total_volume_ul(steps),
        "mean_ul": (total_volume_ul(steps) / len(pos)) if pos else 0.0,
        "max_ul": max((float(s.volume_ul) for s in pos), default=0.0),
        "min_ul": min((float(s.volume_ul) for s in pos), default=0.0),
        "by_source_ul": volume_by_source_ul(steps),
        "by_dest_ul": volume_by_dest_ul(steps),
        "wells": unique_wells(steps),
        "n_requests": estimate_request_count(steps, fresh_tip_each=fresh_tip_each),
        "plan_empty": plan_is_empty(
            plan_transfers(steps, fresh_tip_each=fresh_tip_each)
        ),
        "fresh_tip_each": bool(fresh_tip_each),
        "mean_step_ul": mean_step_ul(steps),
        "volume_span_ul": volume_span_ul(steps),
        "n_unique_sources": n_unique_sources(steps),
        "n_unique_dests": n_unique_dests(steps),
        "n_unique_wells": n_unique_wells(steps),
    }


def summarize_plan(reqs: list[dict[str, Any]]) -> dict[str, Any]:
    """Count request kinds and tip attaches in a compiled plan."""
    counts: dict[str, int] = {}
    dump_flags = 0
    for r in reqs:
        k = str(r.get("kind", "?"))
        counts[k] = counts.get(k, 0) + 1
        if k == "eject" and bool(r.get("dump_to_waste", False)):
            dump_flags += 1
    return {
        "n_requests": len(reqs),
        "n_kinds": len(counts),
        "counts": counts,
        "n_tips": counts.get("attach_tip", 0),
        "has_prewet": counts.get("prewet", 0) > 0,
        "has_blowout": counts.get("blowout", 0) > 0,
        "has_mix": counts.get("mix", 0) > 0,
        "has_reverse": counts.get("reverse_aspirate", 0) > 0,
        "has_dump_to_waste": dump_flags > 0,
        "n_dump_to_waste": dump_flags,
        "plan_empty": plan_is_empty(reqs),
    }


def execute_plan(cell: Any, reqs: list[dict[str, Any]]) -> dict[str, Any]:
    """Run planned requests on a PipetteCell; stop on hard reject."""
    results: list[dict[str, Any]] = []
    for r in reqs:
        kind = r["kind"]
        args = {k: v for k, v in r.items() if k != "kind"}
        # Auto-register wells named in the plan so dests need not pre-exist.
        well_id = args.get("well")
        if well_id is not None and hasattr(cell, "ensure_well"):
            cell.ensure_well(str(well_id))
        out = cell.evaluate_request(kind, **args)
        results.append({"request": r, **out})
        if not out.get("allowed", False):
            return {
                "ok": False,
                "stopped_at": len(results) - 1,
                "n_executed": len(results),
                "n_planned": len(reqs),
                "results": results,
                "summary": cell.violation_summary(),
                "mass_balance_ul": (
                    cell.mass_balance_ul() if hasattr(cell, "mass_balance_ul") else None
                ),
            }
    return {
        "ok": True,
        "stopped_at": None,
        "n_executed": len(results),
        "n_planned": len(reqs),
        "results": results,
        "summary": cell.violation_summary(),
        "mass_balance_ul": (
            cell.mass_balance_ul() if hasattr(cell, "mass_balance_ul") else None
        ),
    }

def estimate_tips_from_pairs(
    pairs: list[tuple[str, str, float]] | list[list[Any]],
    *,
    fresh_tip_each: bool = True,
) -> int:
    """Tip count for ``steps_from_pairs`` without compiling the full plan."""
    return estimate_tips(steps_from_pairs(pairs), fresh_tip_each=fresh_tip_each)

def plan_request_kinds(reqs: list[dict[str, Any]]) -> tuple[str, ...]:
    """Sorted unique request kinds present in a compiled plan."""
    return tuple(sorted({str(r.get("kind", "?")) for r in reqs}))

def n_plan_kinds(reqs: list[dict[str, Any]]) -> int:
    """How many distinct request kinds appear in a compiled plan."""
    return len(plan_request_kinds(reqs))

def has_request_kind(reqs: list[dict[str, Any]], kind: str) -> bool:
    """True when compiled plan contains at least one request of ``kind``."""
    return str(kind) in plan_request_kinds(reqs)

def plan_attach_tip_count(reqs: list[dict[str, Any]]) -> int:
    """How many ``attach_tip`` requests appear in a compiled plan."""
    return sum(1 for r in reqs if str(r.get("kind")) == "attach_tip")

def plan_eject_count(reqs: list[dict[str, Any]]) -> int:
    """How many ``eject`` requests appear in a compiled plan."""
    return sum(1 for r in reqs if str(r.get("kind")) == "eject")

def plan_aspirate_count(reqs: list[dict[str, Any]]) -> int:
    """How many ``aspirate`` requests appear in a compiled plan."""
    return sum(1 for r in reqs if str(r.get("kind")) == "aspirate")

def plan_dispense_count(reqs: list[dict[str, Any]]) -> int:
    """How many ``dispense`` requests appear in a compiled plan."""
    return sum(1 for r in reqs if str(r.get("kind")) == "dispense")

def plan_liquid_op_counts(reqs: list[dict[str, Any]]) -> dict[str, int]:
    """Counts of attach/aspirate/dispense/eject in a compiled plan."""
    return {
        "attach_tip": plan_attach_tip_count(reqs),
        "aspirate": plan_aspirate_count(reqs),
        "dispense": plan_dispense_count(reqs),
        "eject": plan_eject_count(reqs),
    }

def plan_has_liquid_ops(reqs: list[dict[str, Any]]) -> bool:
    """True when plan includes aspirate or dispense."""
    c = plan_liquid_op_counts(reqs)
    return c["aspirate"] > 0 or c["dispense"] > 0

def plan_tip_cycle_count(reqs: list[dict[str, Any]]) -> int:
    """Min of attach_tip and eject counts (completed tip cycles)."""
    c = plan_liquid_op_counts(reqs)
    return min(c["attach_tip"], c["eject"])

def plan_cycles_balanced(reqs: list[dict[str, Any]]) -> bool:
    """True when attach_tip count equals eject count."""
    c = plan_liquid_op_counts(reqs)
    return int(c["attach_tip"]) == int(c["eject"])

def plan_n_tip_cycles(reqs: list[dict[str, Any]]) -> int:
    """Alias for ``plan_tip_cycle_count``."""
    return plan_tip_cycle_count(reqs)

def plan_has_tip_ops(reqs: list[dict[str, Any]]) -> bool:
    """True when plan includes attach_tip or eject."""
    c = plan_liquid_op_counts(reqs)
    return int(c["attach_tip"]) > 0 or int(c["eject"]) > 0

def plan_n_liquid_ops(reqs: list[dict[str, Any]]) -> int:
    """Total aspirate + dispense count in a compiled plan."""
    c = plan_liquid_op_counts(reqs)
    return int(c["aspirate"]) + int(c["dispense"])

def plan_is_transfer_ready(reqs: list[dict[str, Any]]) -> bool:
    """True when plan has liquid ops and balanced tip cycles."""
    return plan_has_liquid_ops(reqs) and plan_cycles_balanced(reqs)

def plan_n_tip_ops(reqs: list[dict[str, Any]]) -> int:
    """Total attach_tip + eject count."""
    c = plan_liquid_op_counts(reqs)
    return int(c["attach_tip"]) + int(c["eject"])

def plan_liquid_to_tip_ratio(reqs: list[dict[str, Any]]) -> float:
    """liquid ops / tip ops (0 when no tip ops)."""
    tip = plan_n_tip_ops(reqs)
    if tip <= 0:
        return 0.0
    return float(plan_n_liquid_ops(reqs)) / float(tip)

def plan_n_attach(reqs: list[dict[str, Any]]) -> int:
    """Alias for ``plan_attach_tip_count``."""
    return plan_attach_tip_count(reqs)

def plan_n_eject(reqs: list[dict[str, Any]]) -> int:
    """Alias for ``plan_eject_count``."""
    return plan_eject_count(reqs)

def plan_n_aspirate(reqs: list[dict[str, Any]]) -> int:
    """Alias for ``plan_aspirate_count``."""
    return plan_aspirate_count(reqs)

def plan_n_dispense(reqs: list[dict[str, Any]]) -> int:
    """Alias for ``plan_dispense_count``."""
    return plan_dispense_count(reqs)

def plan_transfer_ok(reqs: list[dict[str, Any]]) -> bool:
    """Alias for ``plan_is_transfer_ready``."""
    return plan_is_transfer_ready(reqs)

def plan_cycles_ok(reqs: list[dict[str, Any]]) -> bool:
    """Alias for ``plan_cycles_balanced``."""
    return plan_cycles_balanced(reqs)

def plan_has_attach(reqs: list[dict[str, Any]]) -> bool:
    """True when plan includes at least one attach_tip."""
    return plan_n_attach(reqs) > 0

def plan_has_eject(reqs: list[dict[str, Any]]) -> bool:
    """True when plan includes at least one eject."""
    return plan_n_eject(reqs) > 0

def plan_gate_ok(reqs: list[dict[str, Any]]) -> bool:
    """True when transfer ready and cycles ok."""
    return plan_transfer_ok(reqs) and plan_cycles_ok(reqs)

def plan_liquid_gate_ok(reqs: list[dict[str, Any]]) -> bool:
    """True when plan has liquid ops and tip ops."""
    return plan_has_liquid_ops(reqs) and plan_has_tip_ops(reqs)

def plan_attach_eject_ok(reqs: list[dict[str, Any]]) -> bool:
    """True when plan has both attach and eject."""
    return plan_has_attach(reqs) and plan_has_eject(reqs)

def plan_ops_positive(reqs: list[dict[str, Any]]) -> bool:
    """True when liquid and tip op counts are positive."""
    return plan_n_liquid_ops(reqs) > 0 and plan_n_tip_ops(reqs) > 0

def plan_sample_ok() -> bool:
    """Compile a single transfer and require plan_gate_ok."""
    from biospatial_os.sim_mujoco.pipette_planner import TransferStep, plan_transfers
    reqs = plan_transfers([TransferStep(source="A1", dest="B1", volume_ul=50.0)])
    return plan_gate_ok(reqs)


def plan_stats_ok() -> bool:
    """True when a sample plan_stats has keys for a TransferStep list."""
    steps = [TransferStep(source="A1", dest="B1", volume_ul=50.0)]
    s = plan_stats(steps)
    return isinstance(s, dict) and len(s) > 0
