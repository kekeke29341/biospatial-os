"""Experiment protocol IR — what a whole experiment is, not one pick-and-place.

`protocol/schema.py` describes a *motion* task graph (pick / place / navigate)
and deliberately rejects parameters. An unattended experiment needs the layer
above it: liquid volumes, instrument set-points, durations, dependencies and
timing constraints. This module is that description and its fail-closed
validator. Anything not listed here (unknown step kind, unknown key, unknown
labware, NaN, out-of-range set-point) is rejected rather than coerced, the same
contract as the motion schema.

A protocol is a JSON object::

    {"name": "...",
     "labware":  {"plate": {"type": "plate_96"}, ...},
     "initial":  [{"well": "res/A1", "contents": "buffer", "volume_ul": 9000}],
     "tips":     {"p200": 96},
     "steps":    [{"id": "s1", "kind": "transfer", ...}, ...],
     "acceptance": [{"read": "s9", "check": "blank_max", ...}]}

Steps run after the previous step unless they carry an explicit ``after`` list
(ids of earlier steps), which is what lets the scheduler overlap work on one
plate with another plate's incubation.
"""
from __future__ import annotations

import hashlib
import json
import math
import re
from dataclasses import dataclass, field
from typing import Any

from ..labrules.pipette import PIPETTE_SPECS, PipetteSpec

MAX_STEPS = 500
MAX_WELLS_PER_STEP = 384
MAX_DURATION_S = 7 * 24 * 3600.0
_ID_RE = re.compile(r"^[A-Za-z][A-Za-z0-9_\-]{0,39}$")
_WELL_RE = re.compile(r"^([A-P])([1-9]\d?)$")


class ProtocolError(ValueError):
    """Raised when an experiment protocol does not conform."""


@dataclass(frozen=True)
class LabwareType:
    key: str
    rows: int
    cols: int
    well_capacity_ul: float
    empty_mass_g: float
    sbs: bool = True  # fits plate nests: centrifuge bucket, incubator, reader

    def has_well(self, well: str) -> bool:
        m = _WELL_RE.match(well)
        return bool(m) and (ord(m.group(1)) - 65) < self.rows and int(m.group(2)) <= self.cols


LABWARE_TYPES: dict[str, LabwareType] = {t.key: t for t in (
    LabwareType("plate_96", 8, 12, 300.0, 48.0),
    LabwareType("plate_96_deep", 8, 12, 2000.0, 120.0),
    LabwareType("plate_384", 16, 24, 100.0, 50.0),
    LabwareType("pcr_96", 8, 12, 200.0, 25.0),
    LabwareType("reservoir_12", 1, 12, 20000.0, 70.0),
    LabwareType("tube_rack_24", 4, 6, 1500.0, 110.0, sbs=False),
)}

WellRef = tuple[str, str]  # (labware name, well name)


def choose_pipette(volume_ul: float) -> PipetteSpec | None:
    """Smallest pipette whose range covers the volume (best relative accuracy)."""
    for spec in sorted(PIPETTE_SPECS.values(), key=lambda s: s.vmax_ul):
        if spec.in_range(volume_ul):
            return spec
    return None


@dataclass(frozen=True)
class Step:
    id: str
    kind: str
    params: dict[str, Any]
    after: tuple[str, ...]
    max_delay_s: float | None = None

    @property
    def labware(self) -> tuple[str, ...]:
        """Every labware this step touches (scheduler resource set)."""
        if self.kind == "transfer":
            names = [lw for pair in self.params["pairs"] for lw, _ in pair]
        elif self.kind == "mix":
            names = [lw for lw, _ in self.params["wells"]]
        else:
            names = list(self.params.get("labware", ()))
        return tuple(dict.fromkeys(names))


@dataclass(frozen=True)
class Protocol:
    name: str
    labware: dict[str, dict[str, Any]]      # name -> {"type": LabwareType, "mass_g": float|None}
    initial: tuple[tuple[WellRef, str, float], ...]
    tips: dict[str, int]
    steps: tuple[Step, ...]
    acceptance: tuple[dict[str, Any], ...]
    raw: dict[str, Any] = field(repr=False, default_factory=dict)

    def digest(self) -> str:
        """Identity of the protocol text: a resume must run the same protocol."""
        blob = json.dumps(self.raw, sort_keys=True, separators=(",", ":"))
        return hashlib.sha256(blob.encode("utf-8")).hexdigest()

    def step(self, step_id: str) -> Step:
        return next(s for s in self.steps if s.id == step_id)

    def tips_needed(self) -> dict[str, int]:
        """Tips the plan consumes if nothing has to be retried."""
        need: dict[str, int] = {}
        for s in self.steps:
            if s.kind == "transfer":
                n = 1 if s.params["new_tip"] == "once" else len(s.params["pairs"])
            elif s.kind == "mix":
                n = len(s.params["wells"])
            else:
                continue
            need[s.params["pipette"]] = need.get(s.params["pipette"], 0) + n
        return need


