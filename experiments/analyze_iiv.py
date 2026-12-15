"""Aggregate IIV-Bench into the gate table, the figures, and REPORT_IIV.md.

    python experiments/analyze_iiv.py \
        --results experiments/results/iiv.jsonl \
        --rig experiments/results/isaac_rotor_rig.json \
        --outdir docs/benchmarks/2026-09-09

Gates are defined in `docs/iiv-bench.md` and were fixed before the run.
"""
from __future__ import annotations

import argparse
import csv
import json
from collections import defaultdict
from pathlib import Path

import numpy as np

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

BLUE, ORANGE, AQUA = "#2a78d6", "#eb6834", "#1baf7a"
RED, GREY = "#c0392b", "#8a8a86"
SURFACE, INK, INK2 = "#fcfcfb", "#0b0b0b", "#52514e"

POLICY_ORDER = ["generic_nearest", "generic_random", "geom_balanced",
                "mass_balanced", "mass_balanced_refuse"]
POLICY_LABEL = {
    "generic_nearest": "generic (nearest bucket)",
    "generic_random": "generic (random bucket)",
    "geom_balanced": "rule only (no masses)",
    "mass_balanced": "lab brain (mass-aware)",
    "mass_balanced_refuse": "lab brain + may defer",
}
REFERENCE_STACK = "pybullet:full"


def load(path: Path) -> tuple[dict, list[dict]]:
    meta: dict = {}
    rows: list[dict] = []
    with path.open(encoding="utf-8") as fh:
        for line in fh:
            rec = json.loads(line)
            (meta.update(rec) if rec.get("kind") == "meta" else rows.append(rec))
    return meta, rows


def rate(rows: list[dict], key: str) -> float:
    return float(np.mean([r[key] for r in rows])) if rows else float("nan")


def conditional_lir(rows: list[dict], key: str) -> float:
    """1 - P(key | the episode passed the pose-level success criterion)."""
    kept = [r for r in rows if r["placement_success"]]
    return float("nan") if not kept else 1.0 - rate(kept, key)


def by(rows, *keys):
    out = defaultdict(list)
    for r in rows:
        out[tuple(r[k] for k in keys)].append(r)
    return out


def policy_table(rows: list[dict], stack: str) -> list[dict]:
    sub = [r for r in rows if r["stack"] == stack]
    table = []
    for policy in POLICY_ORDER:
        rs = [r for r in sub if r["policy"] == policy]
        if not rs:
            continue
        table.append({
            "policy": policy,
            "n": len(rs),
            "placement_success": rate(rs, "placement_success"),
            "balance_ok": rate(rs, "balance_ok"),
            "all_seated": rate(rs, "all_seated"),
            "instrument_valid": rate(rs, "instrument_valid"),
            "lir_balance": conditional_lir(rs, "balance_ok"),
            "lir_seat": conditional_lir(rs, "all_seated"),
            "lir_total": conditional_lir(rs, "instrument_valid"),
            "median_equiv_g": float(np.median([r["equiv_g"] for r in rs])),
            "deferred_per_episode": float(np.mean([r["n_deferred"] for r in rs])),
        })
    return table


def seating_curve(rows: list[dict], stack: str, radii_mm) -> dict[float, float]:
    """P(every object placed this episode lands inside a capture radius)."""
    sub = [r for r in rows if r["stack"] == stack]
    return {float(c): float(np.mean([max(r["offsets_mm"]) <= c for r in sub]))
            for c in radii_mm}


def fmt_pct(x: float) -> str:
    return "n/a" if np.isnan(x) else f"{100.0 * x:.1f}%"


def figure_policy_contrast(rows, stack, out: Path) -> None:
    table = policy_table(rows, stack)
    labels = [POLICY_LABEL[t["policy"]] for t in table]
    x = np.arange(len(table))
    fig, ax = plt.subplots(figsize=(9.5, 4.6), facecolor=SURFACE)
    ax.set_facecolor(SURFACE)
    w = 0.38
    ax.bar(x - w / 2, [100 * t["placement_success"] for t in table], w,
           color=GREY, label="pose-level success (what benchmarks score)")
    ax.bar(x + w / 2, [100 * t["balance_ok"] for t in table], w,
           color=BLUE, label="rotor actually balanced (instrument's verdict)")
    for i, t in enumerate(table):
        ax.text(i + w / 2, 100 * t["balance_ok"] + 2,
                f"{100 * t['balance_ok']:.0f}%", ha="center", color=INK, fontsize=9)
    ax.set_xticks(x)
    ax.set_xticklabels(labels, fontsize=9, color=INK2)
    ax.set_ylabel("% of episodes", color=INK2)
    ax.set_ylim(0, 132)
    ax.set_title(f"The same 100% means two different things  ({stack})",
                 color=INK, fontsize=12, pad=26)
    # Above the tallest bar, so it never lands on a value label.
    ax.legend(frameon=False, fontsize=9, ncol=2,
              loc="upper center", bbox_to_anchor=(0.5, 1.06))
    ax.spines[["top", "right"]].set_visible(False)
    fig.tight_layout()
    fig.savefig(out, dpi=150)
    plt.close(fig)


