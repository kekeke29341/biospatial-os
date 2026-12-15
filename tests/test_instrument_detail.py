"""Smoke: every family classifies and spawns without crashing."""
from __future__ import annotations

import pytest

pytest.importorskip("pybullet")


from biospatial_os.config import LabwareSpec
from biospatial_os.sim.instrument_detail import INTERACTION, classify, spawn_detailed_instrument


def test_classify_keywords():
    assert classify("biosafety_cabinet_6ft", "BSC", "other") == "enclosure"
    assert classify("water_bath_circulating", "", "other") == "bath"
    assert classify("centrifuge_benchtop_4bucket", "", "centrifuge") == "centrifuge"
    assert classify("mystery_box", "", "other") == "benchtop"
    # Batch 11 — automated CE / HTS (prefer walk-away over slab gel)
    assert classify("tape_station_ngs", "", "other") == "imaging"
    assert classify("qiaxcel_connect", "", "other") == "imaging"
    assert classify("fragment_analyzer_5200", "", "other") == "imaging"
    assert classify("bluepippin", "", "other") == "imaging"
    assert classify("echo_650", "", "other") == "liquid_handler"
    assert classify("integra_assist_plus", "", "other") == "liquid_handler"
    assert classify("biotek_el406", "", "other") == "automation"
    assert classify("qiacube_connect", "", "other") == "automation"


def test_spawn_all_families_pybullet():
    import pybullet as p
    import pybullet_data

    cid = p.connect(p.DIRECT)
    p.setAdditionalSearchPath(pybullet_data.getDataPath())
    INTERACTION.clear()
    families = [
        "centrifuge", "thermocycler", "balance", "plate_reader", "liquid_handler",
        "enclosure", "cold_storage", "chamber", "bath", "hotplate", "shaker",
        "heat_block", "pipette", "imaging", "rack", "sink", "automation", "benchtop",
    ]
    for i, fam in enumerate(families):
        spec = LabwareSpec(
            key=f"test_{fam}", label=fam, shape="box",
            size=(0.35, 0.40, 0.45), color=(0.9, 0.9, 0.9, 1.0),
            mass=5.0, graspable=False, category=fam if fam != "cold_storage" else "fridge",
        )
        # force family via key for cold_storage
        if fam == "cold_storage":
            spec = LabwareSpec(
                key="freezer_minus80_test", label="ULT", shape="box",
                size=(0.6, 0.6, 1.5), color=(0.9, 0.9, 0.9, 1.0),
                graspable=False, category="fridge",
            )
        body = spawn_detailed_instrument(spec, (i * 1.2, 0.0, 0.3), yaw=0.0)
        assert body >= 0
        assert body in INTERACTION
        assert "approach" in INTERACTION[body] or "load_slots_xyz" in INTERACTION[body]
    p.disconnect()
