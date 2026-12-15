"""Task-graph schema and construction/validation helpers.

The parser (Claude or fallback) emits a JSON object shaped like `TASK_GRAPH_SCHEMA`;
`task_graph_from_dict` validates it and builds the typed `TaskGraph`.
"""
from __future__ import annotations

from typing import Any

from ..config import LABWARE, STATION_NAMES
from ..interfaces.messages import MotionPrimitive, TaskGraph, TaskStep

VALID_KINDS = {"pick", "place", "move", "home", "navigate"}

# JSON schema handed to the LLM (kept small and explicit).
TASK_GRAPH_SCHEMA: dict[str, Any] = {
    "type": "object",
    "required": ["steps"],
    "properties": {
        "steps": {
            "type": "array",
            "items": {
                "type": "object",
                "required": ["intent", "primitives"],
                "properties": {
                    "intent": {"type": "string"},
                    "primitives": {
                        "type": "array",
                        "items": {
                            "type": "object",
                            "required": ["kind"],
                            "properties": {
                                "kind": {"enum": sorted(VALID_KINDS)},
                                "target_label": {"type": ["string", "null"]},
                                "destination_label": {"type": ["string", "null"]},
                            },
                        },
                    },
                },
            },
        }
    },
}


def _valid_label(label: str | None, *, allow_station: bool = False) -> bool:
    if label is None:
        return True
    labels = {spec.label for spec in LABWARE.values()}
    return label in labels or (allow_station and label in STATION_NAMES)


class SchemaError(ValueError):
    """Raised when a parsed task graph does not conform to the schema."""


# Abuse limits: an LLM (or a prompt-injected instruction) must not be able to
# emit an unbounded plan or smuggle extra fields into the motion layer.
MAX_STEPS = 16
MAX_PRIMITIVES_PER_STEP = 8
MAX_INTENT_CHARS = 200


def task_graph_from_dict(instruction: str, data: dict[str, Any], source: str) -> TaskGraph:
    """Validate a parsed dict and build a `TaskGraph`. Raises `SchemaError`.

    Fail-closed: wrong types, oversize plans, unknown kinds/labels and any
    ``params`` (not part of the schema) are rejected rather than coerced.
    """
    if not isinstance(data, dict) or not isinstance(data.get("steps"), list):
        raise SchemaError("missing 'steps'")
    if len(data["steps"]) > MAX_STEPS:
        raise SchemaError(f"too many steps: {len(data['steps'])} > {MAX_STEPS}")
    steps: list[TaskStep] = []
    for s in data["steps"]:
        if not isinstance(s, dict):
            raise SchemaError("step is not an object")
        raw_prims = s.get("primitives", [])
        if not isinstance(raw_prims, list) or len(raw_prims) > MAX_PRIMITIVES_PER_STEP:
            raise SchemaError("primitives must be a list of at most "
                              f"{MAX_PRIMITIVES_PER_STEP}")
        intent = s.get("intent", "")
        if not isinstance(intent, str) or len(intent) > MAX_INTENT_CHARS:
            raise SchemaError("intent must be a short string")
        prims: list[MotionPrimitive] = []
        for pr in raw_prims:
            if not isinstance(pr, dict):
                raise SchemaError("primitive is not an object")
            if pr.get("params"):
                raise SchemaError("'params' is not accepted from the parser")
            kind = pr.get("kind")
            if kind not in VALID_KINDS:
                raise SchemaError(f"invalid primitive kind: {kind!r}")
            tgt = pr.get("target_label")
            dst = pr.get("destination_label")
            if not all(v is None or isinstance(v, str) for v in (tgt, dst)) \
                    or not _valid_label(tgt)                     or not _valid_label(dst, allow_station=(kind == "navigate")):
                raise SchemaError(f"unknown labware label in primitive: {pr!r}")
            prims.append(MotionPrimitive(kind=kind, target_label=tgt,
                                         destination_label=dst))
        steps.append(TaskStep(intent=intent, primitives=prims))
    if not steps:
        raise SchemaError("no steps produced")
    return TaskGraph(instruction=instruction, steps=steps, source=source)
