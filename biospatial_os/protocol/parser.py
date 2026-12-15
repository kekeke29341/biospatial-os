"""vlm_protocol_parser — natural language protocol -> task graph.

Uses Claude when `ANTHROPIC_API_KEY` is set (the target VLM/LLM path), and falls
back to a deterministic keyword parser otherwise, so the demo and tests run fully
offline. Both paths emit the same validated `TaskGraph`.
"""
from __future__ import annotations

import json
import os
import re

from ..config import LABWARE, STATION_NAMES
from ..interfaces.messages import MotionPrimitive, TaskGraph, TaskStep
from .schema import TASK_GRAPH_SCHEMA, SchemaError, task_graph_from_dict

# Phrase -> labware label aliases for the fallback parser.
_ALIASES: dict[str, list[str]] = {
    "well_plate": ["96-well plate", "96 well plate", "well plate", "microplate", "plate"],
    "tube_rack": ["pcr tube rack", "tube rack", "tubes", "rack"],
    "tip_rack": ["pipette tip rack", "tip rack", "tips"],
    "centrifuge": ["centrifuge", "spinner", "spin"],
}
# Prepositions that separate a source object from its destination.
_DEST_PREPS = re.compile(r"\b(into|onto|in to|in|on to|on|to|inside)\b")

DEFAULT_MODEL = os.environ.get("BIOSPATIAL_PARSER_MODEL", "claude-sonnet-5")

_SYSTEM_PROMPT = (
    "You convert a bio-lab robot instruction into a JSON task graph. "
    "Only use these labware labels exactly: "
    + ", ".join(sorted({spec.label for spec in LABWARE.values()}))
    + ". Each primitive has a 'kind' in {pick, place, move, home, navigate}, an optional "
    "'target_label' (the object acted on) and 'destination_label' (where it goes). "
    "'navigate' sends the mobile robot to a station; its destination_label is one of: "
    + ", ".join(sorted(STATION_NAMES)) + ". "
    "A pick-and-place is a 'pick' of the target followed by a 'place' of the target "
    "with its destination. Respond with ONLY a JSON object matching this schema:\n"
    + json.dumps(TASK_GRAPH_SCHEMA)
)


def _find_labware(text: str) -> list[tuple[int, str]]:
    """Return (position_in_text, labware_key) for each mentioned labware, ordered."""
    text = text.lower()
    # Collect every whole-word alias match, then keep the longest non-overlapping
    # spans. Without this, "rack" inside "tip rack" also hit tube_rack, and
    # "spin" matched inside "spinner"/"spinning" fragments of other words.
    matches: list[tuple[int, int, str]] = []  # (start, end, key)
    for key, aliases in _ALIASES.items():
        for alias in aliases:
            for m in re.finditer(rf"\b{re.escape(alias)}\b", text):
                matches.append((m.start(), m.end(), key))
    matches.sort(key=lambda t: (-(t[1] - t[0]), t[0]))
    taken: list[tuple[int, int]] = []
    first_pos: dict[str, int] = {}
    for start, end, key in matches:
        if any(start < e and s < end for s, e in taken):
            continue
        taken.append((start, end))
        first_pos[key] = min(start, first_pos.get(key, start))
    return sorted((pos, key) for key, pos in first_pos.items())


def parse_fallback(instruction: str) -> TaskGraph:
    """Deterministic keyword parser (no network)."""
    hits = _find_labware(instruction)
    if not hits:
        low = instruction.lower()
        station = next((s for s in sorted(STATION_NAMES, key=len, reverse=True)
                        if re.search(rf"\b{re.escape(s)}\b", low)), None)
        if station is not None:
            return TaskGraph(instruction=instruction, source="fallback", steps=[TaskStep(
                intent=f"Go to the {station}",
                primitives=[MotionPrimitive(kind="navigate", destination_label=station)])])
        raise SchemaError("no known labware mentioned")

    # Split around the first destination preposition to separate source/dest.
    m = _DEST_PREPS.search(instruction.lower())
    split = m.start() if m else len(instruction)
    sources = [k for pos, k in hits if pos < split and LABWARE[k].graspable]
    dests = [k for pos, k in hits if pos >= split]

    src_key = sources[0] if sources else next((k for _, k in hits if LABWARE[k].graspable), None)
    if src_key is None:
        raise SchemaError("no graspable source labware found")
    dst_key = dests[0] if dests else next((k for _, k in hits if k != src_key), None)

    src_label = LABWARE[src_key].label
    dst_label = LABWARE[dst_key].label if dst_key else None
    prims = [
        MotionPrimitive(kind="pick", target_label=src_label),
        MotionPrimitive(kind="place", target_label=src_label, destination_label=dst_label),
    ]
    intent = f"Move {src_label}" + (f" to {dst_label}" if dst_label else "")
    return TaskGraph(instruction=instruction, source="fallback",
                     steps=[TaskStep(intent=intent, primitives=prims)])


def parse_with_claude(instruction: str, model: str = DEFAULT_MODEL) -> TaskGraph:
    """Parse via Claude. Raises on any failure so callers can fall back."""
    import anthropic  # imported lazily; optional dependency

    client = anthropic.Anthropic()
    resp = client.messages.create(
        model=model,
        max_tokens=1024,
        system=_SYSTEM_PROMPT,
        messages=[{"role": "user", "content": instruction}],
    )
    text = "".join(block.text for block in resp.content if block.type == "text")
    start = text.find("{")
    if start < 0:
        raise SchemaError("Claude did not return JSON")
    try:
        # Decode exactly one object; trailing text cannot splice in a second one.
        data, _ = json.JSONDecoder().raw_decode(text[start:])
    except json.JSONDecodeError as exc:
        raise SchemaError(f"Claude returned invalid JSON: {exc}") from exc
    return task_graph_from_dict(instruction, data, source="claude")


MAX_INSTRUCTION_CHARS = 2000


def parse(instruction: str, prefer_claude: bool = True) -> TaskGraph:
    """Parse an instruction into a task graph, preferring Claude when available."""
    if not isinstance(instruction, str) or not instruction.strip():
        raise SchemaError("empty instruction")
    if len(instruction) > MAX_INSTRUCTION_CHARS:
        # Bounds API cost and the room a pasted document has for injected text.
        raise SchemaError(f"instruction longer than {MAX_INSTRUCTION_CHARS} chars")
    if prefer_claude and os.environ.get("ANTHROPIC_API_KEY"):
        try:
            return parse_with_claude(instruction)
        except Exception:
            pass  # fall through to the offline parser
    return parse_fallback(instruction)
