"""Overnight core densify for reference wet-lab (装飾→物理→配線).

Unlike ``wetlab_overnight`` (outer spiral sprawl), this grows *inside* the
core room: freejoint consumables, cable looms, and bench clutter on known
anchors. Showcase keeps ``SHOW_OVERNIGHT_SPRAWL=False``.

State: ``docs/benchmarks/2026-11-13/overnight_core/state.json``
"""
from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
OUT_DIR = ROOT / "docs" / "benchmarks" / "2026-11-13" / "overnight_core"
STATE_PATH = OUT_DIR / "state.json"

# Rotate themes so growth stays varied but stays on-core.
_THEMES = (
    "physics_tips",
    "physics_tubes",
    "physics_plates",
    "physics_bottles",
    "cable_power",
    "cable_data",
    "decor_clutter",
    "decor_glassware",
    "physics_pipettes",
    "physics_ice",
    "cable_gas",
    "decor_labels",
)

# Bench tops that already collide (or floor-safe) — stay inside room.
_ANCHORS: list[tuple[str, float, float, float]] = [
    ("island", 0.0, 0.0, 0.485),
    ("black0", -1.5, -2.2, 0.485),
    ("black1", 1.2, -2.2, 0.485),
    ("molbio", -2.0, -3.2, 0.485),
    ("pcr", 0.5, -3.4, 0.485),
    ("mobile", 0.5, -3.5, 0.485),
    ("tc_cart", -0.6, 5.8, 0.525),
    ("libprep", 3.6, 5.2, 0.525),
    ("cold", 3.9, 0.85, 0.53),
    ("equip", 1.5, 3.4, 0.52),
    ("hamilton", 0.0, 4.6, 0.85),
    ("imaging", 5.0, 4.2, 0.50),
    ("seq", 3.5, 5.5, 0.52),
    ("fume", 3.0, -2.1, 0.55),
    ("desk_l", -2.0, 1.2, 0.40),
]


def _vis(rgba: str, contype: int = 0, conaffinity: int = 0) -> str:
    return f'rgba="{rgba}" contype="{contype}" conaffinity="{conaffinity}"'


def _phys(rgba: str, mass: float) -> str:
    return (
        f'rgba="{rgba}" mass="{mass}" friction="1.2 0.1 0.01" '
        f'contype="1" conaffinity="1"'
    )


def load_state() -> dict[str, Any]:
    if STATE_PATH.exists():
        return json.loads(STATE_PATH.read_text(encoding="utf-8"))
    return {"cycle": 0, "n_modules": 0, "history": []}


def save_state(state: dict[str, Any]) -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    STATE_PATH.write_text(json.dumps(state, indent=2) + "\n", encoding="utf-8")


def bump_cycle() -> dict[str, Any]:
    state = load_state()
    state["cycle"] = int(state.get("cycle", 0)) + 1
    state["n_modules"] = int(state.get("n_modules", 0)) + 1
    theme = _THEMES[(state["cycle"] - 1) % len(_THEMES)]
    hist = list(state.get("history") or [])
    hist.append({"cycle": state["cycle"], "theme": theme})
    state["history"] = hist[-300:]
    save_state(state)
    return state


