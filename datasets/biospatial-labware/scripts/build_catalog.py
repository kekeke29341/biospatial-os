#!/usr/bin/env python3
"""Write v0 catalog JSON + regenerate proxy meshes + manifest.

WARNING: this generator overwrites the curated catalog files currently
committed. It is not part of ``scripts/ci.sh``; use ``validate_catalog.py``
for verification. Regenerating may change files relative to the committed
catalog.
"""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CAT_LW = ROOT / "catalog" / "labware"
CAT_IN = ROOT / "catalog" / "instruments"
CAT_SC = ROOT / "catalog" / "scenes"


def _w(path: Path, obj: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, indent=2) + "\n", encoding="utf-8")
    print("catalog", path.relative_to(ROOT))


def labware() -> list[dict]:
    rgba_clear = [0.85, 0.87, 0.90, 0.55]
    rgba_blue = [0.20, 0.45, 0.85, 1.0]
    rgba_yellow = [0.95, 0.85, 0.30, 1.0]
    rgba_white = [0.92, 0.92, 0.94, 1.0]
    records = [
        dict(
            id="ansi_sbs_96_shallow",
            name="96-well microplate (shallow, SBS)",
            category="microplate",
            standard="ANSI/SLAS 1-2004",
            footprint="sbs",
            size_mm={"x": 127.76, "y": 85.48, "z": 14.5},
            well_grid={"rows": 8, "cols": 12, "pitch_mm": 9.0, "well_diameter_mm": 6.5},
            mass_g={"empty_min": 40, "empty_max": 55, "filled_min": 60, "filled_max": 100},
            optics={"transparency": "translucent", "typical_color_rgba": rgba_clear},
            grasp={"graspable": True, "preferred": "long_side", "min_finger_span_mm": 86},
            assets={"proxy_mesh": "assets/proxies/microplate_96_shallow.obj"},
            tags=["university_wet_lab", "centrifuge_load", "sbs"],
            notes="Generic SBS shallow plate proxy. Not a vendor SKU clone.",
        ),
        dict(
            id="ansi_sbs_96_deepwell",
            name="96-well deepwell plate 2 mL class (SBS)",
            category="deepwell",
            standard="ANSI/SLAS 1-2004",
            footprint="sbs",
            size_mm={"x": 127.76, "y": 85.48, "z": 41.0},
            well_grid={"rows": 8, "cols": 12, "pitch_mm": 9.0, "well_diameter_mm": 7.5},
            mass_g={"empty_min": 90, "empty_max": 130, "filled_min": 150, "filled_max": 320},
            optics={"transparency": "translucent", "typical_color_rgba": rgba_clear},
            grasp={"graspable": True, "preferred": "long_side", "min_finger_span_mm": 86},
            assets={"proxy_mesh": "assets/proxies/microplate_96_deep.obj"},
            tags=["university_wet_lab", "centrifuge_load", "sbs", "heavy"],
        ),
        dict(
            id="ansi_sbs_384",
            name="384-well microplate (SBS)",
            category="microplate",
            standard="ANSI/SLAS 1-2004",
            footprint="sbs",
            size_mm={"x": 127.76, "y": 85.48, "z": 14.5},
            well_grid={"rows": 16, "cols": 24, "pitch_mm": 4.5, "well_diameter_mm": 3.2},
            mass_g={"empty_min": 45, "empty_max": 60, "filled_min": 55, "filled_max": 90},
            optics={"transparency": "translucent", "typical_color_rgba": rgba_clear},
            grasp={"graspable": True, "preferred": "long_side", "min_finger_span_mm": 86},
            assets={"proxy_mesh": "assets/proxies/microplate_384.obj"},
            tags=["university_wet_lab", "sbs", "high_density"],
        ),
        dict(
            id="ansi_sbs_pcr_96",
            name="96-well PCR plate (SBS)",
            category="pcr_plate",
            standard="ANSI/SLAS 1-2004",
            footprint="sbs",
            size_mm={"x": 127.76, "y": 85.48, "z": 20.0},
            well_grid={"rows": 8, "cols": 12, "pitch_mm": 9.0, "well_diameter_mm": 5.5},
            mass_g={"empty_min": 25, "empty_max": 40, "filled_min": 40, "filled_max": 70},
            optics={"transparency": "translucent", "typical_color_rgba": rgba_clear},
            grasp={"graspable": True, "preferred": "skirt", "min_finger_span_mm": 86},
            assets={"proxy_mesh": "assets/proxies/pcr_plate_96.obj"},
            tags=["university_wet_lab", "thermocycler", "sbs"],
        ),
        dict(
            id="tube_rack_15ml_24",
            name="24-place 15 mL conical tube rack (SBS footprint)",
            category="tube_rack",
            footprint="sbs",
            size_mm={"x": 127.76, "y": 85.48, "z": 60.0},
            well_grid={"rows": 4, "cols": 6, "pitch_mm": 20.0, "well_diameter_mm": 17.0},
            mass_g={"empty_min": 80, "empty_max": 120, "filled_min": 200, "filled_max": 500},
            optics={"transparency": "opaque", "typical_color_rgba": rgba_blue},
            grasp={"graspable": True, "preferred": "long_side", "min_finger_span_mm": 86},
            assets={"proxy_mesh": "assets/proxies/tube_rack_15ml_24.obj"},
            tags=["university_wet_lab", "sbs"],
        ),
        dict(
            id="tube_rack_50ml_12",
            name="12-place 50 mL conical tube rack (SBS footprint)",
            category="tube_rack",
            footprint="sbs",
            size_mm={"x": 127.76, "y": 85.48, "z": 80.0},
            well_grid={"rows": 3, "cols": 4, "pitch_mm": 32.0, "well_diameter_mm": 30.0},
            mass_g={"empty_min": 100, "empty_max": 150, "filled_min": 300, "filled_max": 800},
            optics={"transparency": "opaque", "typical_color_rgba": rgba_blue},
            grasp={"graspable": True, "preferred": "long_side", "min_finger_span_mm": 86},
            assets={"proxy_mesh": "assets/proxies/tube_rack_50ml_12.obj"},
            tags=["university_wet_lab", "sbs"],
        ),
        dict(
            id="tip_rack_96_universal",
            name="96 pipette tip rack (SBS)",
            category="tip_rack",
            footprint="sbs",
            size_mm={"x": 127.76, "y": 85.48, "z": 60.0},
            well_grid={"rows": 8, "cols": 12, "pitch_mm": 9.0, "well_diameter_mm": 5.0},
            mass_g={"empty_min": 50, "empty_max": 90, "filled_min": 70, "filled_max": 140},
            optics={"transparency": "opaque", "typical_color_rgba": rgba_yellow},
            grasp={"graspable": True, "preferred": "long_side", "min_finger_span_mm": 86},
            assets={"proxy_mesh": "assets/proxies/tip_rack_96.obj"},
            tags=["university_wet_lab", "liquid_handler", "sbs"],
        ),
        dict(
            id="reservoir_12_column",
            name="12-column reagent reservoir (SBS)",
            category="reservoir",
            footprint="sbs",
            size_mm={"x": 127.76, "y": 85.48, "z": 40.0},
            mass_g={"empty_min": 40, "empty_max": 70, "filled_min": 80, "filled_max": 250},
            optics={"transparency": "translucent", "typical_color_rgba": rgba_clear},
            grasp={"graspable": True, "preferred": "long_side", "min_finger_span_mm": 86},
            assets={"proxy_mesh": "assets/proxies/reservoir_12_column.obj"},
            tags=["university_wet_lab", "sbs"],
        ),
        dict(
            id="petri_90mm",
            name="Petri dish 90 mm",
            category="petri",
            footprint="none",
            size_mm={"x": 90.0, "y": 90.0, "z": 15.0},
            mass_g={"empty_min": 12, "empty_max": 20, "filled_min": 20, "filled_max": 45},
            optics={"transparency": "transparent", "typical_color_rgba": [0.9, 0.9, 0.92, 0.35]},
            grasp={"graspable": True, "preferred": "body", "min_finger_span_mm": 92},
            assets={"proxy_mesh": "assets/proxies/petri_90mm.obj"},
            tags=["university_wet_lab", "microbiology"],
        ),
        dict(
            id="tube_15ml_conical",
            name="15 mL conical centrifuge tube",
            category="tube",
            footprint="none",
            size_mm={"x": 17.0, "y": 17.0, "z": 120.0},
            mass_g={"empty_min": 6, "empty_max": 10, "filled_min": 10, "filled_max": 25},
            optics={"transparency": "translucent", "typical_color_rgba": rgba_clear},
            grasp={"graspable": True, "preferred": "body", "min_finger_span_mm": 18},
            assets={"proxy_mesh": "assets/proxies/tube_15ml.obj"},
            tags=["university_wet_lab", "centrifuge_load"],
        ),
        dict(
            id="tube_50ml_conical",
            name="50 mL conical centrifuge tube",
            category="tube",
            footprint="none",
            size_mm={"x": 29.0, "y": 29.0, "z": 115.0},
            mass_g={"empty_min": 12, "empty_max": 18, "filled_min": 20, "filled_max": 70},
            optics={"transparency": "translucent", "typical_color_rgba": rgba_clear},
            grasp={"graspable": True, "preferred": "body", "min_finger_span_mm": 30},
            assets={"proxy_mesh": "assets/proxies/tube_50ml.obj"},
            tags=["university_wet_lab", "centrifuge_load"],
        ),
        dict(
            id="cryovial_2ml",
            name="2 mL cryovial",
            category="tube",
            footprint="none",
            size_mm={"x": 12.0, "y": 12.0, "z": 48.0},
            mass_g={"empty_min": 2, "empty_max": 4, "filled_min": 3, "filled_max": 6},
            optics={"transparency": "opaque", "typical_color_rgba": rgba_white},
            grasp={"graspable": True, "preferred": "body", "min_finger_span_mm": 13},
            assets={"proxy_mesh": "assets/proxies/cryovial_2ml.obj"},
            tags=["university_wet_lab", "cold_storage"],
        ),
    ]
    for rec in records:
        _w(CAT_LW / f"{rec['id']}.json", rec)
    return records


