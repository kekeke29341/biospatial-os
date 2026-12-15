"""Objects-100 gate unit smoke (no GUI)."""
from __future__ import annotations

from biospatial_os.sim.accurate_lab_objects import load_object100_ids, load_spec, SPECIALISTS


def test_ids_are_100_unique():
    ids = load_object100_ids()
    assert len(ids) == 100
    assert len(set(ids)) == 100


def test_every_id_has_instrument_json():
    for iid in load_object100_ids():
        spec = load_spec(iid)
        assert spec.size[0] > 0 and spec.size[2] > 0


def test_specialists_cover_at_least_40():
    ids = set(load_object100_ids())
    n = sum(1 for s in SPECIALISTS if s in ids)
    assert n >= 40, f"specialists in Objects-100: {n}"
