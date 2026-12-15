"""Compile + render the photo-referenced MuJoCo wet-lab room.

Writes:
  docs/benchmarks/2026-11-13/mujoco_reference_wetlab_overview.png
  docs/benchmarks/2026-11-13/mujoco_reference_gaps.json  (via write_assets)
"""
from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "docs" / "benchmarks" / "2026-11-13"


def main() -> int:
    import sys

    if str(ROOT) not in sys.path:
        sys.path.insert(0, str(ROOT))
    from biospatial_os.sim_mujoco.reference_wetlab import (
        GAP_INVENTORY,
        ASSET_XML,
        load_reference_model,
        write_assets,
    )

    summary = write_assets()
    model, data = load_reference_model()

    import mujoco

    # Settle freejoint consumables (Batch 18 physics layer)
    for _ in range(200):
        mujoco.mj_step(model, data)

    OUT.mkdir(parents=True, exist_ok=True)
    renderer = mujoco.Renderer(model, height=720, width=1280)
    shots = {}
    for cam in (
        "overview", "hero_bench", "hero_tc", "hero_physics", "hero_phys_tc",
        "hero_experiment", "hero_pcr", "hero_tc_work", "hero_cold",
        "hero_ngs", "hero_hood", "hero_logistics",
        "equipment", "cold", "culture",
        "tc_suite", "molbio", "imaging", "freezer_farm",
        "genomics", "climate", "histology",
    ):
        cid = mujoco.mj_name2id(model, mujoco.mjtObj.mjOBJ_CAMERA, cam)
        if cid < 0 and cam != "overview":
            continue
        if cid >= 0:
            renderer.update_scene(data, camera=cam)
        else:
            renderer.update_scene(data)
        rgb = renderer.render()
        path = OUT / f"mujoco_reference_wetlab_{cam}.png"
        try:
            import imageio.v2 as imageio
            imageio.imwrite(path, rgb)
        except Exception:
            from PIL import Image
            Image.fromarray(rgb).save(path)
        shots[cam] = str(path.relative_to(ROOT)).replace("\\", "/")
    renderer.close()

    bodies = []
    for i in range(model.nbody):
        name = mujoco.mj_id2name(model, mujoco.mjtObj.mjOBJ_BODY, i) or f"body_{i}"
        bodies.append(name)

    report = {
        **summary,
        "nq": int(model.nq),
        "nbody": int(model.nbody),
        "ngeom": int(model.ngeom),
        "bodies": bodies,
        "shots": shots,
        "shot": shots.get("overview", ""),
        "gap_ids": [g["id"] for g in GAP_INVENTORY],
        "xml_exists": ASSET_XML.exists(),
    }
    (OUT / "mujoco_reference_wetlab_report.json").write_text(
        json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    print(f"gaps={len(GAP_INVENTORY)} nbody={model.nbody} ngeom={model.ngeom}")
    print(f"xml={ASSET_XML}")
    print(f"shots={list(shots)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
