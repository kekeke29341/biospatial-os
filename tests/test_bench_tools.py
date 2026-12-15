"""Bench tools / consumables placement and specialists."""
from __future__ import annotations

import pytest

pytest.importorskip("pybullet")


from biospatial_os.sim.bench_tools import BENCH_ESSENTIALS, SPECIALISTS
from biospatial_os.sim.lab_room import _DEFAULT_MAX_PER_ZONE, _load_registry, _select_zone_items


def test_bench_essentials_have_specialists():
    for iid in BENCH_ESSENTIALS:
        assert iid in SPECIALISTS, iid


def test_prep_bench_picks_kimwipe_and_pipettes():
    reg = _load_registry()
    items = [
        e for e in reg["equipment"]
        if e.get("zone") == "prep_bench" and e.get("status") == "done"
    ]
    picked = _select_zone_items(items, "prep_bench", _DEFAULT_MAX_PER_ZONE["prep_bench"])
    ids = {e["id"] for e in picked}
    assert "kimwipe_dispenser" in ids
    assert "multichannel_pipette_stand" in ids
    assert "glove_dispenser_triple" in ids
    assert "parafilm_dispenser" in ids