# --- validation helpers -------------------------------------------------------
def _num(d: dict, key: str, lo: float, hi: float, where: str, default: Any = ...) -> float:
    v = d.get(key, default)
    if v is ...:
        raise ProtocolError(f"{where}: missing '{key}'")
    if isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v) \
            or not lo <= v <= hi:
        raise ProtocolError(f"{where}: '{key}' must be a number in [{lo}, {hi}], got {v!r}")
    return float(v)


def _only(d: dict, allowed: set[str], where: str) -> None:
    extra = set(d) - allowed
    if extra:
        raise ProtocolError(f"{where}: unknown key(s) {sorted(extra)}")


def expand_wells(spec: Any, labware: dict[str, dict[str, Any]], where: str,
                 default_labware: str | None = None) -> list[WellRef]:
    """'plate/A1', 'plate/A1:B3' (rectangle, row-major) or a list of those."""
    items = spec if isinstance(spec, list) else [spec]
    out: list[WellRef] = []
    for item in items:
        if not isinstance(item, str):
            raise ProtocolError(f"{where}: well reference must be a string, got {item!r}")
        lw, sep, rng = item.partition("/")
        if not sep:
            if default_labware is None:
                raise ProtocolError(f"{where}: '{item}' is not 'labware/well'")
            lw, rng = default_labware, item
        if lw not in labware:
            raise ProtocolError(f"{where}: unknown labware '{lw}'")
        ltype: LabwareType = labware[lw]["type"]
        first, _, last = rng.partition(":")
        ends = [first, last or first]
        if not all(ltype.has_well(w) for w in ends):
            raise ProtocolError(f"{where}: '{item}' is outside {ltype.key}")
        (r0, c0), (r1, c1) = ((ord(w[0]) - 65, int(w[1:])) for w in ends)
        if r1 < r0 or c1 < c0:
            raise ProtocolError(f"{where}: range '{item}' is reversed")
        out += [(lw, f"{chr(65 + r)}{c}") for r in range(r0, r1 + 1)
                for c in range(c0, c1 + 1)]
        if len(out) > MAX_WELLS_PER_STEP:
            raise ProtocolError(f"{where}: more than {MAX_WELLS_PER_STEP} wells")
    if not out:
        raise ProtocolError(f"{where}: no wells")
    return out


def _labware_list(p: dict, labware: dict, where: str, *, single: bool) -> list[str]:
    v = p.get("labware")
    names = [v] if isinstance(v, str) else v
    if not isinstance(names, list) or not names or not all(isinstance(n, str) for n in names):
        raise ProtocolError(f"{where}: 'labware' must be a name or a list of names")
    if len(set(names)) != len(names) or (single and len(names) != 1):
        raise ProtocolError(f"{where}: 'labware' must be "
                            + ("exactly one name" if single else "distinct names"))
    for n in names:
        if n not in labware:
            raise ProtocolError(f"{where}: unknown labware '{n}'")
        if not labware[n]["type"].sbs:
            raise ProtocolError(f"{where}: '{n}' is not an SBS plate and cannot enter an instrument")
    return names


_COMMON = {"id", "kind", "after", "max_delay_s"}


def _pipette_for(volume_ul: float, where: str) -> str:
    spec = choose_pipette(volume_ul)
    if spec is None:
        raise ProtocolError(f"{where}: no pipette covers {volume_ul} uL")
    return spec.key


def _transfer(p: dict, labware: dict, where: str) -> dict[str, Any]:
    _only(p, _COMMON | {"source", "dest", "volume_ul", "new_tip", "mix_cycles"}, where)
    vol = _num(p, "volume_ul", 0.1, 5000.0, where)
    dests = expand_wells(p.get("dest"), labware, where)
    srcs = expand_wells(p.get("source"), labware, where)
    if len(srcs) == 1:
        srcs = srcs * len(dests)
    if len(srcs) != len(dests):
        raise ProtocolError(f"{where}: {len(srcs)} sources for {len(dests)} destinations")
    if any(s == d for s, d in zip(srcs, dests)):
        raise ProtocolError(f"{where}: a well is both source and destination")
    new_tip = p.get("new_tip", "always")
    if new_tip not in ("always", "once"):
        raise ProtocolError(f"{where}: 'new_tip' must be 'always' or 'once'")
    return {"pairs": [(s, d) for s, d in zip(srcs, dests)], "volume_ul": vol,
            "new_tip": new_tip, "mix_cycles": int(_num(p, "mix_cycles", 0, 20, where, 0)),
            "pipette": _pipette_for(vol, where)}


