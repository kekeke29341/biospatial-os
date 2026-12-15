"""Render a contact sheet of catalog proxy meshes (PyBullet) for visual QA.

    python experiments/render_labware_catalog.py
    -> docs/benchmarks/2026-11-10/labware_catalog_sheet.png
       docs/benchmarks/2026-11-10/videos/labware_catalog_orbit.mp4
"""
from __future__ import annotations

import math
import os
import sys
from pathlib import Path

import numpy as np
import pybullet as p
import pybullet_data

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from biospatial_os.labware_dataset import load_catalog


def _capture(w: int, h: int, eye, target) -> np.ndarray:
    view = p.computeViewMatrix(eye, target, [0, 0, 1])
    proj = p.computeProjectionMatrixFOV(50.0, w / h, 0.05, 5.0)
    _, _, rgba, _, _ = p.getCameraImage(
        w, h, view, proj, renderer=p.ER_TINY_RENDERER,
    )
    rgba = np.reshape(np.asarray(rgba, dtype=np.uint8), (h, w, 4))
    return rgba[:, :, :3].copy()


def main() -> int:
    cat = load_catalog()
    ids = cat.labware_ids()
    if not ids:
        print("empty catalog — run datasets/biospatial-labware/scripts/build_catalog.py")
        return 1

    client = p.connect(p.DIRECT)
    p.setAdditionalSearchPath(pybullet_data.getDataPath())
    p.setGravity(0, 0, -9.81)
    p.loadURDF("plane.urdf")

    # Place items on a grid
    n = len(ids)
    cols = int(math.ceil(math.sqrt(n)))
    spacing = 0.22
    bodies = []
    for i, lid in enumerate(ids):
        rec = cat.labware[lid]
        mesh = cat.resolve_asset(rec["assets"]["proxy_mesh"])
        r, c = divmod(i, cols)
        x = (c - (cols - 1) / 2) * spacing
        y = ((n - 1) // cols / 2 - r) * spacing
        z = rec["size_mm"]["z"] / 2000.0 + 0.001
        rgba = rec["optics"].get("typical_color_rgba", [0.8, 0.8, 0.8, 1])
        if mesh.exists():
            col = p.createCollisionShape(p.GEOM_MESH, fileName=str(mesh), meshScale=[1, 1, 1])
            vis = p.createVisualShape(p.GEOM_MESH, fileName=str(mesh), rgbaColor=rgba,
                                      meshScale=[1, 1, 1])
        else:
            sx = rec["size_mm"]["x"] / 1000
            sy = rec["size_mm"]["y"] / 1000
            sz = rec["size_mm"]["z"] / 1000
            col = p.createCollisionShape(p.GEOM_BOX, halfExtents=[sx / 2, sy / 2, sz / 2])
            vis = p.createVisualShape(p.GEOM_BOX, halfExtents=[sx / 2, sy / 2, sz / 2],
                                      rgbaColor=rgba)
        bid = p.createMultiBody(0, col, vis, [x, y, z])
        bodies.append((lid, bid, (x, y, z)))

    out_dir = ROOT / "docs" / "benchmarks" / "2026-11-10"
    out_dir.mkdir(parents=True, exist_ok=True)
    sheet = _capture(
        1280, 720,
        eye=[0.0, -1.1, 0.85],
        target=[0.0, 0.0, 0.05],
    )
    # burn title
    sheet[:36] = (sheet[:36].astype(np.float32) * 0.25).astype(np.uint8)
    try:
        import imageio.v2 as imageio
        sheet_path = out_dir / "labware_catalog_sheet.png"
        imageio.imwrite(sheet_path, sheet)
        print("wrote", sheet_path)

        frames = []
        for k in range(60):
            az = math.radians(20 + k * 6)
            eye = [1.2 * math.sin(az), -1.2 * math.cos(az), 0.75]
            frames.append(_capture(960, 544, eye, [0, 0, 0.05]))
        vid = out_dir / "videos" / "labware_catalog_orbit.mp4"
        vid.parent.mkdir(parents=True, exist_ok=True)
        imageio.mimsave(vid, frames, fps=20)
        print("wrote", vid, f"({len(ids)} SKUs)")
    finally:
        p.disconnect(client)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
