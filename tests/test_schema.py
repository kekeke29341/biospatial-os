"""Task-graph schema validation tests (task_graph_from_dict)."""
import pytest

from biospatial_os.protocol.schema import SchemaError, task_graph_from_dict


def _valid_dict():
    return {
        "steps": [
            {
                "intent": "Move 96-well plate to centrifuge",
                "primitives": [
                    {"kind": "pick", "target_label": "96-well plate"},
                    {"kind": "place", "target_label": "96-well plate",
                     "destination_label": "centrifuge"},
                ],
            }
        ]
    }


def test_valid_graph_builds():
    g = task_graph_from_dict("instr", _valid_dict(), source="claude")
    assert g.source == "claude"
    assert g.instruction == "instr"
    assert len(g.steps) == 1
    kinds = [p.kind for p in g.steps[0].primitives]
    assert kinds == ["pick", "place"]
    assert g.steps[0].primitives[1].destination_label == "centrifuge"


def test_missing_steps_key_raises():
    with pytest.raises(SchemaError):
        task_graph_from_dict("instr", {"foo": 1}, source="claude")


def test_empty_steps_raises():
    with pytest.raises(SchemaError):
        task_graph_from_dict("instr", {"steps": []}, source="claude")


def test_invalid_kind_raises():
    data = {"steps": [{"intent": "x", "primitives": [{"kind": "teleport"}]}]}
    with pytest.raises(SchemaError):
        task_graph_from_dict("instr", data, source="claude")


def test_unknown_label_raises():
    data = {"steps": [{"intent": "x", "primitives": [
        {"kind": "pick", "target_label": "flux capacitor"}]}]}
    with pytest.raises(SchemaError):
        task_graph_from_dict("instr", data, source="claude")


def test_null_labels_are_allowed():
    data = {"steps": [{"intent": "go home", "primitives": [{"kind": "home"}]}]}
    g = task_graph_from_dict("instr", data, source="claude")
    prim = g.steps[0].primitives[0]
    assert prim.kind == "home"
    assert prim.target_label is None


def test_params_default_to_empty_dict():
    data = {"steps": [{"intent": "x", "primitives": [
        {"kind": "pick", "target_label": "centrifuge", "params": None}]}]}
    g = task_graph_from_dict("instr", data, source="claude")
    assert g.steps[0].primitives[0].params == {}
