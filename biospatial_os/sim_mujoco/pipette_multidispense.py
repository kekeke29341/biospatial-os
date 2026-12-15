"""Multi-dispense from one aspirate (electronic pipette mode).

Aspirate once, then dispense equal aliquots into N wells with the same tip.
Contamination across dest wells is expected and audited unless caller accepts it.
"""
from __future__ import annotations

from typing import Any

from biospatial_os.labrules.pipette import (
    Technique,
    WellState,
    detect_violations,
)
from biospatial_os.sim_mujoco.electric_pipette import ElectricPipette

MULTI_DISPENSE_MAX_DESTS = 96


def multi_dispense_max_dests() -> int:
    """Hard cap on destination wells for a single multi-dispense aspirate."""
    return int(MULTI_DISPENSE_MAX_DESTS)


def multi_dispense_need_ul(aliquot_ul: float, n_dests: int) -> float:
    """Total source volume required before clamping to pipette vmax."""
    return float(aliquot_ul) * float(max(0, int(n_dests)))


def multi_dispense_fits(source_ul: float, aliquot_ul: float, n_dests: int) -> bool:
    """True when ``source_ul`` covers ``multi_dispense_need_ul``."""
    return float(source_ul) + 1e-9 >= multi_dispense_need_ul(aliquot_ul, n_dests)


def multi_dispense_n_dests_ok(n_dests: int) -> bool:
    """True when ``1 <= n_dests <= multi_dispense_max_dests()``."""
    n = int(n_dests)
    return 1 <= n <= multi_dispense_max_dests()


def multi_dispense_guard(
    *,
    source_ul: float,
    aliquot_ul: float,
    n_dests: int,
) -> dict[str, Any]:
    """Preflight check for multi-dispense without running liquid ops."""
    ok_n = multi_dispense_n_dests_ok(n_dests)
    need = multi_dispense_need_ul(aliquot_ul, n_dests)
    fits = multi_dispense_fits(source_ul, aliquot_ul, n_dests)
    return {
        "ok": bool(ok_n and fits and float(aliquot_ul) > 0.0),
        "n_dests_ok": ok_n,
        "fits": fits,
        "need_ul": need,
        "source_ul": float(source_ul),
        "aliquot_ul": float(aliquot_ul),
        "n_dests": int(n_dests),
        "max_dests": multi_dispense_max_dests(),
        "shortfall_ul": max(0.0, need - float(source_ul)),
    }


def multi_dispense(
    *,
    source: WellState,
    dests: list[WellState],
    aliquot_ul: float,
    accept_tip_reuse: bool = True,
    use_mujoco: bool = False,
    reverse: bool = False,
    reverse_overage_ul: float = 0.0,
    dump_to_waste: bool = False,
) -> dict[str, Any]:
    """Aspirate ``aliquot_ul * n`` (clamped to range) then dispense to each dest."""
    n = len(dests)
    if n == 0:
        return {"ok": False, "error": "no_dests", "results": []}
    max_dests = multi_dispense_max_dests()
    if n > max_dests:
        return {
            "ok": False,
            "error": "too_many_dests",
            "n_dests": n,
            "max_dests": max_dests,
            "results": [],
        }
    if float(aliquot_ul) <= 0.0:
        return {
            "ok": False,
            "error": "nonpositive_aliquot",
            "aliquot_ul": float(aliquot_ul),
            "results": [],
        }
    if float(source.volume_ul) <= 0.0:
        return {
            "ok": False,
            "error": "empty_source",
            "source_ul": float(source.volume_ul),
            "results": [],
        }
    # Fail fast when source cannot cover even the unclamped total.
    total = aliquot_ul * n
    if float(source.volume_ul) + 1e-9 < total:
        return {
            "ok": False,
            "error": "insufficient_source",
            "source_ul": float(source.volume_ul),
            "need_ul": float(total),
            "results": [],
        }
    pip = ElectricPipette(use_mujoco=use_mujoco)
    pip.try_attach_tip(depth_m=0.005)
    # Clamp total into pipette range by reducing aliquot if needed.
    spec = pip.spec
    if total > spec.vmax_ul:
        aliquot_ul = spec.vmax_ul / n
        total = aliquot_ul * n
    if total < spec.vmin_ul:
        return {"ok": False, "error": "total_below_vmin", "total_ul": total}

    pip.set_volume(total)
    over = reverse_overage_ul if reverse_overage_ul > 0 else (0.1 * total if reverse else 0.0)
    tech = Technique(
        immersion_m=0.003,
        prewet=True,
        reverse=bool(reverse),
        reverse_overage_ul=float(over),
    )
    asp = pip.aspirate(source, technique=tech)
    results = []
    for d in dests:
        # Same tip across dests: will flag tip_reuse on 2nd+ aspirate; here we
        # only dispense, so reuse flag appears when last_well changes on dispense.
        rep = pip.dispense(d, volume_ul=aliquot_ul, technique=tech)
        results.append(
            {
                "well": d.well_id,
                "ul": rep.transferred_ul,
                "violations": list(rep.violations),
            }
        )
    waste_ul = 0.0
    waste = WellState("waste", volume_ul=0.0, capacity_ul=50_000.0, contents_id="waste")
    if reverse and pip.state.tip.volume_ul > 0.05:
        w = pip.dispense(waste, blowout=True, technique=tech)
        waste_ul = w.transferred_ul
    # Full tip dump bypasses cling so residual mass lands in waste before eject.
    if dump_to_waste and pip.state.tip.volume_ul > 0.0:
        residual = float(pip.state.tip.volume_ul)
        waste.volume_ul += residual
        pip.state.tip.volume_ul = 0.0
        pip.state.tip.contents_id = "empty"
        waste_ul += residual
        pip.state.log("dump_to_waste", discarded_ul=residual, waste_ul=waste.volume_ul)
    pip.eject()
    viols = detect_violations(pip.audit())
    if accept_tip_reuse:
        viols = [v for v in viols if v["event"] != "tip_reuse_contamination"]
    return {
        "protocol": "multi_dispense",
        "aspirate_ul": asp.transferred_ul,
        "aliquot_ul": aliquot_ul,
        "n_dests": n,
        "source_remaining_ul": float(source.volume_ul),
        "reverse": bool(reverse),
        "dump_to_waste": bool(dump_to_waste),
        "waste_ul": waste_ul,
        "results": results,
        "violations": viols,
        "ok": asp.ok and len(viols) == 0,
        "dest_volumes_ul": {d.well_id: d.volume_ul for d in dests},
        "tip_ready_after": False,
        "n_results": len(results),
    }