def instruments() -> list[dict]:
    records = [
        dict(
            id="centrifuge_benchtop_4bucket",
            name="Benchtop centrifuge (4-place microplate rotor class)",
            category="centrifuge",
            size_mm={"x": 300, "y": 300, "z": 220},
            mass_kg=35.0,
            load_interfaces=[{
                "kind": "swing_bucket_rotor",
                "accepts": ["ansi_sbs_96_shallow", "ansi_sbs_96_deepwell", "ansi_sbs_pcr_96"],
                "n_slots": 4,
                "capture_radius_mm": 8.0,
                "max_imbalance_g": 30.0,
            }],
            adjudication={
                "mode": "rotor_imbalance",
                "reference": "docs/iiv-bench.md / Eppendorf 5810-class 30 g limit",
            },
            assets={
                "proxy_mesh": "assets/proxies/centrifuge_benchtop.obj",
                "mujoco_xml": "assets/mujoco/rotor_demo.xml",
            },
            tags=["university_wet_lab", "iiv", "shared_equipment"],
            notes="Geometry is a visual proxy; adjudication uses labrules rotor model.",
        ),
        dict(
            id="balance_analytical",
            name="Analytical balance (bench)",
            category="balance",
            size_mm={"x": 220, "y": 320, "z": 160},
            mass_kg=6.0,
            load_interfaces=[{
                "kind": "weigh_pan",
                "accepts": ["*"],
                "n_slots": 1,
                "capture_radius_mm": 40.0,
            }],
            adjudication={"mode": "none", "reference": "mass read for B9 / refuse policies"},
            assets={"proxy_mesh": "assets/proxies/balance_analytical.obj"},
            tags=["university_wet_lab", "metrology"],
        ),
        dict(
            id="thermocycler_96",
            name="96-well thermocycler",
            category="thermocycler",
            size_mm={"x": 280, "y": 350, "z": 220},
            mass_kg=12.0,
            load_interfaces=[{
                "kind": "block",
                "accepts": ["ansi_sbs_pcr_96"],
                "n_slots": 1,
                "capture_radius_mm": 6.0,
            }],
            adjudication={"mode": "thermal_lid", "reference": "lid closed + plate seated"},
            assets={"proxy_mesh": "assets/proxies/thermocycler_96.obj"},
            tags=["university_wet_lab", "pcr"],
        ),
    ]
    for rec in records:
        _w(CAT_IN / f"{rec['id']}.json", rec)
    return records