def _mix(p: dict, labware: dict, where: str) -> dict[str, Any]:
    _only(p, _COMMON | {"wells", "volume_ul", "cycles"}, where)
    vol = _num(p, "volume_ul", 0.1, 5000.0, where)
    return {"wells": expand_wells(p.get("wells"), labware, where), "volume_ul": vol,
            "cycles": int(_num(p, "cycles", 1, 20, where, 3)),
            "pipette": _pipette_for(vol, where)}


def _centrifuge(p: dict, labware: dict, where: str) -> dict[str, Any]:
    _only(p, _COMMON | {"labware", "rpm", "duration_s", "max_overrun_s"}, where)
    return {"labware": _labware_list(p, labware, where, single=False),
            "rpm": _num(p, "rpm", 100.0, 20000.0, where),
            "duration_s": _num(p, "duration_s", 1.0, MAX_DURATION_S, where),
            "max_overrun_s": _opt(p, "max_overrun_s", where)}


def _incubate(p: dict, labware: dict, where: str) -> dict[str, Any]:
    _only(p, _COMMON | {"labware", "temperature_c", "duration_s", "max_overrun_s"}, where)
    return {"labware": _labware_list(p, labware, where, single=False),
            "temperature_c": _num(p, "temperature_c", -20.0, 110.0, where),
            "duration_s": _num(p, "duration_s", 1.0, MAX_DURATION_S, where),
            "max_overrun_s": _opt(p, "max_overrun_s", where)}


def _thermocycle(p: dict, labware: dict, where: str) -> dict[str, Any]:
    _only(p, _COMMON | {"labware", "profile", "cycles", "max_overrun_s"}, where)
    prof = p.get("profile")
    if not isinstance(prof, list) or not 1 <= len(prof) <= 20 \
            or not all(isinstance(x, dict) for x in prof):
        raise ProtocolError(f"{where}: 'profile' must be a list of 1-20 stages")
    stages = []
    for i, stage in enumerate(prof):
        _only(stage, {"temperature_c", "duration_s"}, f"{where} stage {i}")
        stages.append({"temperature_c": _num(stage, "temperature_c", 0.0, 110.0, where),
                       "duration_s": _num(stage, "duration_s", 1.0, 36000.0, where)})
    cycles = int(_num(p, "cycles", 1, 100, where, 1))
    return {"labware": _labware_list(p, labware, where, single=True), "profile": stages,
            "cycles": cycles, "max_overrun_s": _opt(p, "max_overrun_s", where),
            "duration_s": cycles * sum(s["duration_s"] for s in stages)}


def _read(p: dict, labware: dict, where: str) -> dict[str, Any]:
    _only(p, _COMMON | {"labware", "mode", "wavelength_nm"}, where)
    if p.get("mode", "absorbance") != "absorbance":
        raise ProtocolError(f"{where}: only mode 'absorbance' is supported")
    return {"labware": _labware_list(p, labware, where, single=True), "mode": "absorbance",
            "wavelength_nm": _num(p, "wavelength_nm", 230.0, 1000.0, where)}


def _wait(p: dict, labware: dict, where: str) -> dict[str, Any]:
    _only(p, _COMMON | {"duration_s"}, where)
    return {"duration_s": _num(p, "duration_s", 1.0, MAX_DURATION_S, where)}


def _opt(p: dict, key: str, where: str) -> float | None:
    return None if p.get(key) is None else _num(p, key, 0.0, MAX_DURATION_S, where)


_KINDS = {"transfer": _transfer, "mix": _mix, "centrifuge": _centrifuge,
          "incubate": _incubate, "thermocycle": _thermocycle, "read": _read, "wait": _wait}
INSTRUMENT_KIND = {"centrifuge": "centrifuge", "incubate": "incubator",
                   "thermocycle": "thermocycler", "read": "reader"}


