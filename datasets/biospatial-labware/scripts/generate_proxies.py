#!/usr/bin/env python3
"""Generate *lab-looking* parametric OBJ proxies (original geometry, PolyForm Noncommercial 1.0.0).

v0.2 visuals: skirts, wells, tube inserts, centrifuge housing/lid/panel —
readable as wet-lab gear, not anonymous gray bricks.
"""
from __future__ import annotations

import argparse
import math
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "assets" / "proxies"

SBS_X = 127.76 / 1000.0
SBS_Y = 85.48 / 1000.0


def _write_obj(path: Path, verts: list[tuple[float, float, float]],
               faces: list[tuple[int, int, int]], name: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as fh:
        fh.write(f"# BioSpatial labware proxy v0.2 — {name}\n")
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


def _cyl(cx, cy, z0, z1, r, segs=12, capped=True):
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


def _cone(cx, cy, z0, z1, r0, r1, segs=10):
    verts, faces = [], []
    for i in range(segs):
        th = 2 * math.pi * i / segs
        verts.append((cx + r0 * math.cos(th), cy + r0 * math.sin(th), z0))
    for i in range(segs):
        th = 2 * math.pi * i / segs
        verts.append((cx + r1 * math.cos(th), cy + r1 * math.sin(th), z1))
    for i in range(segs):
        j = (i + 1) % segs
        faces += [(i, j, j + segs), (i, j + segs, i + segs)]
    tip = len(verts)
    verts.append((cx, cy, z1))
    if r1 < 1e-6:
        for i in range(segs):
            j = (i + 1) % segs
            faces.append((tip, i + segs, j + segs))
    return verts, faces


def _merge(parts):
    verts, faces = [], []
    for v, f in parts:
        base = len(verts)
        verts.extend(v)
        faces.extend((a + base + 1, b + base + 1, c + base + 1) for a, b, c in f)
    return verts, faces


def make_microplate(path: Path, height: float, rows: int, cols: int,
                    well_d: float, pitch: float, name: str,
                    every: int = 1) -> None:
    """Clear-ish plate body + skirt + recessed wells (lab-readable)."""
    sx, sy, sz = SBS_X, SBS_Y, height
    skirt_h = min(0.006, sz * 0.35)
    deck_h = sz - skirt_h
    parts = []
    # outer skirt (slightly larger footprint flare)
    parts.append(_box(0, 0, -sz / 2 + skirt_h / 2, sx * 1.01, sy * 1.01, skirt_h))
    # main deck
    parts.append(_box(0, 0, -sz / 2 + skirt_h + deck_h / 2, sx * 0.98, sy * 0.98, deck_h))
    # raised rim
    rim_t = 0.002
    rim_h = 0.0025
    z_rim = sz / 2 - rim_h / 2
    parts.append(_box(0, sy / 2 - rim_t, z_rim, sx, rim_t * 2, rim_h))
    parts.append(_box(0, -sy / 2 + rim_t, z_rim, sx, rim_t * 2, rim_h))
    parts.append(_box(sx / 2 - rim_t, 0, z_rim, rim_t * 2, sy - 4 * rim_t, rim_h))
    parts.append(_box(-sx / 2 + rim_t, 0, z_rim, rim_t * 2, sy - 4 * rim_t, rim_h))
    # wells
    r = well_d / 2 * 0.92
    depth = min(deck_h * 0.75, 0.010)
    x0 = -((cols - 1) * pitch) / 2
    y0 = -((rows - 1) * pitch) / 2
    z_top = sz / 2 - 0.0005
    for ri in range(rows):
        for ci in range(cols):
            if (ri + ci) % every:
                continue
            cx = x0 + ci * pitch
            cy = y0 + ri * pitch
            # well wall (open cylinder)
            parts.append(_cyl(cx, cy, z_top - depth, z_top, r, segs=10, capped=False))
            # well floor
            parts.append(_box(cx, cy, z_top - depth, r * 1.6, r * 1.6, 0.0008))
    _write_obj(path, *_merge(parts), name)


def make_tube_rack(path: Path, height: float, rows: int, cols: int,
                   hole_d: float, pitch: float, tube_h: float, name: str) -> None:
    """Colored rack deck + tubes with conical tips and caps."""
    sx, sy, sz = SBS_X, SBS_Y, height
    parts = []
    parts.append(_box(0, 0, -sz / 2 + 0.004, sx, sy, 0.008))  # base
    parts.append(_box(0, 0, 0.0, sx * 0.96, sy * 0.96, sz * 0.55))  # deck
    # side walls
    wh = sz * 0.7
    parts.append(_box(0, sy / 2 - 0.003, 0.01, sx, 0.006, wh))
    parts.append(_box(0, -sy / 2 + 0.003, 0.01, sx, 0.006, wh))
    x0 = -((cols - 1) * pitch) / 2
    y0 = -((rows - 1) * pitch) / 2
    r = hole_d / 2 * 0.85
    for ri in range(rows):
        for ci in range(cols):
            cx = x0 + ci * pitch
            cy = y0 + ri * pitch
            z_deck = sz * 0.25
            # hole collar
            parts.append(_cyl(cx, cy, z_deck, z_deck + 0.006, r * 1.15, segs=10, capped=False))
            # tube body
            th = tube_h
            z1 = z_deck + 0.004
            z0 = z1 - th * 0.75
            parts.append(_cyl(cx, cy, z0, z1, r * 0.92, segs=10, capped=False))
            # conical bottom
            parts.append(_cone(cx, cy, z0 - th * 0.18, z0, r * 0.15, r * 0.92, segs=8))
            # colored cap
            parts.append(_cyl(cx, cy, z1, z1 + 0.008, r * 1.05, segs=10, capped=True))
    _write_obj(path, *_merge(parts), name)


def make_tip_rack(path: Path, name: str = "96 tip rack") -> None:
    sx, sy, sz = SBS_X, SBS_Y, 0.060
    parts = [_box(0, 0, 0, sx, sy, sz * 0.45)]
    pitch, rows, cols = 0.009, 8, 12
    x0 = -((cols - 1) * pitch) / 2
    y0 = -((rows - 1) * pitch) / 2
    z0 = sz * 0.22
    for ri in range(rows):
        for ci in range(cols):
            if (ri + ci) % 2:  # density for file size
                continue
            cx = x0 + ci * pitch
            cy = y0 + ri * pitch
            # pipette tip cone pointing up
            parts.append(_cone(cx, cy, z0, z0 + 0.045, 0.0028, 0.0004, segs=8))
            parts.append(_cyl(cx, cy, z0 - 0.004, z0, 0.0032, segs=8, capped=True))
    _write_obj(path, *_merge(parts), name)


def make_centrifuge(path: Path, name: str = "benchtop centrifuge") -> None:
    parts = []
    # main housing
    parts.append(_box(0, 0, 0.0, 0.34, 0.38, 0.22))
    # front foot / toe-kick
    parts.append(_box(0, -0.16, -0.12, 0.34, 0.06, 0.04))
    # lid (slightly open look: raised hinge block)
    parts.append(_box(0, 0.02, 0.14, 0.30, 0.30, 0.04))
    # lid window inset
    parts.append(_box(0, 0.0, 0.162, 0.16, 0.16, 0.008))
    # control panel slab on front
    parts.append(_box(0, -0.175, 0.04, 0.22, 0.03, 0.10))
    # display / buttons as raised chips
    parts.append(_box(-0.05, -0.188, 0.06, 0.06, 0.01, 0.035))
    parts.append(_box(0.05, -0.188, 0.055, 0.025, 0.01, 0.025))
    parts.append(_box(0.09, -0.188, 0.055, 0.025, 0.01, 0.025))
    # rotor visible under window
    parts.append(_cyl(0, 0.0, 0.08, 0.12, 0.11, segs=28, capped=True))
    # four bucket lugs
    for i in range(4):
        th = math.pi / 2 * i + math.pi / 4
        bx = 0.08 * math.cos(th)
        by = 0.08 * math.sin(th)
        parts.append(_box(bx, by, 0.115, 0.045, 0.025, 0.018))
    # brand bar (visual accent strip)
    parts.append(_box(0, -0.175, 0.10, 0.20, 0.008, 0.012))
    _write_obj(path, *_merge(parts), name)


def make_thermocycler(path: Path) -> None:
    parts = [
        _box(0, 0, 0, 0.30, 0.36, 0.16),
        _box(0, 0.0, 0.10, SBS_X, SBS_Y, 0.05),  # block
        _box(0, -0.14, 0.04, 0.22, 0.04, 0.08),   # panel
        _box(-0.04, -0.155, 0.05, 0.07, 0.01, 0.04),
    ]
    # 8x12 well dimples on block (sparse)
    pitch = 0.009
    x0, y0 = -5.5 * pitch, -3.5 * pitch
    for ri in range(0, 8, 2):
        for ci in range(0, 12, 2):
            parts.append(_cyl(x0 + ci * pitch, y0 + ri * pitch, 0.118, 0.128,
                              0.0028, segs=8, capped=True))
    _write_obj(path, *_merge(parts), "thermocycler 96")


def make_balance(path: Path) -> None:
    parts = [
        _box(0, 0, 0, 0.24, 0.34, 0.08),
        _box(0, 0.02, 0.06, 0.14, 0.14, 0.02),  # pan
        _box(0, -0.12, 0.05, 0.16, 0.05, 0.06),  # display
        _cyl(0, 0.02, 0.07, 0.085, 0.055, segs=20, capped=True),
    ]
    _write_obj(path, *_merge(parts), "analytical balance")


def make_petri(path: Path) -> None:
    parts = [
        _cyl(0, 0, 0.0, 0.012, 0.045, segs=28, capped=True),
        _cyl(0, 0, 0.012, 0.015, 0.047, segs=28, capped=False),  # rim
        _cyl(0, 0, 0.015, 0.016, 0.048, segs=28, capped=True),   # lid lip
    ]
    _write_obj(path, *_merge(parts), "petri 90 mm")


def make_tube(path: Path, d: float, h: float, name: str) -> None:
    r = d / 2
    parts = [
        _cyl(0, 0, -h * 0.35, h * 0.35, r * 0.95, segs=14, capped=False),
        _cone(0, 0, -h * 0.5, -h * 0.35, r * 0.12, r * 0.95, segs=10),
        _cyl(0, 0, h * 0.35, h * 0.42, r * 1.05, segs=14, capped=True),  # cap
    ]
    _write_obj(path, *_merge(parts), name)


def make_reservoir(path: Path) -> None:
    sx, sy, sz = SBS_X, SBS_Y, 0.040
    parts = [_box(0, 0, 0, sx, sy, sz)]
    # 12 column dividers
    for i in range(1, 12):
        x = -SBS_X / 2 + i * (SBS_X / 12)
        parts.append(_box(x, 0, 0.005, 0.0015, sy * 0.9, sz * 0.7))
    _write_obj(path, *_merge(parts), "12-column reservoir")


def make_vortex(path: Path) -> None:
    parts = [
        _box(0, 0, 0, 0.14, 0.16, 0.08),
        _cyl(0, 0, 0.04, 0.09, 0.035, segs=16, capped=True),  # rubber cup
        _box(0.04, -0.06, 0.02, 0.03, 0.02, 0.02),  # dial
    ]
    _write_obj(path, *_merge(parts), "vortex mixer")


def make_heat_block(path: Path) -> None:
    parts = [
        _box(0, 0, 0, 0.20, 0.28, 0.08),
        _box(0, 0.02, 0.06, 0.14, 0.18, 0.05),  # metal block
    ]
    # tube holes 4x6
    for r in range(4):
        for c in range(6):
            x = -0.05 + c * 0.02
            y = -0.04 + r * 0.03
            parts.append(_cyl(x, y, 0.075, 0.095, 0.006, segs=8, capped=True))
    _write_obj(path, *_merge(parts), "dry heat block")


def make_mini_centrifuge(path: Path) -> None:
    parts = [
        _cyl(0, 0, 0.0, 0.10, 0.10, segs=24, capped=True),
        _cyl(0, 0, 0.10, 0.125, 0.102, segs=24, capped=True),  # lid
        _cyl(0, 0, 0.125, 0.132, 0.04, segs=16, capped=True),  # window
        _box(0, -0.095, 0.04, 0.08, 0.02, 0.05),  # panel
    ]
    _write_obj(path, *_merge(parts), "mini centrifuge")


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--out", type=Path, default=OUT)
    args = ap.parse_args()
    out = args.out
    out.mkdir(parents=True, exist_ok=True)

    jobs = [
        ("microplate_96_shallow.obj",
         lambda p: make_microplate(p, 0.0145, 8, 12, 0.0065, 0.009, "96-well shallow")),
        ("microplate_96_deep.obj",
         lambda p: make_microplate(p, 0.041, 8, 12, 0.0075, 0.009, "96-well deepwell")),
        ("microplate_384.obj",
         lambda p: make_microplate(p, 0.0145, 16, 24, 0.0032, 0.0045, "384-well", every=2)),
        ("pcr_plate_96.obj",
         lambda p: make_microplate(p, 0.020, 8, 12, 0.0055, 0.009, "96-well PCR")),
        ("tube_rack_15ml_24.obj",
         lambda p: make_tube_rack(p, 0.060, 4, 6, 0.017, 0.020, 0.10, "15 mL rack")),
        ("tube_rack_50ml_12.obj",
         lambda p: make_tube_rack(p, 0.080, 3, 4, 0.030, 0.032, 0.11, "50 mL rack")),
        ("tip_rack_96.obj", lambda p: make_tip_rack(p)),
        ("reservoir_12_column.obj", lambda p: make_reservoir(p)),
        ("petri_90mm.obj", lambda p: make_petri(p)),
        ("tube_15ml.obj", lambda p: make_tube(p, 0.017, 0.120, "15 mL tube")),
        ("tube_50ml.obj", lambda p: make_tube(p, 0.029, 0.115, "50 mL tube")),
        ("cryovial_2ml.obj", lambda p: make_tube(p, 0.012, 0.048, "2 mL cryovial")),
        ("centrifuge_benchtop.obj", lambda p: make_centrifuge(p)),
        ("balance_analytical.obj", lambda p: make_balance(p)),
        ("thermocycler_96.obj", lambda p: make_thermocycler(p)),
        ("vortex_mixer.obj", lambda p: make_vortex(p)),
        ("heat_block_dry.obj", lambda p: make_heat_block(p)),
        ("mini_centrifuge.obj", lambda p: make_mini_centrifuge(p)),
    ]
    for fname, fn in jobs:
        fn(out / fname)
        print("wrote", fname)
    print(f"done: {len(jobs)} meshes -> {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