def multi_dispense_aliquot_ok(aliquot_ul: float) -> bool:
    """True when aliquot volume is strictly positive."""
    return float(aliquot_ul) > 0.0

def multi_dispense_preflight(
    *,
    source_ul: float,
    aliquot_ul: float,
    n_dests: int,
) -> dict[str, Any]:
    """Alias for ``multi_dispense_guard`` with explicit aliquot positivity."""
    g = multi_dispense_guard(source_ul=source_ul, aliquot_ul=aliquot_ul, n_dests=n_dests)
    g["aliquot_ok"] = multi_dispense_aliquot_ok(aliquot_ul)
    g["ok"] = bool(g["ok"] and g["aliquot_ok"])
    return g

def multi_dispense_capacity_ul(aliquot_ul: float) -> int:
    """Max dest count that fits in ``MULTI_DISPENSE_MAX_DESTS`` for positive aliquot."""
    if float(aliquot_ul) <= 0.0:
        return 0
    return multi_dispense_max_dests()

def multi_dispense_ok_shape(result: dict[str, Any]) -> bool:
    """True when a multi_dispense result dict has required success keys."""
    required = ("ok", "n_dests", "results", "n_results", "tip_ready_after")
    return all(k in result for k in required)

def multi_dispense_error_of(result: dict[str, Any]) -> str | None:
    """Return ``error`` key from a failed multi_dispense result, else None."""
    if result.get("ok"):
        return None
    err = result.get("error")
    return None if err is None else str(err)

def multi_dispense_n_ok(result: dict[str, Any]) -> bool:
    """True when ``n_results`` equals ``n_dests`` on a result dict."""
    try:
        return int(result.get("n_results", -1)) == int(result.get("n_dests", -2))
    except (TypeError, ValueError):
        return False

def multi_dispense_is_ok(result: dict[str, Any]) -> bool:
    """True when result reports ``ok`` and shaped counts match."""
    return bool(result.get("ok")) and multi_dispense_ok_shape(result) and multi_dispense_n_ok(result)

def multi_dispense_result_keys() -> tuple[str, ...]:
    """Required keys for ``multi_dispense_ok_shape``."""
    return ("ok", "n_dests", "results", "n_results", "tip_ready_after")

def multi_dispense_shape_complete(result: dict[str, Any]) -> bool:
    """True when every ``multi_dispense_result_keys`` entry is present."""
    return all(k in result for k in multi_dispense_result_keys())

def multi_dispense_ready(
    *,
    source_ul: float,
    aliquot_ul: float,
    n_dests: int,
) -> bool:
    """True when preflight guard reports ok."""
    return bool(multi_dispense_preflight(source_ul=source_ul, aliquot_ul=aliquot_ul, n_dests=n_dests)["ok"])

def multi_dispense_need_ok(
    *,
    source_ul: float,
    aliquot_ul: float,
    n_dests: int,
) -> bool:
    """True when guard shortfall is zero (source covers need)."""
    return float(multi_dispense_guard(source_ul=source_ul, aliquot_ul=aliquot_ul, n_dests=n_dests)["shortfall_ul"]) <= 0.0

def multi_dispense_fits_ok(
    *,
    source_ul: float,
    aliquot_ul: float,
    n_dests: int,
) -> bool:
    """Alias for ``multi_dispense_fits`` with keyword args."""
    return multi_dispense_fits(source_ul, aliquot_ul, n_dests)