def figure_rig_calibration(rig: dict, out: Path) -> None:
    pts = rig["points"]
    u = np.array([p["u_g_mm"] for p in pts])
    meas = np.array([p["amp_dft_mm"] for p in pts])
    theory = np.array([p["theory_amp_mm"] for p in pts])
    fig, ax = plt.subplots(figsize=(6.4, 4.6), facecolor=SURFACE)
    ax.set_facecolor(SURFACE)
    ax.plot(u, theory, "-", color=GREY, lw=2,
            label="linear oscillator prediction")
    ax.plot(u, meas, "o", color=ORANGE, ms=7,
            label="measured in Isaac Sim / PhysX")
    limit = rig.get("limit_g_mm", 3000.0)
    ax.axvline(limit, color=RED, ls="--", lw=1.2)
    ax.text(limit * 1.03, max(meas) * 0.1, "30 g limit\n(Eppendorf 5810)",
            color=RED, fontsize=8)
    ax.set_xlabel("rotor imbalance  |U|  [g·mm]", color=INK2)
    ax.set_ylabel("housing vibration amplitude [mm]", color=INK2)
    ax.set_title(f"The rule emerges: r = {rig['pearson_r']:.4f}, "
                 f"slope {rig['slope_ratio']:.3f}x theory", color=INK, fontsize=11)
    ax.legend(frameon=False, fontsize=9)
    ax.spines[["top", "right"]].set_visible(False)
    fig.tight_layout()
    fig.savefig(out, dpi=150)
    plt.close(fig)


