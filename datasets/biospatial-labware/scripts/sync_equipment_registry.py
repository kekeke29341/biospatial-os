#!/usr/bin/env python3
"""Materialize pending equipment_registry entries into catalog + box proxies.

    python datasets/biospatial-labware/scripts/sync_equipment_registry.py
    python datasets/biospatial-labware/scripts/sync_equipment_registry.py --limit 4
"""
from __future__ import annotations

import argparse
import json
import math
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REG = ROOT / "catalog" / "equipment_registry.json"
INST = ROOT / "catalog" / "instruments"
PROXY = ROOT / "assets" / "proxies"
MANIFEST = ROOT / "manifest.json"


def _box_obj(path: Path, sx: float, sy: float, sz: float, name: str) -> None:
    hx, hy, hz = sx / 2, sy / 2, sz / 2
    verts = [
        (-hx, -hy, 0), (hx, -hy, 0), (hx, hy, 0), (-hx, hy, 0),
        (-hx, -hy, sz), (hx, -hy, sz), (hx, hy, sz), (-hx, hy, sz),
    ]
    # Add a front panel bevel cue
    verts += [
        (-hx * 0.6, -hy - 0.002, sz * 0.25),
        (hx * 0.6, -hy - 0.002, sz * 0.25),
        (hx * 0.6, -hy - 0.002, sz * 0.55),
        (-hx * 0.6, -hy - 0.002, sz * 0.55),
    ]
    faces = [
        (1, 2, 3), (1, 3, 4), (5, 8, 7), (5, 7, 6),
        (1, 5, 6), (1, 6, 2), (2, 6, 7), (2, 7, 3),
        (3, 7, 8), (3, 8, 4), (4, 8, 5), (4, 5, 1),
        (9, 10, 11), (9, 11, 12),
    ]
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as fh:
        fh.write(f"# BioSpatial night proxy — {name}\n# PolyForm-Noncommercial-1.0.0 — original parametric geometry. Commercial use requires a separate license.\n")
        for x, y, z in verts:
            fh.write(f"v {x:.6f} {y:.6f} {z:.6f}\n")
        for a, b, c in faces:
            fh.write(f"f {a} {b} {c}\n")


def _instrument_json(eq: dict) -> dict:
    sx, sy, sz = eq["size_m"]
    return {
        "id": eq["id"],
        "name": eq["name"],
        "category": eq["category"],
        "size_mm": {
            "x": round(sx * 1000, 1),
            "y": round(sy * 1000, 1),
            "z": round(sz * 1000, 1),
        },
        "mass_kg": max(1.0, sx * sy * sz * 400),
        "load_interfaces": [],
        "adjudication": {"mode": "none", "reference": "night-build fixture"},
        "assets": {"proxy_mesh": f"assets/proxies/{eq['id']}.obj"},
        "tags": ["university_wet_lab", "night_build", eq.get("zone", "other")],
        "notes": f"Night-build proxy from equipment_registry; zone={eq.get('zone')}",
    }


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--limit", type=int, default=6)
    args = ap.parse_args()

    reg = json.loads(REG.read_text(encoding="utf-8"))
    pending = [e for e in reg["equipment"] if e.get("status") != "done"]
    batch = pending[: args.limit]
    created = []
    for eq in batch:
        mesh = PROXY / f"{eq['id']}.obj"
        sx, sy, sz = eq["size_m"]
        _box_obj(mesh, sx, sy, sz, eq["name"])
        rec = _instrument_json(eq)
        (INST / f"{eq['id']}.json").write_text(
            json.dumps(rec, indent=2) + "\n", encoding="utf-8",
        )
        eq["status"] = "done"
        created.append(eq["id"])
        print("created", eq["id"], f"{sx:.2f}x{sy:.2f}x{sz:.2f}m")

    REG.write_text(json.dumps(reg, indent=2) + "\n", encoding="utf-8")

    # Refresh manifest from disk
    lw = sorted(p.stem for p in (ROOT / "catalog" / "labware").glob("*.json"))
    ins = sorted(p.stem for p in INST.glob("*.json"))
    sc = sorted(p.stem for p in (ROOT / "catalog" / "scenes").glob("*.json"))
    man = {
        "name": "biospatial-labware",
        "version": "0.3.0-night",
        "license": "PolyForm-Noncommercial-1.0.0",
        "description": "Open parametric labware + instrument + scene catalog for bio-lab Physical AI",
        "counts": {"labware": len(lw), "instruments": len(ins), "scenes": len(sc)},
        "labware_ids": lw,
        "instrument_ids": ins,
        "scene_ids": sc,
        "schema": {
            "labware": "schema/labware.schema.json",
            "instrument": "schema/instrument.schema.json",
            "scene": "schema/scene.schema.json",
        },
    }
    MANIFEST.write_text(json.dumps(man, indent=2) + "\n", encoding="utf-8")
    print("manifest instruments", len(ins), "created_this_run", created)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