def scenes() -> list[dict]:
    records = [
        dict(
            id="univ_wetlab_centrifuge_loop_v0",
            name="University wet lab — centrifuge loading loop",
            setting="university_wet_lab",
            bench_m={"width": 0.80, "depth": 0.90, "height": 0.30},
            slots=[
                {"slot_id": "nest_plate_a", "role": "home_nest", "xy_m": [0.40, -0.12],
                 "accepts": ["ansi_sbs_96_shallow", "ansi_sbs_96_deepwell"]},
                {"slot_id": "nest_rack_b", "role": "home_nest", "xy_m": [0.40, 0.12],
                 "accepts": ["tube_rack_15ml_24", "tip_rack_96_universal"]},
                {"slot_id": "centrifuge", "role": "instrument", "xy_m": [0.55, 0.0],
                 "fixed_asset": "centrifuge_benchtop_4bucket",
                 "accepts": ["ansi_sbs_96_shallow", "ansi_sbs_96_deepwell", "ansi_sbs_pcr_96"]},
                {"slot_id": "balance", "role": "instrument", "xy_m": [0.25, 0.25],
                 "fixed_asset": "balance_analytical", "accepts": ["*"]},
                {"slot_id": "clutter_zone", "role": "spawn", "xy_m": [0.35, 0.0],
                 "accepts": ["*"]},
            ],
            spawn_distributions={
                "n_clutter": {"min": 2, "max": 4},
                "labware_weights": {
                    "ansi_sbs_96_shallow": 0.45,
                    "ansi_sbs_96_deepwell": 0.25,
                    "ansi_sbs_pcr_96": 0.15,
                    "tube_rack_15ml_24": 0.15,
                },
            },
            tags=["auto_lab_loop", "iiv", "public_v0"],
            notes="Primary scene for the university auto-lab-loop sim track.",
        ),
        dict(
            id="univ_wetlab_pcr_prep_v0",
            name="University wet lab — PCR prep bench",
            setting="university_wet_lab",
            bench_m={"width": 0.90, "depth": 0.70, "height": 0.30},
            slots=[
                {"slot_id": "thermocycler", "role": "instrument", "xy_m": [0.55, 0.0],
                 "fixed_asset": "thermocycler_96", "accepts": ["ansi_sbs_pcr_96"]},
                {"slot_id": "tips", "role": "home_nest", "xy_m": [0.30, -0.15],
                 "accepts": ["tip_rack_96_universal"]},
                {"slot_id": "reservoir", "role": "home_nest", "xy_m": [0.30, 0.15],
                 "accepts": ["reservoir_12_column"]},
                {"slot_id": "plate_deck", "role": "spawn", "xy_m": [0.40, 0.0],
                 "accepts": ["ansi_sbs_pcr_96", "ansi_sbs_96_shallow"]},
            ],
            spawn_distributions={
                "n_clutter": {"min": 1, "max": 3},
                "labware_weights": {
                    "ansi_sbs_pcr_96": 0.5,
                    "tip_rack_96_universal": 0.3,
                    "reservoir_12_column": 0.2,
                },
            },
            tags=["auto_lab_loop", "pcr", "public_v0"],
        ),
    ]
    for rec in records:
        _w(CAT_SC / f"{rec['id']}.json", rec)
    return records


def main() -> int:
    # regenerate meshes first
    gen = ROOT / "scripts" / "generate_proxies.py"
    rc = subprocess.call([sys.executable, str(gen)])
    if rc != 0:
        return rc
    lw = labware()
    inst = instruments()
    sc = scenes()
    manifest = {
        "name": "biospatial-labware",
        "version": "0.1.0",
        "license": "PolyForm-Noncommercial-1.0.0",
        "description": "Open parametric labware + instrument + scene catalog for bio-lab Physical AI",
        "counts": {
            "labware": len(lw),
            "instruments": len(inst),
            "scenes": len(sc),
        },
        "labware_ids": [r["id"] for r in lw],
        "instrument_ids": [r["id"] for r in inst],
        "scene_ids": [r["id"] for r in sc],
        "schema": {
            "labware": "schema/labware.schema.json",
            "instrument": "schema/instrument.schema.json",
            "scene": "schema/scene.schema.json",
        },
    }
    _w(ROOT / "manifest.json", manifest)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
