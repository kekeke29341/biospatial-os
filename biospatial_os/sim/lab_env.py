"""Dress the sim as a university wet lab (epoxy bench, reagents, not toy checkers)."""
from __future__ import annotations

import math
from pathlib import Path

import numpy as np
import pybullet as p

from ..config import WORKSPACE

_TEX_DIR = Path(__file__).resolve().parents[2] / "datasets" / "biospatial-labware" / "textures"


def _ensure_textures() -> dict[str, int]:
    """Write small procedural PNGs once, load into PyBullet."""
    _TEX_DIR.mkdir(parents=True, exist_ok=True)
    ids: dict[str, int] = {}

    def _write(name: str, arr: np.ndarray) -> Path:
        path = _TEX_DIR / name
        if not path.exists():
            try:
                import imageio.v2 as imageio
                imageio.imwrite(path, arr)
            except Exception:
                # Fallback: raw PPM-ish via PIL if present, else skip
                try:
                    from PIL import Image
                    Image.fromarray(arr).save(path)
                except Exception:
                    return path
        return path

    # Epoxy bench: pale cool white with faint speckles
    rng = np.random.default_rng(7)
    bench = np.full((256, 256, 3), (242, 244, 246), dtype=np.uint8)
    speck = rng.integers(0, 256, size=(800, 2))
    for x, y in speck:
        bench[y % 256, x % 256] = (228, 230, 232)
    _write("epoxy_bench.png", bench)

    # Lab linoleum: muted teal-gray tiles
    floor = np.zeros((256, 256, 3), dtype=np.uint8)
    for y in range(256):
        for x in range(256):
            tile = ((x // 32) + (y // 32)) % 2
            floor[y, x] = (168, 178, 182) if tile else (158, 168, 172)
    _write("lab_linoleum.png", floor)

    # Wall: soft clinical white
    wall = np.full((128, 128, 3), (236, 238, 240), dtype=np.uint8)
    _write("lab_wall.png", wall)

    for key, fname in (
        ("bench", "epoxy_bench.png"),
        ("floor", "lab_linoleum.png"),
        ("wall", "lab_wall.png"),
    ):
        path = _TEX_DIR / fname
        if path.exists():
            try:
                ids[key] = p.loadTexture(str(path))
            except Exception:
                pass
    return ids


def _box(half, rgba, pos, mass=0.0, collision=True) -> int:
    col = p.createCollisionShape(p.GEOM_BOX, halfExtents=half) if collision else -1
    vis = p.createVisualShape(p.GEOM_BOX, halfExtents=half, rgbaColor=rgba)
    return p.createMultiBody(mass, col, vis, list(pos))


def _cyl(radius, height, rgba, pos, mass=0.0, collision=True) -> int:
    col = p.createCollisionShape(p.GEOM_CYLINDER, radius=radius, height=height) if collision else -1
    vis = p.createVisualShape(p.GEOM_CYLINDER, radius=radius, length=height, rgbaColor=rgba)
    return p.createMultiBody(mass, col, vis, list(pos))


def dress_wet_lab(*, table_id: int | None = None) -> dict[str, int]:
    """Add floor, cabinets, reagent shelf, waste, pipettes — lab furniture only."""
    bodies: dict[str, int] = {}
    tex = _ensure_textures()

    cx, cy, _ = WORKSPACE.table_center
    tw, td, th = WORKSPACE.table_size

    # Large linoleum slab (muted seafoam — classic lab vinyl, no checker)
    floor = _box([4.0, 4.0, 0.02], [0.55, 0.62, 0.60, 1.0], [cx, cy, -0.02])
    bodies["lab_floor"] = floor
    if "floor" in tex:
        try:
            p.changeVisualShape(floor, -1, textureUniqueId=tex["floor"])
        except Exception:
            pass
    # Tile seams (visual only) so the floor reads as vinyl, not a gray void
    for i in range(-3, 4):
        bodies[f"floor_seam_x_{i}"] = _box(
            [0.008, 3.5, 0.001], [0.48, 0.54, 0.52, 1.0],
            [cx + i * 0.45, cy, 0.001], collision=False,
        )
        bodies[f"floor_seam_y_{i}"] = _box(
            [3.5, 0.008, 0.001], [0.48, 0.54, 0.52, 1.0],
            [cx, cy + i * 0.45, 0.001], collision=False,
        )

    if table_id is not None:
        try:
            p.changeVisualShape(table_id, -1, rgbaColor=[0.95, 0.96, 0.97, 1.0])
            if "bench" in tex:
                p.changeVisualShape(table_id, -1, textureUniqueId=tex["bench"])
        except Exception:
            pass

    # Back wall (taller, wider — reads as room)
    wall = _box([1.6, 0.04, 0.85], [0.92, 0.93, 0.94, 1.0], [cx, cy + td / 2 + 0.06, 0.85])
    bodies["backsplash"] = wall
    if "wall" in tex:
        try:
            p.changeVisualShape(wall, -1, textureUniqueId=tex["wall"])
        except Exception:
            pass

    # Side return — kept short/low so hero cameras aren't blocked
    bodies["side_cabinet"] = _box(
        [0.05, 0.28, 0.28], [0.86, 0.87, 0.89, 1.0],
        [cx + tw / 2 + 0.06, cy + 0.18, 0.28],
    )

    # Upper shelf + denser reagent bottles (classic wet-lab signal)
    shelf_y = cy + td / 2 - 0.08
    bodies["shelf"] = _box([0.55, 0.14, 0.018], [0.82, 0.83, 0.85, 1.0], [cx + 0.1, shelf_y, 1.05])
    bottle_colors = [
        (0.15, 0.45, 0.30, 1), (0.78, 0.18, 0.18, 1), (0.12, 0.32, 0.72, 1),
        (0.92, 0.82, 0.15, 1), (0.55, 0.55, 0.58, 1), (0.95, 0.55, 0.15, 1),
        (0.45, 0.20, 0.55, 1), (0.20, 0.65, 0.55, 1),
    ]
    for i, color in enumerate(bottle_colors):
        dx = -0.40 + i * 0.11
        h = 0.09 + (i % 3) * 0.015
        r = 0.020
        # Visual-only reagents — don't steal arm IK / grasp collisions
        bodies[f"bottle_{i}"] = _cyl(
            r, h, color,
            [cx + 0.1 + dx, shelf_y, 1.05 + 0.018 + h / 2],
            collision=False,
        )
        bodies[f"cap_{i}"] = _cyl(
            r * 1.05, 0.012, (0.95, 0.95, 0.96, 1),
            [cx + 0.1 + dx, shelf_y, 1.05 + 0.018 + h + 0.006],
            collision=False,
        )
        bodies[f"label_{i}"] = _cyl(
            r * 1.02, 0.025, (0.95, 0.95, 0.90, 1),
            [cx + 0.1 + dx, shelf_y, 1.05 + 0.018 + h * 0.45],
            collision=False,
        )

    # Under-bench cabinet face + handles
    bodies["cabinet_front"] = _box(
        [tw / 2 - 0.03, 0.012, th / 2 - 0.03],
        [0.62, 0.66, 0.70, 1.0],
        [cx, cy - td / 2 + 0.015, th / 2 - 0.01],
    )
    for hx in (-0.18, 0.0, 0.18):
        bodies[f"handle_{hx}"] = _box(
            [0.06, 0.008, 0.008], [0.88, 0.88, 0.90, 1.0],
            [cx + hx, cy - td / 2 + 0.002, th * 0.55],
            collision=False,
        )

    # Safety strip / signage on wall
    bodies["safety_strip"] = _box(
        [0.28, 0.006, 0.10], [0.12, 0.38, 0.62, 1.0],
        [cx - 0.35, cy + td / 2 + 0.055, 0.78],
    )
    bodies["biohazard_sign"] = _box(
        [0.07, 0.006, 0.07], [0.92, 0.72, 0.08, 1.0],
        [cx + 0.25, cy + td / 2 + 0.055, 0.78],
        collision=False,
    )

    # Orange biohazard waste on floor beside bench
    waste_x, waste_y = cx + tw / 2 - 0.08, cy - td / 2 - 0.18
    bodies["waste_bin"] = _cyl(0.09, 0.28, (0.92, 0.45, 0.08, 1.0), [waste_x, waste_y, 0.14])
    bodies["waste_lid"] = _cyl(
        0.095, 0.03, (0.15, 0.15, 0.16, 1.0), [waste_x, waste_y, 0.29], collision=False,
    )
    bodies["waste_label"] = _box(
        [0.05, 0.002, 0.04], (0.95, 0.85, 0.1, 1.0),
        [waste_x, waste_y - 0.09, 0.18], collision=False,
    )

    # Pipette stand + colored pipettes (visual-only so demos keep working)
    stand_x, stand_y = cx - 0.22, cy + 0.28
    bodies["pipette_stand"] = _box(
        [0.06, 0.04, 0.055], [0.25, 0.28, 0.32, 1.0],
        [stand_x, stand_y, th + 0.055],
        collision=False,
    )
    for i, color in enumerate((
        (0.15, 0.55, 0.85, 1), (0.85, 0.25, 0.2, 1), (0.95, 0.75, 0.15, 1),
    )):
        px = stand_x - 0.03 + i * 0.03
        bodies[f"pipette_{i}"] = _cyl(
            0.008, 0.16, color, [px, stand_y, th + 0.11 + 0.08], collision=False,
        )
        bodies[f"pipette_tip_{i}"] = _cyl(
            0.004, 0.04, (0.9, 0.9, 0.85, 1),
            [px, stand_y, th + 0.11], collision=False,
        )

    # Kimwipe / tissue box
    bodies["kimwipe"] = _box(
        [0.06, 0.045, 0.04], [0.55, 0.72, 0.88, 1.0],
        [cx - 0.08, cy + 0.32, th + 0.04],
        collision=False,
    )

    # Under-cabinet light strip (emissive-looking pale yellow)
    bodies["light_strip"] = _box(
        [0.50, 0.02, 0.008], [1.0, 0.96, 0.75, 1.0],
        [cx + 0.1, shelf_y - 0.12, 1.00], collision=False,
    )

    return bodies