def load_protocol(data: dict[str, Any]) -> Protocol:
    """Validate a parsed JSON object and build a `Protocol`. Raises `ProtocolError`."""
    from .qc import validate_acceptance  # local: qc imports this module

    if not isinstance(data, dict):
        raise ProtocolError("protocol must be a JSON object")
    _only(data, {"name", "labware", "initial", "tips", "steps", "acceptance"}, "protocol")
    name = data.get("name", "")
    if not isinstance(name, str) or not 0 < len(name) <= 120:
        raise ProtocolError("protocol: 'name' must be a short non-empty string")

    raw_lw = data.get("labware")
    if not isinstance(raw_lw, dict) or not raw_lw:
        raise ProtocolError("protocol: 'labware' must be a non-empty object")
    labware: dict[str, dict[str, Any]] = {}
    for lw, decl in raw_lw.items():
        where = f"labware '{lw}'"
        if not _ID_RE.match(str(lw)) or not isinstance(decl, dict):
            raise ProtocolError(f"{where}: bad name or declaration")
        _only(decl, {"type", "mass_g"}, where)
        if decl.get("type") not in LABWARE_TYPES:
            raise ProtocolError(f"{where}: unknown type {decl.get('type')!r}")
        mass = None if decl.get("mass_g") is None else _num(decl, "mass_g", 1.0, 2000.0, where)
        labware[lw] = {"type": LABWARE_TYPES[decl["type"]], "mass_g": mass}

    initial: list[tuple[WellRef, str, float]] = []
    filled: dict[WellRef, float] = {}
    for i, item in enumerate(data.get("initial", [])):
        where = f"initial[{i}]"
        if not isinstance(item, dict):
            raise ProtocolError(f"{where}: must be an object")
        _only(item, {"well", "contents", "volume_ul"}, where)
        contents = item.get("contents")
        if not isinstance(contents, str) or not _ID_RE.match(contents):
            raise ProtocolError(f"{where}: 'contents' must be an identifier")
        for ref in expand_wells(item.get("well"), labware, where):
            cap = labware[ref[0]]["type"].well_capacity_ul
            vol = _num(item, "volume_ul", 0.0, cap, where)
            filled[ref] = filled.get(ref, 0.0) + vol
            if filled[ref] > cap:
                raise ProtocolError(f"{where}: {ref[0]}/{ref[1]} exceeds {cap} uL")
            initial.append((ref, contents, vol))

    tips: dict[str, int] = {}
    raw_tips = data.get("tips", {})
    if not isinstance(raw_tips, dict):
        raise ProtocolError("protocol: 'tips' must be an object")
    for key, n in raw_tips.items():
        if key not in PIPETTE_SPECS:
            raise ProtocolError(f"tips: unknown pipette '{key}'")
        tips[key] = int(_num(raw_tips, key, 0, 100000, "tips"))

    raw_steps = data.get("steps")
    if not isinstance(raw_steps, list) or not 0 < len(raw_steps) <= MAX_STEPS:
        raise ProtocolError(f"protocol: 'steps' must be a list of 1-{MAX_STEPS}")
    steps: list[Step] = []
    seen: list[str] = []
    for i, p in enumerate(raw_steps):
        if not isinstance(p, dict):
            raise ProtocolError(f"steps[{i}]: must be an object")
        sid, kind = p.get("id"), p.get("kind")
        if not isinstance(sid, str) or not _ID_RE.match(sid) or sid in seen:
            raise ProtocolError(f"steps[{i}]: 'id' must be a unique identifier, got {sid!r}")
        where = f"step '{sid}'"
        if kind not in _KINDS:
            raise ProtocolError(f"{where}: unknown kind {kind!r}")
        after = p.get("after", seen[-1:])
        if not isinstance(after, list) or any(a not in seen for a in after):
            raise ProtocolError(f"{where}: 'after' must list ids of earlier steps")
        steps.append(Step(id=sid, kind=kind, params=_KINDS[kind](p, labware, where),
                          after=tuple(dict.fromkeys(after)),
                          max_delay_s=_opt(p, "max_delay_s", where)))
        seen.append(sid)

    proto = Protocol(name=name, labware=labware, initial=tuple(initial), tips=tips,
                     steps=tuple(steps), acceptance=(), raw=data)
    acceptance = validate_acceptance(data.get("acceptance", []), proto)
    return Protocol(name=name, labware=labware, initial=tuple(initial), tips=tips,
                    steps=tuple(steps), acceptance=tuple(acceptance), raw=data)


def load_protocol_file(path: str) -> Protocol:
    with open(path, encoding="utf-8") as fh:
        try:
            data = json.load(fh)
        except json.JSONDecodeError as exc:
            raise ProtocolError(f"{path}: invalid JSON: {exc}") from exc
    return load_protocol(data)