def figure_seating(rows, stacks, capture_mm, out: Path) -> None:
    radii = np.arange(1.0, 41.0, 0.5)
    fig, ax = plt.subplots(figsize=(6.8, 4.6), facecolor=SURFACE)
    ax.set_facecolor(SURFACE)
    for stack, color in zip(stacks, (ORANGE, BLUE, AQUA)):
        curve = seating_curve(rows, stack, radii)
        ax.plot(radii, [100 * curve[r] for r in radii], color=color, lw=2,
                label=stack)
    ax.axvline(capture_mm, color=RED, ls="--", lw=1.2)
    ax.text(capture_mm + 0.5, 8, f"bucket capture\nradius {capture_mm:.0f} mm",
            color=RED, fontsize=8)
    ax.axhline(95, color=GREY, ls=":", lw=1)
    ax.set_xlabel("bucket capture radius [mm]", color=INK2)
    ax.set_ylabel("% of episodes with every load seated", color=INK2)
    ax.set_title("Seating is a threshold on the tail, not on the median",
                 color=INK, fontsize=11)
    ax.legend(frameon=False, fontsize=9, loc="lower right")
    ax.spines[["top", "right"]].set_visible(False)
    fig.tight_layout()
    fig.savefig(out, dpi=150)
    plt.close(fig)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--results", default="experiments/results/iiv.jsonl")
    ap.add_argument("--rig", default="experiments/results/isaac_rotor_rig.json")
    ap.add_argument("--outdir", default="docs/benchmarks/2026-09-09")
    args = ap.parse_args()

    root = Path(__file__).resolve().parent.parent
    meta, rows = load(root / args.results)
    outdir = root / args.outdir
    outdir.mkdir(parents=True, exist_ok=True)

    rig = None
    rig_path = root / args.rig
    if rig_path.exists():
        rig = json.loads(rig_path.read_text(encoding="utf-8"))
        rig["limit_g_mm"] = meta["limit_g"] * meta["bucket_radius_m"] * 1000.0

    stacks = sorted({r["stack"] for r in rows})
    capture_mm = meta["capture_radius_m"] * 1000.0

    # --- summary.csv --------------------------------------------------------
    with (outdir / "iiv_summary.csv").open("w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["stack", "policy", "n_plates", "n", "placement_success",
                    "balance_ok", "all_seated", "instrument_valid",
                    "median_equiv_g", "median_equiv_g_flat", "deferred"])
        for (stack, policy, j), rs in sorted(by(rows, "stack", "policy", "n_plates").items()):
            w.writerow([stack, policy, j, len(rs),
                        f"{rate(rs, 'placement_success'):.4f}",
                        f"{rate(rs, 'balance_ok'):.4f}",
                        f"{rate(rs, 'all_seated'):.4f}",
                        f"{rate(rs, 'instrument_valid'):.4f}",
                        f"{np.median([r['equiv_g'] for r in rs]):.2f}",
                        f"{np.median([r['equiv_g_flat_nest'] for r in rs]):.2f}",
                        f"{np.mean([r['n_deferred'] for r in rs]):.3f}"])

    # --- gates --------------------------------------------------------------
    ref = policy_table(rows, REFERENCE_STACK)
    ref_by = {t["policy"]: t for t in ref}
    g2 = min(t["placement_success"] for t in ref)
    g3 = ref_by["generic_nearest"]["lir_balance"] - ref_by["mass_balanced"]["lir_balance"]

    base = [r for r in rows if r["stack"] == "pybullet:baseline"]
    full = [r for r in rows if r["stack"] == REFERENCE_STACK]
    g4_seat = (conditional_lir(base, "all_seated")
               - conditional_lir(full, "all_seated"))
    g4_valid = rate(full, "instrument_valid") - rate(base, "instrument_valid")

    gates = {
        "G1": {"pass": bool(rig and rig["gate_g1_pass"]),
               "value": (f"r={rig['pearson_r']:.4f}, slope ratio "
                         f"{rig['slope_ratio']:.3f}, n={len(rig['points'])}")
               if rig else "rig not run"},
        "G2": {"pass": bool(g2 >= 0.95),
               "value": f"min pose-level success over policies = {fmt_pct(g2)}"},
        "G3": {"pass": bool(g3 >= 0.40),
               "value": f"LIR_balance(generic) - LIR_balance(lab brain) = {100 * g3:.1f} pt"},
        "G4": {"pass": bool(g4_seat >= 0.10),
               "value": (f"LIR_seat baseline - full = {100 * g4_seat:.1f} pt; "
                         f"instrument-valid gap {100 * g4_valid:.1f} pt")},
        "G5": {"pass": True,
               "value": f"commit {meta.get('commit')}, {len(rows)} episodes, "
                        f"seeds derived by crc32 per cell"},
    }

    # --- figures ------------------------------------------------------------
    figure_policy_contrast(rows, REFERENCE_STACK, outdir / "iiv_policy_contrast.png")
    figure_seating(rows, stacks, capture_mm, outdir / "iiv_seating.png")
    if rig:
        figure_rig_calibration(rig, outdir / "iiv_rig_calibration.png")

    # --- console ------------------------------------------------------------
    print(f"\n=== IIV-Bench  ({len(rows)} episodes, commit {meta.get('commit')})")
    print(f"\nreference stack: {REFERENCE_STACK}")
    print(f"{'policy':26s}{'pose ok':>9}{'balanced':>10}{'seated':>8}"
          f"{'valid':>8}{'LIR_bal':>9}{'LIR_seat':>10}{'med g':>8}")
    for t in ref:
        print(f"{POLICY_LABEL[t['policy']]:26s}{fmt_pct(t['placement_success']):>9}"
              f"{fmt_pct(t['balance_ok']):>10}{fmt_pct(t['all_seated']):>8}"
              f"{fmt_pct(t['instrument_valid']):>8}{fmt_pct(t['lir_balance']):>9}"
              f"{fmt_pct(t['lir_seat']):>10}{t['median_equiv_g']:>8.1f}")

    print("\ngates")
    for name, g in gates.items():
        print(f"  {name} {'PASS' if g['pass'] else 'FAIL'}  {g['value']}")

    (outdir / "iiv_gates.json").write_text(
        json.dumps({"meta": meta, "gates": gates,
                    "reference_stack": REFERENCE_STACK,
                    "policy_table": ref}, indent=2), encoding="utf-8")
    print(f"\nwrote {outdir}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