def _slot(cycle: int) -> tuple[str, float, float, float, float, float]:
    """Pick anchor + small in-bay offset so items don't stack."""
    name, ax, ay, az = _ANCHORS[(cycle - 1) % len(_ANCHORS)]
    ring = ((cycle - 1) // len(_ANCHORS)) % 9
    ox = -0.20 + (ring % 3) * 0.20
    oy = -0.15 + (ring // 3) * 0.15
    # Keep island offsets tighter
    if name == "island":
        ox *= 0.7
        oy *= 0.7
    return name, ax + ox, ay + oy, az, ox, oy


def _theme_for(cycle: int) -> str:
    return _THEMES[(cycle - 1) % len(_THEMES)]


def _physics_tips(cid: int, x: float, y: float, z: float) -> list[str]:
    colors = ("0.95 0.85 0.25 1", "0.25 0.65 0.85 1", "0.85 0.45 0.55 1")
    c = colors[cid % 3]
    return [
        f'    <body name="oc_tip_{cid}" pos="{x:.3f} {y:.3f} {z + 0.03:.3f}">',
        f'      <freejoint name="oc_tip_{cid}_free"/>',
        f'      <geom type="box" size="0.050 0.035 0.028" {_phys(c, 0.11)}/>',
        f'      <site name="oc_tip_{cid}_grasp" pos="0 0 0.03" size="0.007" rgba="1 0.2 0.2 0.7"/>',
        "    </body>",
    ]


def _physics_tubes(cid: int, x: float, y: float, z: float) -> list[str]:
    lines = [
        f'    <body name="oc_rack_{cid}" pos="{x:.3f} {y:.3f} {z + 0.02:.3f}">',
        f'      <freejoint name="oc_rack_{cid}_free"/>',
        f'      <geom type="box" size="0.09 0.06 0.018" {_phys("0.95 0.85 0.25 1", 0.13)}/>',
    ]
    for i in range(8):
        tx = -0.06 + (i % 4) * 0.04
        ty = -0.025 + (i // 4) * 0.05
        lines.append(
            f'      <geom type="cylinder" size="0.007 0.028" pos="{tx:.3f} {ty:.3f} 0.04" '
            f'{_vis("0.70 0.85 0.95 0.50")}/>'
        )
    lines += [
        f'      <site name="oc_rack_{cid}_grasp" pos="0 0 0.04" size="0.007" rgba="1 0.2 0.2 0.7"/>',
        "    </body>",
    ]
    return lines


def _physics_plates(cid: int, x: float, y: float, z: float) -> list[str]:
    colors = ("0.20 0.55 0.35 1", "0.95 0.85 0.25 1", "0.15 0.40 0.80 1")
    c = colors[cid % 3]
    return [
        f'    <body name="oc_plate_{cid}" pos="{x:.3f} {y:.3f} {z + 0.01:.3f}">',
        f'      <freejoint name="oc_plate_{cid}_free"/>',
        f'      <geom type="box" size="0.064 0.043 0.007" {_phys(c, 0.09)}/>',
        f'      <site name="oc_plate_{cid}_grasp" pos="0 0 0.01" size="0.007" rgba="1 0.2 0.2 0.7"/>',
        "    </body>",
    ]


def _physics_bottles(cid: int, x: float, y: float, z: float) -> list[str]:
    colors = (
        "0.85 0.90 0.95 0.50",
        "0.55 0.28 0.08 0.80",
        "0.90 0.40 0.45 0.55",
        "0.25 0.55 0.35 0.60",
    )
    c = colors[cid % 4]
    return [
        f'    <body name="oc_bot_{cid}" pos="{x:.3f} {y:.3f} {z + 0.07:.3f}">',
        f'      <freejoint name="oc_bot_{cid}_free"/>',
        f'      <geom type="cylinder" size="0.028 0.065" {_phys(c, 0.20)}/>',
        f'      <geom type="cylinder" size="0.020 0.015" pos="0 0 0.08" {_vis("0.25 0.25 0.28 1")}/>',
        f'      <site name="oc_bot_{cid}_grasp" pos="0 0 0.08" size="0.007" rgba="1 0.2 0.2 0.7"/>',
        "    </body>",
    ]


def _physics_pipettes(cid: int, x: float, y: float, z: float) -> list[str]:
    colors = ("0.95 0.75 0.15 1", "0.85 0.25 0.20 1", "0.15 0.45 0.85 1")
    c = colors[cid % 3]
    return [
        f'    <body name="oc_pip_{cid}" pos="{x:.3f} {y:.3f} {z + 0.10:.3f}">',
        f'      <freejoint name="oc_pip_{cid}_free"/>',
        f'      <geom type="cylinder" size="0.008 0.095" {_phys(c, 0.07)}/>',
        f'      <geom type="cylinder" size="0.012 0.018" pos="0 0 0.10" {_vis("0.25 0.28 0.32 1")}/>',
        f'      <site name="oc_pip_{cid}_grasp" pos="0 0 0.05" size="0.006" rgba="1 0.2 0.2 0.7"/>',
        "    </body>",
    ]


def _physics_ice(cid: int, x: float, y: float, z: float) -> list[str]:
    return [
        f'    <body name="oc_ice_{cid}" pos="{x:.3f} {y:.3f} {z + 0.035:.3f}">',
        f'      <freejoint name="oc_ice_{cid}_free"/>',
        f'      <geom type="box" size="0.08 0.06 0.032" {_phys("0.55 0.72 0.88 0.70", 0.35)}/>',
        f'      <geom type="box" size="0.07 0.05 0.008" pos="0 0 0.03" {_vis("0.92 0.95 0.98 0.80")}/>',
        f'      <site name="oc_ice_{cid}_grasp" pos="0 0 0.04" size="0.007" rgba="1 0.2 0.2 0.7"/>',
        "    </body>",
    ]


def _cable_power(cid: int, x: float, y: float, z: float) -> list[str]:
    return [
        f'    <body name="oc_cab_pwr_{cid}" pos="{x:.3f} {y:.3f} {max(0.12, z - 0.30):.3f}">',
        f'      <geom type="capsule" size="0.008 0.12" pos="0.10 -0.08 0" euler="0.6 0 0.5" {_vis("0.15 0.15 0.18 1")}/>',
        f'      <geom type="capsule" size="0.008 0.10" pos="0.28 -0.18 -0.04" euler="0.4 0 0.7" {_vis("0.15 0.15 0.18 1")}/>',
        f'      <geom type="box" size="0.028 0.018 0.012" pos="0.40 -0.28 -0.08" {_vis("0.25 0.25 0.28 1")}/>',
        "    </body>",
    ]


def _cable_data(cid: int, x: float, y: float, z: float) -> list[str]:
    return [
        f'    <body name="oc_cab_dat_{cid}" pos="{x:.3f} {y:.3f} {max(0.15, z - 0.25):.3f}">',
        f'      <geom type="capsule" size="0.005 0.11" pos="0.08 -0.10 0.05" euler="0.5 0.4 0" {_vis("0.25 0.45 0.75 1")}/>',
        f'      <geom type="capsule" size="0.005 0.09" pos="0.22 -0.22 0.08" euler="0.3 0.5 0" {_vis("0.25 0.45 0.75 1")}/>',
        "    </body>",
    ]


def _cable_gas(cid: int, x: float, y: float, z: float) -> list[str]:
    return [
        f'    <body name="oc_cab_gas_{cid}" pos="{x:.3f} {y:.3f} {max(0.20, z - 0.15):.3f}">',
        f'      <geom type="capsule" size="0.012 0.14" pos="-0.12 0.05 0.10" euler="0 1.1 0" {_vis("0.55 0.58 0.62 1")}/>',
        f'      <geom type="capsule" size="0.010 0.10" pos="-0.28 0.08 0.18" euler="0.3 0.9 0" {_vis("0.55 0.58 0.62 1")}/>',
        "    </body>",
    ]


def _decor_clutter(cid: int, x: float, y: float, z: float) -> list[str]:
    return [
        f'    <body name="oc_clutter_{cid}" pos="{x:.3f} {y:.3f} {z + 0.03:.3f}">',
        f'      <geom type="box" size="0.04 0.03 0.025" {_vis("0.85 0.86 0.88 1")}/>',
        f'      <geom type="cylinder" size="0.015 0.03" pos="0.06 0 0.01" {_vis("0.15 0.45 0.85 1")}/>',
        f'      <geom type="box" size="0.03 0.02 0.015" pos="-0.05 0.04 0" {_vis("0.95 0.55 0.20 1")}/>',
        "    </body>",
    ]


def _decor_glassware(cid: int, x: float, y: float, z: float) -> list[str]:
    liquids = ("0.20 0.45 0.85 0.55", "0.85 0.25 0.20 0.55", "0.25 0.70 0.35 0.55")
    liq = liquids[cid % 3]
    return [
        f'    <body name="oc_glass_{cid}" pos="{x:.3f} {y:.3f} {z + 0.06:.3f}">',
        f'      <geom type="cylinder" size="0.028 0.055" {_vis("0.85 0.90 0.95 0.30")}/>',
        f'      <geom type="cylinder" size="0.022 0.035" pos="0 0 -0.01" {_vis(liq)}/>',
        f'      <geom type="cylinder" size="0.010 0.025" pos="0 0 0.07" {_vis("0.85 0.90 0.95 0.40")}/>',
        "    </body>",
    ]


def _decor_labels(cid: int, x: float, y: float, z: float) -> list[str]:
    return [
        f'    <body name="oc_label_{cid}" pos="{x:.3f} {y:.3f} {z + 0.04:.3f}">',
        f'      <geom type="box" size="0.06 0.05 0.035" {_vis("0.88 0.90 0.92 1")}/>',
        f'      <geom type="box" size="0.04 0.015 0.02" pos="0 -0.06 0" {_vis("0.25 0.28 0.32 1")}/>',
        f'      <geom type="cylinder" size="0.02 0.03" pos="0.10 0 0" {_vis("0.15 0.15 0.18 1")}/>',
        "    </body>",
    ]


_BUILDERS = {
    "physics_tips": _physics_tips,
    "physics_tubes": _physics_tubes,
    "physics_plates": _physics_plates,
    "physics_bottles": _physics_bottles,
    "physics_pipettes": _physics_pipettes,
    "physics_ice": _physics_ice,
    "cable_power": _cable_power,
    "cable_data": _cable_data,
    "cable_gas": _cable_gas,
    "decor_clutter": _decor_clutter,
    "decor_glassware": _decor_glassware,
    "decor_labels": _decor_labels,
}


def module_xml(cycle: int) -> str:
    theme = _theme_for(cycle)
    _name, x, y, z, _ox, _oy = _slot(cycle)
    builder = _BUILDERS[theme]
    lines = builder(cycle, x, y, z)
    return "\n".join(lines)


def expansion_xml(max_cycles: int | None = None) -> str:
    """Emit all core-overnight modules up to current cycle (or max_cycles)."""
    state = load_state()
    n = int(state.get("cycle", 0))
    if max_cycles is not None:
        n = min(n, max_cycles)
    if n <= 0:
        return "    <!-- core overnight: no modules yet -->"
    parts = [
        f'    <!-- ===== Core overnight densify: {n} modules (装飾→物理→配線) ===== -->',
    ]
    for c in range(1, n + 1):
        parts.append(module_xml(c))
    return "\n".join(parts)


def gap_entries() -> list[dict[str, Any]]:
    state = load_state()
    n = int(state.get("cycle", 0))
    out = []
    for c in range(1, n + 1):
        theme = _theme_for(c)
        name, x, y, z, _, _ = _slot(c)
        out.append({
            "id": f"core_ov_{c:04d}_{theme}",
            "source": "overnight_core",
            "kind": theme.split("_")[0],
            "note": f"cycle {c} {theme} @ {name} ({x:.2f},{y:.2f},{z:.2f})",
        })
    return out
