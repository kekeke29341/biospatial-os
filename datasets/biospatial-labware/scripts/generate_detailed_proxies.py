#!/usr/bin/env python3
"""Build *detailed* original OBJ proxies from equipment_registry + silhouette notes.

No vendor CAD. LOD: 0=box stub, 1=chassis+panel, 2=recognizable silhouette.
Each run upgrades up to --limit instruments by one LOD step.

    python datasets/biospatial-labware/scripts/generate_detailed_proxies.py --limit 4
"""
from __future__ import annotations

import argparse
import json
import math
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REG = ROOT / "catalog" / "equipment_registry.json"
PROXY = ROOT / "assets" / "proxies"
INST = ROOT / "catalog" / "instruments"


def _write_obj(path: Path, verts, faces, name: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as fh:
        fh.write(f"# BioSpatial detailed proxy LOD — {name}\n")
        fh.write("# PolyForm-Noncommercial-1.0.0 — original parametric geometry. Commercial use requires a separate license.\n")
        for x, y, z in verts:
            fh.write(f"v {x:.6f} {y:.6f} {z:.6f}\n")
        for a, b, c in faces:
            fh.write(f"f {a} {b} {c}\n")


def _box(cx, cy, cz, sx, sy, sz):
    hx, hy, hz = sx / 2, sy / 2, sz / 2
    c = [
        (cx - hx, cy - hy, cz - hz), (cx + hx, cy - hy, cz - hz),
        (cx + hx, cy + hy, cz - hz), (cx - hx, cy + hy, cz - hz),
        (cx - hx, cy - hy, cz + hz), (cx + hx, cy - hy, cz + hz),
        (cx + hx, cy + hy, cz + hz), (cx - hx, cy + hy, cz + hz),
    ]
    quads = [(0, 1, 2, 3), (4, 7, 6, 5), (0, 4, 5, 1),
             (1, 5, 6, 2), (2, 6, 7, 3), (3, 7, 4, 0)]
    faces = []
    for a, b, c_, d in quads:
        faces += [(a, b, c_), (a, c_, d)]
    return c, faces


def _cyl(cx, cy, z0, z1, r, segs=16, capped=True):
    verts, faces = [], []
    for z in (z0, z1):
        for i in range(segs):
            th = 2 * math.pi * i / segs
            verts.append((cx + r * math.cos(th), cy + r * math.sin(th), z))
    for i in range(segs):
        j = (i + 1) % segs
        faces += [(i, j, j + segs), (i, j + segs, i + segs)]
    if capped:
        b = len(verts); verts.append((cx, cy, z0))
        t = len(verts); verts.append((cx, cy, z1))
        for i in range(segs):
            j = (i + 1) % segs
            faces.append((b, j, i))
            faces.append((t, i + segs, j + segs))
    return verts, faces


def _merge(parts):
    verts, faces = [], []
    for v, f in parts:
        base = len(verts)
        verts.extend(v)
        faces.extend((a + base + 1, b + base + 1, c + base + 1) for a, b, c in f)
    return verts, faces


def lod0_box(sx, sy, sz):
    return [_box(0, 0, sz / 2, sx, sy, sz)]


def lod1_panel(sx, sy, sz):
    parts = lod0_box(sx, sy, sz)
    parts.append(_box(0, -sy / 2 + 0.01, sz * 0.45, sx * 0.55, 0.02, sz * 0.28))
    parts.append(_box(-sx * 0.2, -sy / 2 + 0.005, sz * 0.55, 0.04, 0.015, 0.03))
    return parts


def build_centrifuge(sx, sy, sz, lod: int):
    parts = [_box(0, 0, sz * 0.45, sx, sy, sz * 0.9)]
    parts.append(_cyl(0, 0, sz * 0.15, sz * 0.85, min(sx, sy) * 0.42, segs=24))
    parts.append(_cyl(0, 0, sz * 0.85, sz * 0.98, min(sx, sy) * 0.44, segs=24))
    parts.append(_cyl(0, 0, sz * 0.95, sz * 1.02, min(sx, sy) * 0.18, segs=16))
    parts.append(_box(0, -sy / 2 + 0.015, sz * 0.35, sx * 0.5, 0.025, sz * 0.25))
    if lod >= 2:
        parts.append(_cyl(0, 0, sz * 0.55, sz * 0.62, min(sx, sy) * 0.22, segs=20))
        for i in range(4):
            th = math.pi / 2 * i + math.pi / 4
            r = min(sx, sy) * 0.25
            parts.append(_box(r * math.cos(th), r * math.sin(th), sz * 0.58,
                              0.04, 0.02, 0.02))
    return parts


def build_thermocycler(sx, sy, sz, lod: int):
    parts = [_box(0, 0, sz / 2, sx, sy, sz)]
    parts.append(_box(0, 0.02, sz * 0.85, sx * 0.85, sy * 0.55, 0.03))  # lid
    parts.append(_box(0, -0.02, sz * 0.72, 0.13, 0.09, 0.04))  # block
    parts.append(_box(0, -sy / 2 + 0.02, sz * 0.4, sx * 0.55, 0.02, sz * 0.25))
    if lod >= 2:
        pitch = 0.009
        for r in range(4):
            for c in range(6):
                parts.append(_cyl((c - 2.5) * pitch, (r - 1.5) * pitch - 0.02,
                                  sz * 0.74, sz * 0.78, 0.0025, segs=8))
    return parts


def build_plate_reader(sx, sy, sz, lod: int):
    parts = [_box(0, 0, sz / 2, sx, sy, sz)]
    parts.append(_box(0, -sy / 2 + 0.04, sz * 0.35, 0.14, 0.08, 0.03))  # tray
    parts.append(_box(0, -sy / 2 + 0.015, sz * 0.55, sx * 0.45, 0.02, sz * 0.2))
    if lod >= 2:
        parts.append(_box(0, 0, sz * 0.9, sx * 0.7, sy * 0.5, 0.04))  # lid hump
    return parts


def build_liquid_handler(sx, sy, sz, lod: int):
    parts = [
        _box(0, 0, 0.04, sx * 0.95, sy * 0.95, 0.08),  # base
        _box(0, 0, sz * 0.55, sx * 0.9, sy * 0.05, sz * 0.9),  # back wall
        _box(0, sy * 0.4, sz * 0.55, sx * 0.9, 0.04, sz * 0.9),
        _box(0, -sy * 0.4, sz * 0.55, sx * 0.9, 0.04, sz * 0.9),
    ]
    # deck
    parts.append(_box(0, 0, 0.12, sx * 0.75, sy * 0.7, 0.03))
    # gantry
    parts.append(_box(0, 0, sz * 0.65, sx * 0.7, 0.04, 0.04))
    parts.append(_box(-sx * 0.15, 0, sz * 0.45, 0.06, 0.06, 0.25))
    if lod >= 2:
        for i in range(4):
            parts.append(_box(-sx * 0.15 + i * 0.012, 0, sz * 0.28, 0.008, 0.008, 0.08))
        # SBS slots
        for i in range(3):
            parts.append(_box(-0.15 + i * 0.14, -0.05, 0.14, 0.128, 0.086, 0.01))
    return parts


def build_bsc(sx, sy, sz, lod: int):
    parts = [_box(0, 0, sz / 2, sx, sy, sz)]
    # sash opening
    parts.append(_box(0, -sy / 2 + 0.03, sz * 0.45, sx * 0.85, 0.02, sz * 0.45))
    parts.append(_box(0, 0, sz * 0.2, sx * 0.8, sy * 0.7, 0.04))  # work surface
    if lod >= 2:
        parts.append(_box(0, 0, sz * 0.95, sx * 0.9, sy * 0.9, 0.08))  # HEPA head
        parts.append(_box(-sx * 0.35, -sy / 2 + 0.02, sz * 0.7, 0.08, 0.03, 0.12))
    return parts


def build_fridge(sx, sy, sz, lod: int):
    parts = [_box(0, 0, sz / 2, sx, sy, sz)]
    parts.append(_box(0, -sy / 2 + 0.02, sz / 2, sx * 0.85, 0.03, sz * 0.85))
    parts.append(_box(sx * 0.35, -sy / 2 + 0.005, sz * 0.5, 0.03, 0.02, 0.25))  # handle
    if lod >= 2:
        parts.append(_box(0, -sy / 2 + 0.01, sz * 0.85, 0.12, 0.02, 0.08))  # display
    return parts


def build_ult(sx, sy, sz, lod: int):
    parts = build_fridge(sx, sy, sz, lod)
    parts.append(_box(0, -sy / 2 + 0.025, sz * 0.55, sx * 0.7, 0.02, sz * 0.55))
    return parts


def build_vortex(sx, sy, sz, lod: int):
    parts = [_box(0, 0, sz * 0.3, sx, sy, sz * 0.55)]
    parts.append(_cyl(0, 0, sz * 0.55, sz * 0.9, min(sx, sy) * 0.28, segs=16))
    if lod >= 2:
        parts.append(_box(sx * 0.25, -sy / 2 + 0.02, sz * 0.35, 0.04, 0.02, 0.04))
    return parts


def build_heat_block(sx, sy, sz, lod: int):
    parts = [_box(0, 0, sz * 0.35, sx, sy, sz * 0.65)]
    parts.append(_box(0, 0.02, sz * 0.75, sx * 0.7, sy * 0.55, sz * 0.35))
    if lod >= 2:
        for r in range(3):
            for c in range(4):
                parts.append(_cyl((c - 1.5) * 0.03, (r - 1) * 0.035 + 0.02,
                                  sz * 0.85, sz * 0.95, 0.007, segs=8))
    return parts


def build_microscope(sx, sy, sz, lod: int):
    parts = [
        _box(0, 0, 0.04, sx, sy * 0.7, 0.08),
        _box(0, sy * 0.15, sz * 0.45, sx * 0.25, sy * 0.25, sz * 0.7),
        _cyl(0, -sy * 0.1, sz * 0.35, sz * 0.55, 0.06, segs=14),
        _box(0, -sy * 0.2, sz * 0.7, 0.12, 0.08, 0.06),
    ]
    if lod >= 2:
        parts.append(_cyl(0, -sy * 0.2, sz * 0.72, sz * 0.95, 0.035, segs=12))
    return parts


def build_autoclave(sx, sy, sz, lod: int):
    parts = [_box(0, 0, sz / 2, sx, sy, sz)]
    parts.append(_cyl(0, -sy / 2 + 0.05, sz * 0.25, sz * 0.75, min(sx, sz) * 0.28, segs=20))
    parts.append(_box(0, -sy / 2 + 0.02, sz * 0.85, sx * 0.4, 0.03, 0.08))
    return parts


def build_generic(sx, sy, sz, lod: int, category: str):
    if lod <= 0:
        return lod0_box(sx, sy, sz)
    if lod == 1:
        return lod1_panel(sx, sy, sz)
    # lod2 generic with top feature
    parts = lod1_panel(sx, sy, sz)
    parts.append(_box(0, 0, sz * 0.95, sx * 0.6, sy * 0.4, 0.04))
    if category in {"shaker", "vortex"}:
        parts.append(_cyl(0, 0, sz * 0.7, sz * 0.95, min(sx, sy) * 0.25, segs=14))
    return parts


BUILDERS = {
    "centrifuge": build_centrifuge,
    "thermocycler": build_thermocycler,
    "plate_reader": build_plate_reader,
    "liquid_handler": build_liquid_handler,
    "vortex": build_vortex,
    "heat_block": build_heat_block,
    "balance": lambda sx, sy, sz, lod: (
        [_box(0, 0, sz * 0.35, sx, sy, sz * 0.6),
         _cyl(0, 0.02, sz * 0.6, sz * 0.75, min(sx, sy) * 0.28, segs=16),
         _box(0, -sy / 2 + 0.02, sz * 0.4, sx * 0.5, 0.03, sz * 0.25)]
        if lod >= 1 else lod0_box(sx, sy, sz)
    ),
    "incubator": build_fridge,
    "fridge": build_fridge,
}


def refine_lod3(parts, sx, sy, sz, eid: str):
    """Extra silhouette cues once LOD2 is reached (feet, vents, bezels)."""
    parts = list(parts)
    # feet
    for dx, dy in ((-1, -1), (1, -1), (-1, 1), (1, 1)):
        parts.append(_box(dx * sx * 0.35, dy * sy * 0.35, 0.01, 0.04, 0.04, 0.02))
    # top vent grille strips
    for i in range(3):
        parts.append(_box((-1 + i) * sx * 0.15, sy * 0.35, sz * 0.98, sx * 0.12, 0.02, 0.015))
    # side cable channel
    parts.append(_box(sx / 2 - 0.02, 0, sz * 0.4, 0.03, sy * 0.4, sz * 0.5))
    if "centrifuge" in eid:
        parts.append(_cyl(0, 0, sz * 0.9, sz * 1.05, min(sx, sy) * 0.12, segs=16))
    if "reader" in eid or "washer" in eid:
        parts.append(_box(0, -sy / 2 + 0.05, sz * 0.25, 0.12, 0.06, 0.02))
    if "liquid_handler" in eid or "ot2" in eid:
        parts.append(_box(0, 0, sz * 0.92, sx * 0.85, sy * 0.85, 0.03))
    return parts


def refine_lod4(parts, sx, sy, sz, eid: str):
    """More part breakup: hinges, latches, ports, labels — still original geometry."""
    parts = list(parts)
    # front latch / handle cluster
    parts.append(_box(-sx * 0.25, -sy / 2 + 0.008, sz * 0.55, 0.05, 0.02, 0.04))
    parts.append(_box(sx * 0.25, -sy / 2 + 0.008, sz * 0.55, 0.05, 0.02, 0.04))
    # rear ports
    for i in range(3):
        parts.append(_cyl(sx / 2 - 0.01, (-1 + i) * sy * 0.15, sz * 0.3, sz * 0.38, 0.012, segs=10))
    # label plate
    parts.append(_box(0, -sy / 2 + 0.012, sz * 0.15, sx * 0.35, 0.01, 0.05))
    if "bsc" in eid or "biosafety" in eid or "fume" in eid:
        parts.append(_box(0, -sy / 2 + 0.04, sz * 0.75, sx * 0.7, 0.02, 0.08))  # sash rail
    if "incubator" in eid or "fridge" in eid or "freezer" in eid:
        for i in range(2):
            parts.append(_box(0, -sy / 2 + 0.03, sz * (0.35 + i * 0.3), sx * 0.75, 0.02, 0.03))
    if "ot2" in eid or "liquid_handler" in eid:
        for i in range(5):
            parts.append(_box(-0.2 + i * 0.09, 0.05, 0.15, 0.08, 0.12, 0.015))
    return parts


def build_for(eq: dict, lod: int):
    sx, sy, sz = eq["size_m"]
    cat = eq.get("category") or "other"
    eid = eq["id"]
    base_lod = min(lod, 2)
    if "biosafety" in eid or "fume_hood" in eid:
        parts = build_bsc(sx, sy, sz, base_lod)
    elif "minus80" in eid or "ult" in eid:
        parts = build_ult(sx, sy, sz, base_lod)
    elif "microscope" in eid:
        parts = build_microscope(sx, sy, sz, base_lod)
    elif "autoclave" in eid:
        parts = build_autoclave(sx, sy, sz, base_lod)
    elif "liquid_handler" in eid or "ot2" in eid:
        parts = build_liquid_handler(sx, sy, sz, base_lod)
    elif "plate_reader" in eid or "multimode" in eid:
        parts = build_plate_reader(sx, sy, sz, base_lod)
    elif "centrifuge" in eid or cat == "centrifuge":
        parts = build_centrifuge(sx, sy, sz, base_lod)
    elif "thermocycler" in eid or cat == "thermocycler":
        parts = build_thermocycler(sx, sy, sz, base_lod)
    elif cat in BUILDERS:
        parts = BUILDERS[cat](sx, sy, sz, base_lod)
    else:
        parts = build_generic(sx, sy, sz, base_lod, cat)
    if lod >= 3:
        parts = refine_lod3(parts, sx, sy, sz, eid)
    if lod >= 4:
        parts = refine_lod4(parts, sx, sy, sz, eid)
    if lod >= 5:
        parts = refine_lod5(parts, sx, sy, sz, eid)
    return parts


def refine_lod5(parts, sx, sy, sz, eid: str):
    """Fine surface breakup: bezels, casters, screen lip, sample tray rails."""
    parts = list(parts)
    # screen / bezel lip
    parts.append(_box(0, -sy / 2 + 0.018, sz * 0.62, sx * 0.4, 0.015, sz * 0.18))
    # caster hints
    for dx, dy in ((-1, -1), (1, -1), (-1, 1), (1, 1)):
        parts.append(_cyl(dx * sx * 0.38, dy * sy * 0.38, 0.0, 0.025, 0.02, segs=10))
    # sample tray rails on front instruments
    parts.append(_box(-sx * 0.15, -sy / 2 + 0.04, sz * 0.22, 0.02, 0.05, 0.01))
    parts.append(_box(sx * 0.15, -sy / 2 + 0.04, sz * 0.22, 0.02, 0.05, 0.01))
    if "thermocycler" in eid or "qpcr" in eid:
        parts.append(_box(0, 0.0, sz * 0.88, sx * 0.7, sy * 0.45, 0.02))
    if "microscope" in eid or "confocal" in eid:
        parts.append(_cyl(0, -sy * 0.15, sz * 0.5, sz * 0.85, 0.05, segs=14))
        parts.append(_box(0, -sy * 0.25, sz * 0.9, 0.1, 0.08, 0.05))
    if "centrifuge" in eid:
        for i in range(6):
            th = 2 * math.pi * i / 6
            r = min(sx, sy) * 0.2
            parts.append(_box(r * math.cos(th), r * math.sin(th), sz * 0.7, 0.03, 0.015, 0.02))
    return parts


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--limit", type=int, default=4)
    ap.add_argument("--target-lod", type=int, default=2)
    args = ap.parse_args()

    reg = json.loads(REG.read_text(encoding="utf-8"))
    # ensure mesh_lod field
    for eq in reg["equipment"]:
        eq.setdefault("mesh_lod", 0 if eq.get("status") == "done" else -1)

    # upgrade lowest LOD first
    candidates = sorted(
        [e for e in reg["equipment"] if e.get("status") == "done"],
        key=lambda e: (e.get("mesh_lod", 0), e["id"]),
    )
    upgraded = []
    for eq in candidates:
        cur = int(eq.get("mesh_lod", 0))
        if cur >= args.target_lod:
            continue
        new_lod = min(cur + 1, args.target_lod)
        parts = build_for(eq, new_lod)
        path = PROXY / f"{eq['id']}.obj"
        _write_obj(path, *_merge(parts), f"{eq['id']} lod{new_lod}")
        eq["mesh_lod"] = new_lod
        # keep instrument json asset pointer
        ip = INST / f"{eq['id']}.json"
        if ip.exists():
            rec = json.loads(ip.read_text(encoding="utf-8"))
            rec.setdefault("assets", {})["proxy_mesh"] = f"assets/proxies/{eq['id']}.obj"
            rec["notes"] = (rec.get("notes") or "") + f" | mesh_lod={new_lod}"
            ip.write_text(json.dumps(rec, indent=2) + "\n", encoding="utf-8")
        upgraded.append({"id": eq["id"], "lod": new_lod})
        print(f"upgraded {eq['id']} -> lod{new_lod}")
        if len(upgraded) >= args.limit:
            break

    REG.write_text(json.dumps(reg, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"upgraded": upgraded, "remaining_below_target": sum(
        1 for e in reg["equipment"]
        if e.get("status") == "done" and int(e.get("mesh_lod", 0)) < args.target_lod
    )}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
