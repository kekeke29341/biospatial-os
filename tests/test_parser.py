"""Protocol parser tests (offline fallback path — no network)."""
from biospatial_os.protocol.parser import parse, parse_fallback


def test_fallback_pick_and_place_well_plate():
    graph = parse_fallback("Pick up the 96-well plate and place it into the centrifuge")
    assert graph.source == "fallback"
    assert len(graph.steps) == 1
    prims = graph.steps[0].primitives
    kinds = [p.kind for p in prims]
    assert kinds == ["pick", "place"]
    assert prims[0].target_label == "96-well plate"
    assert prims[1].target_label == "96-well plate"
    assert prims[1].destination_label == "centrifuge"


def test_fallback_handles_tube_rack():
    graph = parse_fallback("move the PCR tube rack into the centrifuge")
    prims = graph.steps[0].primitives
    assert prims[0].target_label == "PCR tube rack"
    assert prims[1].destination_label == "centrifuge"


def test_parse_offline_when_forced():
    # prefer_claude=False must never touch the network.
    graph = parse("put the well plate on the centrifuge", prefer_claude=False)
    assert graph.source == "fallback"
    assert graph.steps[0].primitives[0].target_label == "96-well plate"


def test_source_ordering_prefers_graspable_before_preposition():
    graph = parse_fallback("Pick up the 96-well plate and place it into the centrifuge")
    prim = graph.steps[0].primitives[0]
    # centrifuge is not graspable and appears after the preposition; source is the plate
    assert prim.target_label == "96-well plate"


def test_tip_rack_does_not_also_match_tube_rack():
    from biospatial_os.protocol.parser import _find_labware
    keys = [k for _, k in _find_labware("move the tip rack onto the centrifuge")]
    assert keys == ["tip_rack", "centrifuge"]


def test_alias_requires_whole_word():
    from biospatial_os.protocol.parser import _find_labware
    # "plates" / "spinach" must not count as plate / spin.
    assert [k for _, k in _find_labware("spinach")] == []


def test_fallback_navigate_to_station():
    g = parse_fallback("go to the imaging bench")
    prims = g.steps[0].primitives
    assert [p.kind for p in prims] == ["navigate"]
    assert prims[0].destination_label == "imaging bench"


def test_schema_accepts_navigate_only_with_station():
    import pytest
    from biospatial_os.protocol.schema import SchemaError, task_graph_from_dict
    ok = {"steps": [{"intent": "go", "primitives": [
        {"kind": "navigate", "destination_label": "prep bench"}]}]}
    assert task_graph_from_dict("x", ok, "t").steps[0].primitives[0].kind == "navigate"
    bad = {"steps": [{"intent": "go", "primitives": [
        {"kind": "place", "target_label": "96-well plate", "destination_label": "prep bench"}]}]}
    with pytest.raises(SchemaError):
        task_graph_from_dict("x", bad, "t")