def multi_dispense_guard_ok(
    *,
    source_ul: float,
    aliquot_ul: float,
    n_dests: int,
) -> bool:
    """True when ``multi_dispense_guard`` reports ok."""
    return bool(multi_dispense_guard(source_ul=source_ul, aliquot_ul=aliquot_ul, n_dests=n_dests).get("ok"))

def multi_dispense_n_dests_ready(n_dests: int) -> bool:
    """True when ``n_dests`` is within multi-dispense limits."""
    return multi_dispense_n_dests_ok(n_dests)

def multi_dispense_aliquot_ready(aliquot_ul: float) -> bool:
    """Alias for ``multi_dispense_aliquot_ok``."""
    return multi_dispense_aliquot_ok(aliquot_ul)

def multi_dispense_capacity_ready(aliquot_ul: float) -> int:
    """Alias for ``multi_dispense_capacity_ul``."""
    return multi_dispense_capacity_ul(aliquot_ul)

def multi_dispense_preflight_ok(
    *,
    source_ul: float,
    aliquot_ul: float,
    n_dests: int,
) -> bool:
    """Alias for ``multi_dispense_ready``."""
    return multi_dispense_ready(source_ul=source_ul, aliquot_ul=aliquot_ul, n_dests=n_dests)

def multi_dispense_max_ok(n_dests: int) -> bool:
    """True when ``n_dests`` ≤ ``multi_dispense_max_dests``."""
    return int(n_dests) <= int(multi_dispense_max_dests())

def multi_dispense_need_ul_of(*, aliquot_ul: float, n_dests: int) -> float:
    """Keyword wrapper for ``multi_dispense_need_ul``."""
    return float(multi_dispense_need_ul(aliquot_ul, n_dests))

def multi_dispense_pipeline_ready(
    *,
    source_ul: float,
    aliquot_ul: float,
    n_dests: int,
) -> bool:
    """True when max/n_dests/need/guard all pass."""
    return (
        multi_dispense_max_ok(n_dests)
        and multi_dispense_n_dests_ready(n_dests)
        and multi_dispense_need_ok(source_ul=source_ul, aliquot_ul=aliquot_ul, n_dests=n_dests)
        and multi_dispense_guard_ok(source_ul=source_ul, aliquot_ul=aliquot_ul, n_dests=n_dests)
    )

def multi_dispense_shape_ready(result: dict[str, Any]) -> bool:
    """Alias for ``multi_dispense_shape_complete``."""
    return multi_dispense_shape_complete(result)

def multi_dispense_keys_ready() -> bool:
    """True when required result keys tuple is non-empty."""
    return len(multi_dispense_result_keys()) > 0

def multi_dispense_milestone_ok(
    *,
    source_ul: float,
    aliquot_ul: float,
    n_dests: int,
) -> bool:
    """True when pipeline ready and keys ready."""
    return multi_dispense_keys_ready() and multi_dispense_pipeline_ready(
        source_ul=source_ul, aliquot_ul=aliquot_ul, n_dests=n_dests
    )

def multi_dispense_fits_ready(
    *,
    source_ul: float,
    aliquot_ul: float,
    n_dests: int,
) -> bool:
    """Alias for ``multi_dispense_fits_ok``."""
    return multi_dispense_fits_ok(source_ul=source_ul, aliquot_ul=aliquot_ul, n_dests=n_dests)

def multi_dispense_gate_ok(
    *,
    source_ul: float,
    aliquot_ul: float,
    n_dests: int,
) -> bool:
    """True when milestone and fits ready."""
    return multi_dispense_milestone_ok(
        source_ul=source_ul, aliquot_ul=aliquot_ul, n_dests=n_dests
    ) and multi_dispense_fits_ready(
        source_ul=source_ul, aliquot_ul=aliquot_ul, n_dests=n_dests
    )

def multidispense_all_gates_ok(
    *,
    source_ul: float,
    aliquot_ul: float,
    n_dests: int,
) -> bool:
    """Alias for ``multi_dispense_gate_ok``."""
    return multi_dispense_gate_ok(source_ul=source_ul, aliquot_ul=aliquot_ul, n_dests=n_dests)

def multi_dispense_aliquot_gate_ok(aliquot_ul: float) -> bool:
    """True when aliquot is ready/ok."""
    return multi_dispense_aliquot_ready(aliquot_ul)

def multi_dispense_keys_nonempty() -> bool:
    """Alias for ``multi_dispense_keys_ready``."""
    return multi_dispense_keys_ready()

def multi_dispense_max_positive() -> bool:
    """True when max dests is positive."""
    return int(multi_dispense_max_dests()) > 0

def multi_dispense_health_ok(
    *,
    source_ul: float = 200.0,
    aliquot_ul: float = 50.0,
    n_dests: int = 2,
) -> bool:
    """True when multi gates, keys, max positive."""
    return (
        multidispense_all_gates_ok(source_ul=source_ul, aliquot_ul=aliquot_ul, n_dests=n_dests)
        and multi_dispense_keys_nonempty()
        and multi_dispense_max_positive()
    )
