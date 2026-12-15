"""Procedural overnight expansion for the reference MuJoCo wet-lab.

Each cycle appends a deterministic bay of props (shelves, benches, freezers,
stools, clutter, pedestrians) so the room keeps growing until morning without
hand-authoring every geom.

State: ``docs/benchmarks/2026-11-13/overnight_mujoco/state.json``
"""
from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
STATE_PATH = ROOT / "docs" / "benchmarks" / "2026-11-13" / "overnight_mujoco" / "state.json"
OUT_DIR = STATE_PATH.parent

# Themes rotate so overnight growth stays visually varied.
_THEMES = (
    "consumables_cage",
    "freezer_spillover",
    "bench_bay",
    "office_nook",
    "vivarium_rack",
    "warehouse_pallet",
    "qc_cart_row",
    "aisle_clutter",
    # Wave 2 — denser specialty bays
    "bsc_corridor",
    "ln2_farm",
    "media_prep",
    "seq_aisle",
    "glasswash",
    "server_rack",
    "gowning_lockers",
    "robot_cell",
    # Wave 3 — denser specialty / HTS / analytics
    "hts_island",
    "mass_spec_bay",
    "bioreactor_suite",
    "flow_cytometry",
    "cold_hallway",
    "chemical_store",
    "tissue_culture_wall",
    "ngs_prep_bench",
)


def _vis(rgba: str, contype: int = 0, conaffinity: int = 0) -> str:
    # Overnight modules are visual-only — force contype/conaffinity off so
    # broadphase memory stays bounded as the spiral grows past ~2k bodies.
    return f'rgba="{rgba}" contype="0" conaffinity="0"'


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
    hist = list(state.get("history") or [])
    hist.append({"cycle": state["cycle"], "theme": _THEMES[(state["cycle"] - 1) % len(_THEMES)]})
    state["history"] = hist[-200:]
    save_state(state)
    return state


def _module_origin(cycle: int) -> tuple[float, float]:
    """Spiral modules outward so they don't stack on the core room."""
    ring = 1 + (cycle - 1) // 8
    slot = (cycle - 1) % 8
    ang = slot * (2 * math.pi / 8) + ring * 0.15
    r = 7.5 + ring * 2.2
    return r * math.cos(ang), r * math.sin(ang) + 1.0


def _consumables_cage(cid: int, x: float, y: float) -> list[str]:
    lines = [
        f'    <body name="ov_cage_{cid}" pos="{x:.2f} {y:.2f} 0.90">',
        f'      <geom type="box" size="0.55 0.40 0.90" {_vis("0.55 0.58 0.62 0.30",1,1)}/>',
        f'      <geom type="box" size="0.50 0.35 0.015" pos="0 0 -0.50" {_vis("0.75 0.78 0.82 1",1,1)}/>',
        f'      <geom type="box" size="0.50 0.35 0.015" pos="0 0 0.00" {_vis("0.75 0.78 0.82 1",1,1)}/>',
        f'      <geom type="box" size="0.50 0.35 0.015" pos="0 0 0.50" {_vis("0.75 0.78 0.82 1",1,1)}/>',
    ]
    for i in range(10):
        bx = -0.35 + (i % 5) * 0.15
        by = -0.15 + (i // 5) * 0.25
        lines.append(
            f'      <geom type="box" size="0.06 0.05 0.04" pos="{bx:.2f} {by:.2f} 0.08" '
            f'{_vis("0.95 0.85 0.25 1")}/>'
        )
    lines.append("    </body>")
    return lines


def _freezer_spillover(cid: int, x: float, y: float) -> list[str]:
    lines = []
    for i in range(2):
        yy = y + i * 1.0
        lines += [
            f'    <body name="ov_ult_{cid}_{i}" pos="{x:.2f} {yy:.2f} 0.95">',
            f'      <geom type="box" size="0.40 0.35 0.95" {_vis("0.80 0.82 0.86 1",1,1)}/>',
            f'      <geom type="box" size="0.36 0.02 0.85" pos="0 -0.37 0" {_vis("0.68 0.70 0.75 1")}/>',
            f'      <geom type="box" size="0.08 0.02 0.05" pos="0 -0.40 0.70" {_vis("0.15 0.18 0.22 1")}/>',
            "    </body>",
        ]
    return lines


def _bench_bay(cid: int, x: float, y: float) -> list[str]:
    lines = [
        f'    <body name="ov_bench_{cid}" pos="{x:.2f} {y:.2f} 0.45">',
        f'      <geom type="box" size="1.20 0.40 0.03" {_vis("0.12 0.12 0.14 1",1,1)}/>',
        f'      <geom type="box" size="1.15 0.35 0.40" pos="0 0 -0.43" {_vis("0.55 0.58 0.62 1",1,1)}/>',
        f'      <geom type="box" size="0.08 0.06 0.05" pos="-0.70 0 0.06" {_vis("0.15 0.40 0.80 1")}/>',
        f'      <geom type="box" size="0.06 0.04 0.03" pos="-0.40 0 0.05" {_vis("0.95 0.85 0.25 1")}/>',
        f'      <geom type="cylinder" size="0.03 0.08" pos="0.0 0 0.10" {_vis("0.85 0.90 0.95 0.55")}/>',
        f'      <geom type="cylinder" size="0.03 0.08" pos="0.20 0 0.10" {_vis("0.40 0.25 0.12 1")}/>',
        f'      <geom type="box" size="0.10 0.08 0.06" pos="0.60 0 0.08" {_vis("0.25 0.28 0.32 1")}/>',
        f'      <geom type="box" size="0.045 0.035 0.04" pos="-0.95 0 0.07" {_vis("0.40 0.60 0.82 1")}/>',
        f'      <geom type="cylinder" size="0.01 0.11" pos="0.40 0 0.14" {_vis("0.15 0.45 0.85 1")}/>',
        f'      <geom type="box" size="0.05 0.035 0.025" pos="0.85 0 0.05" {_vis("0.95 0.85 0.25 1")}/>',
        "    </body>",
    ]
    for i, dx in enumerate((-0.6, 0.0, 0.6)):
        lines += [
            f'    <body name="ov_stool_{cid}_{i}" pos="{x + dx:.2f} {y - 0.7:.2f} 0.35">',
            f'      <geom type="cylinder" size="0.13 0.025" {_vis("0.12 0.12 0.14 1",1,1)}/>',
            f'      <geom type="cylinder" size="0.03 0.28" pos="0 0 -0.28" {_vis("0.25 0.25 0.28 1",1,1)}/>',
            "    </body>",
        ]
    return lines


def _office_nook(cid: int, x: float, y: float) -> list[str]:
    return [
        f'    <body name="ov_office_{cid}" pos="{x:.2f} {y:.2f} 0.40">',
        f'      <geom type="box" size="0.70 0.40 0.02" {_vis("0.85 0.75 0.55 1",1,1)}/>',
        f'      <geom type="box" size="0.22 0.01 0.14" pos="-0.20 -0.25 0.20" {_vis("0.08 0.10 0.14 1")}/>',
        f'      <geom type="box" size="0.20 0.005 0.12" pos="-0.20 -0.24 0.20" {_vis("0.25 0.55 0.75 1")}/>',
        f'      <geom type="box" size="0.15 0.10 0.02" pos="0.25 0 0.03" {_vis("0.95 0.95 0.90 1")}/>',
        f'      <geom type="cylinder" size="0.16 0.03" pos="0 -0.65 -0.05" {_vis("0.25 0.28 0.32 1",1,1)}/>',
        "    </body>",
        f'    <body name="ov_ped_{cid}" pos="{x + 0.9:.2f} {y:.2f} 0.95">',
        f'      <geom type="box" size="0.14 0.08 0.24" {_vis("0.95 0.95 0.96 1")}/>',
        f'      <geom type="sphere" size="0.075" pos="0 0 0.34" {_vis("0.70 0.55 0.45 1")}/>',
        f'      <geom type="capsule" size="0.028 0.13" pos="-0.07 0 -0.42" {_vis("0.20 0.25 0.45 1")}/>',
        f'      <geom type="capsule" size="0.028 0.13" pos="0.07 0 -0.42" {_vis("0.20 0.25 0.45 1")}/>',
        "    </body>",
    ]


def _vivarium_rack(cid: int, x: float, y: float) -> list[str]:
    lines = [
        f'    <body name="ov_vivi_{cid}" pos="{x:.2f} {y:.2f} 0.95">',
        f'      <geom type="box" size="0.60 0.35 0.015" pos="0 0 -0.70" {_vis("0.75 0.78 0.82 1",1,1)}/>',
        f'      <geom type="box" size="0.60 0.35 0.015" pos="0 0 -0.20" {_vis("0.75 0.78 0.82 1",1,1)}/>',
        f'      <geom type="box" size="0.60 0.35 0.015" pos="0 0 0.30" {_vis("0.75 0.78 0.82 1",1,1)}/>',
        f'      <geom type="cylinder" size="0.02 0.95" pos="-0.55 -0.30 0" {_vis("0.70 0.73 0.78 1",1,1)}/>',
        f'      <geom type="cylinder" size="0.02 0.95" pos="0.55 -0.30 0" {_vis("0.70 0.73 0.78 1",1,1)}/>',
        f'      <geom type="cylinder" size="0.02 0.95" pos="-0.55 0.30 0" {_vis("0.70 0.73 0.78 1",1,1)}/>',
        f'      <geom type="cylinder" size="0.02 0.95" pos="0.55 0.30 0" {_vis("0.70 0.73 0.78 1",1,1)}/>',
    ]
    for i in range(6):
        bx = -0.35 + (i % 3) * 0.30
        bz = -0.55 + (i // 3) * 0.50
        lines.append(
            f'      <geom type="box" size="0.12 0.10 0.08" pos="{bx:.2f} 0 {bz:.2f}" '
            f'{_vis("0.85 0.90 0.95 0.40")}/>'
        )
    lines.append("    </body>")
    return lines


def _warehouse_pallet(cid: int, x: float, y: float) -> list[str]:
    lines = [
        f'    <body name="ov_pallet_{cid}" pos="{x:.2f} {y:.2f} 0.15">',
        f'      <geom type="box" size="0.55 0.40 0.08" {_vis("0.55 0.40 0.25 1",1,1)}/>',
    ]
    for i in range(4):
        bx = -0.25 + (i % 2) * 0.40
        by = -0.15 + (i // 2) * 0.30
        lines.append(
            f'      <geom type="box" size="0.18 0.14 0.20" pos="{bx:.2f} {by:.2f} 0.28" '
            f'{_vis("0.75 0.65 0.45 1")}/>'
        )
    lines.append("    </body>")
    return lines


def _qc_cart_row(cid: int, x: float, y: float) -> list[str]:
    lines = []
    for i in range(3):
        xx = x + i * 0.7
        lines += [
            f'    <body name="ov_cart_{cid}_{i}" pos="{xx:.2f} {y:.2f} 0.55">',
            f'      <geom type="box" size="0.25 0.20 0.015" {_vis("0.75 0.78 0.82 1",1,1)}/>',
            f'      <geom type="box" size="0.25 0.20 0.015" pos="0 0 -0.35" {_vis("0.75 0.78 0.82 1",1,1)}/>',
            f'      <geom type="cylinder" size="0.015 0.40" pos="-0.20 -0.15 -0.15" {_vis("0.55 0.58 0.62 1",1,1)}/>',
            f'      <geom type="cylinder" size="0.015 0.40" pos="0.20 -0.15 -0.15" {_vis("0.55 0.58 0.62 1",1,1)}/>',
            f'      <geom type="box" size="0.08 0.06 0.06" pos="0 0 0.08" {_vis("0.15 0.45 0.85 1")}/>',
            "    </body>",
        ]
    return lines


def _aisle_clutter(cid: int, x: float, y: float) -> list[str]:
    lines = [
        f'    <body name="ov_clutter_{cid}" pos="{x:.2f} {y:.2f} 0.35">',
        f'      <geom type="cylinder" size="0.10 0.25" {_vis("0.85 0.12 0.10 1",1,1)}/>',
        f'      <geom type="box" size="0.15 0.12 0.20" pos="0.35 0 0" {_vis("0.95 0.85 0.15 1",1,1)}/>',
        f'      <geom type="box" size="0.20 0.15 0.08" pos="-0.40 0 -0.10" {_vis("0.55 0.40 0.25 1")}/>',
        f'      <geom type="box" size="0.12 0.08 0.06" pos="0.55 0.25 0.05" {_vis("0.40 0.60 0.82 1")}/>',
        f'      <geom type="cylinder" size="0.04 0.12" pos="-0.55 0.20 0.10" {_vis("0.20 0.55 0.85 0.55")}/>',
    ]
    for i in range(5):
        lines.append(
            f'      <geom type="cylinder" size="0.025 0.08" pos="{-0.15 + i * 0.08:.2f} 0.20 0.15" '
            f'{_vis("0.35 0.20 0.10 1")}/>'
        )
    lines.append("    </body>")
    return lines


def _bsc_corridor(cid: int, x: float, y: float) -> list[str]:
    lines = []
    for i in range(2):
        xx = x + i * 1.4
        lines += [
            f'    <body name="ov_bsc_{cid}_{i}" pos="{xx:.2f} {y:.2f} 1.05">',
            f'      <geom type="box" size="0.55 0.35 0.70" {_vis("0.88 0.90 0.92 1",1,1)}/>',
            f'      <geom type="box" size="0.48 0.01 0.45" pos="0 -0.36 0.05" {_vis("0.55 0.75 0.90 0.35")}/>',
            f'      <geom type="box" size="0.40 0.25 0.01" pos="0 0 -0.55" {_vis("0.75 0.78 0.82 1")}/>',
            f'      <light pos="0 0 0.55" dir="0 0 -1" diffuse="0.4 0.55 0.7"/>',
            "    </body>",
        ]
    return lines


def _ln2_farm(cid: int, x: float, y: float) -> list[str]:
    lines = []
    for i in range(3):
        xx = x + (i % 3) * 0.85
        lines += [
            f'    <body name="ov_ln2_{cid}_{i}" pos="{xx:.2f} {y:.2f} 0.75">',
            f'      <geom type="cylinder" size="0.28 0.70" {_vis("0.70 0.72 0.78 1",1,1)}/>',
            f'      <geom type="cylinder" size="0.22 0.05" pos="0 0 0.75" {_vis("0.55 0.58 0.62 1")}/>',
            f'      <geom type="box" size="0.06 0.04 0.03" pos="0.20 0 0.55" {_vis("0.15 0.45 0.85 1")}/>',
            "    </body>",
        ]
    return lines


def _media_prep(cid: int, x: float, y: float) -> list[str]:
    lines = [
        f'    <body name="ov_media_{cid}" pos="{x:.2f} {y:.2f} 0.45">',
        f'      <geom type="box" size="1.0 0.40 0.03" {_vis("0.92 0.93 0.95 1",1,1)}/>',
        f'      <geom type="box" size="0.95 0.35 0.40" pos="0 0 -0.43" {_vis("0.55 0.58 0.62 1",1,1)}/>',
        f'      <geom type="cylinder" size="0.08 0.12" pos="-0.55 0 0.15" {_vis("0.85 0.90 0.95 0.45")}/>',
        f'      <geom type="cylinder" size="0.06 0.10" pos="-0.30 0 0.13" {_vis("0.40 0.25 0.12 1")}/>',
        f'      <geom type="box" size="0.18 0.14 0.10" pos="0.10 0 0.12" {_vis("0.25 0.28 0.32 1")}/>',
        f'      <geom type="box" size="0.12 0.10 0.08" pos="0.45 0 0.10" {_vis("0.95 0.85 0.25 1")}/>',
        f'      <geom type="cylinder" size="0.05 0.15" pos="0.75 0 0.18" {_vis("0.75 0.88 0.95 0.50")}/>',
        "    </body>",
    ]
    return lines


def _seq_aisle(cid: int, x: float, y: float) -> list[str]:
    lines = []
    for i, (dx, label_h) in enumerate(((-0.7, 0.55), (0.0, 0.70), (0.7, 0.50))):
        lines += [
            f'    <body name="ov_seq_{cid}_{i}" pos="{x + dx:.2f} {y:.2f} {label_h:.2f}">',
            f'      <geom type="box" size="0.28 0.22 {label_h * 0.55:.2f}" {_vis("0.18 0.20 0.24 1",1,1)}/>',
            f'      <geom type="box" size="0.20 0.01 0.12" pos="0 -0.23 0.15" {_vis("0.25 0.55 0.75 1")}/>',
            f'      <geom type="box" size="0.08 0.06 0.03" pos="0 0 {label_h * 0.5:.2f}" {_vis("0.15 0.85 0.35 1")}/>',
            "    </body>",
        ]
    return lines


def _glasswash(cid: int, x: float, y: float) -> list[str]:
    return [
        f'    <body name="ov_wash_{cid}" pos="{x:.2f} {y:.2f} 0.55">',
        f'      <geom type="box" size="0.70 0.40 0.02" {_vis("0.85 0.86 0.88 1",1,1)}/>',
        f'      <geom type="box" size="0.25 0.20 0.18" pos="-0.30 0 0.20" {_vis("0.70 0.85 0.95 0.40",1,1)}/>',
        f'      <geom type="box" size="0.30 0.25 0.25" pos="0.25 0 0.25" {_vis("0.88 0.89 0.91 1",1,1)}/>',
        f'      <geom type="cylinder" size="0.04 0.08" pos="-0.30 0 0.42" {_vis("0.55 0.58 0.62 1")}/>',
        f'      <geom type="box" size="0.15 0.12 0.10" pos="0.55 0.35 0.05" {_vis("0.95 0.95 0.90 1")}/>',
        "    </body>",
        f'    <body name="ov_dishrack_{cid}" pos="{x + 1.0:.2f} {y:.2f} 0.70">',
        f'      <geom type="box" size="0.35 0.25 0.015" pos="0 0 -0.30" {_vis("0.75 0.78 0.82 1",1,1)}/>',
        f'      <geom type="box" size="0.35 0.25 0.015" {_vis("0.75 0.78 0.82 1",1,1)}/>',
        f'      <geom type="box" size="0.35 0.25 0.015" pos="0 0 0.30" {_vis("0.75 0.78 0.82 1",1,1)}/>',
        f'      <geom type="cylinder" size="0.015 0.55" pos="-0.30 -0.20 0" {_vis("0.55 0.58 0.62 1",1,1)}/>',
        f'      <geom type="cylinder" size="0.015 0.55" pos="0.30 -0.20 0" {_vis("0.55 0.58 0.62 1",1,1)}/>',
        "    </body>",
    ]


def _server_rack(cid: int, x: float, y: float) -> list[str]:
    lines = [
        f'    <body name="ov_server_{cid}" pos="{x:.2f} {y:.2f} 1.0">',
        f'      <geom type="box" size="0.30 0.40 0.95" {_vis("0.25 0.28 0.32 1",1,1)}/>',
    ]
    for i in range(8):
        bz = -0.75 + i * 0.20
        lines.append(
            f'      <geom type="box" size="0.28 0.02 0.06" pos="0 -0.38 {bz:.2f}" '
            f'{_vis("0.15 0.15 0.18 1")}/>'
        )
        lines.append(
            f'      <geom type="box" size="0.02 0.01 0.02" pos="0.20 -0.41 {bz:.2f}" '
            f'{_vis("0.15 0.85 0.35 1")}/>'
        )
    lines.append("    </body>")
    lines += [
        f'    <body name="ov_ups_{cid}" pos="{x + 0.7:.2f} {y:.2f} 0.40">',
        f'      <geom type="box" size="0.25 0.30 0.35" {_vis("0.35 0.38 0.42 1",1,1)}/>',
        f'      <geom type="box" size="0.08 0.02 0.04" pos="0 -0.32 0.20" {_vis("0.15 0.45 0.85 1")}/>',
        "    </body>",
    ]
    return lines


def _gowning_lockers(cid: int, x: float, y: float) -> list[str]:
    lines = [
        f'    <body name="ov_lockers_{cid}" pos="{x:.2f} {y:.2f} 0.90">',
        f'      <geom type="box" size="1.20 0.25 0.90" {_vis("0.75 0.78 0.82 1",1,1)}/>',
    ]
    for i in range(6):
        bx = -0.90 + i * 0.35
        lines += [
            f'      <geom type="box" size="0.15 0.01 0.75" pos="{bx:.2f} -0.26 0" {_vis("0.68 0.70 0.75 1")}/>',
            f'      <geom type="box" size="0.02 0.02 0.04" pos="{bx:.2f} -0.28 0.10" {_vis("0.15 0.18 0.22 1")}/>',
        ]
    lines.append("    </body>")
    lines += [
        f'    <body name="ov_bench_gown_{cid}" pos="{x:.2f} {y - 0.8:.2f} 0.40">',
        f'      <geom type="box" size="0.60 0.25 0.02" {_vis("0.85 0.75 0.55 1",1,1)}/>',
        f'      <geom type="box" size="0.12 0.10 0.08" pos="-0.30 0 0.10" {_vis("0.95 0.95 0.96 1")}/>',
        f'      <geom type="cylinder" size="0.08 0.12" pos="0.25 0 0.14" {_vis("0.15 0.45 0.85 0.55")}/>',
        "    </body>",
    ]
    return lines


def _robot_cell(cid: int, x: float, y: float) -> list[str]:
    return [
        f'    <body name="ov_robot_{cid}" pos="{x:.2f} {y:.2f} 0.55">',
        f'      <geom type="cylinder" size="0.18 0.08" {_vis("0.25 0.28 0.32 1",1,1)}/>',
        f'      <geom type="capsule" size="0.04 0.25" pos="0 0 0.30" {_vis("0.85 0.55 0.15 1")}/>',
        f'      <geom type="capsule" size="0.035 0.22" pos="0.20 0 0.55" euler="0 1.0 0" {_vis("0.85 0.55 0.15 1")}/>',
        f'      <geom type="box" size="0.04 0.03 0.03" pos="0.40 0 0.70" {_vis("0.15 0.15 0.18 1")}/>',
        "    </body>",
        f'    <body name="ov_deck_{cid}" pos="{x + 0.9:.2f} {y:.2f} 0.45">',
        f'      <geom type="box" size="0.50 0.35 0.03" {_vis("0.55 0.58 0.62 1",1,1)}/>',
        f'      <geom type="box" size="0.12 0.08 0.04" pos="-0.25 0 0.07" {_vis("0.95 0.85 0.25 1")}/>',
        f'      <geom type="box" size="0.12 0.08 0.04" pos="0.0 0 0.07" {_vis("0.85 0.90 0.95 0.55")}/>',
        f'      <geom type="box" size="0.12 0.08 0.04" pos="0.25 0 0.07" {_vis("0.15 0.45 0.85 1")}/>',
        f'      <geom type="box" size="0.45 0.30 0.35" pos="0 0 -0.38" {_vis("0.35 0.38 0.42 1",1,1)}/>',
        "    </body>",
    ]


def _hts_island(cid: int, x: float, y: float) -> list[str]:
    lines = [
        f'    <body name="ov_hts_{cid}" pos="{x:.2f} {y:.2f} 0.45">',
        f'      <geom type="box" size="1.40 0.70 0.03" {_vis("0.85 0.86 0.88 1",1,1)}/>',
        f'      <geom type="box" size="1.30 0.60 0.40" pos="0 0 -0.43" {_vis("0.55 0.58 0.62 1",1,1)}/>',
        f'      <geom type="box" size="0.28 0.22 0.18" pos="-0.80 0 0.20" {_vis("0.25 0.45 0.55 1")}/>',
        f'      <geom type="box" size="0.30 0.25 0.12" pos="-0.20 0 0.15" {_vis("0.92 0.93 0.95 1")}/>',
        f'      <geom type="box" size="0.22 0.18 0.14" pos="0.40 0 0.16" {_vis("0.88 0.89 0.91 1")}/>',
        f'      <geom type="box" size="0.18 0.16 0.12" pos="0.90 0 0.14" {_vis("0.25 0.28 0.32 1")}/>',
    ]
    for i in range(6):
        bx = -0.90 + i * 0.35
        lines.append(
            f'      <geom type="box" size="0.064 0.043 0.006" pos="{bx:.2f} 0.40 0.05" '
            f'{_vis("0.20 0.55 0.35 1")}/>'
        )
    lines.append("    </body>")
    lines += [
        f'    <body name="ov_hts_hotel_{cid}" pos="{x + 1.8:.2f} {y:.2f} 1.00">',
        f'      <geom type="box" size="0.30 0.35 0.95" {_vis("0.55 0.58 0.62 1",1,1)}/>',
        f'      <geom type="box" size="0.24 0.02 0.08" pos="0 -0.37 0.50" {_vis("0.85 0.88 0.92 1")}/>',
        f'      <geom type="box" size="0.24 0.02 0.08" pos="0 -0.37 0.20" {_vis("0.85 0.88 0.92 1")}/>',
        f'      <geom type="box" size="0.24 0.02 0.08" pos="0 -0.37 -0.10" {_vis("0.85 0.88 0.92 1")}/>',
        "    </body>",
    ]
    return lines


def _mass_spec_bay(cid: int, x: float, y: float) -> list[str]:
    return [
        f'    <body name="ov_ms_{cid}" pos="{x:.2f} {y:.2f} 0.85">',
        f'      <geom type="box" size="0.55 0.40 0.55" {_vis("0.88 0.89 0.91 1",1,1)}/>',
        f'      <geom type="cylinder" size="0.12 0.35" pos="0.45 0 0.10" {_vis("0.55 0.58 0.62 1")}/>',
        f'      <geom type="box" size="0.20 0.01 0.15" pos="0 -0.42 0.25" {_vis("0.15 0.40 0.70 1")}/>',
        f'      <geom type="box" size="0.15 0.12 0.10" pos="-0.35 0 0.60" {_vis("0.25 0.28 0.32 1")}/>',
        "    </body>",
        f'    <body name="ov_lc_{cid}" pos="{x - 0.9:.2f} {y:.2f} 0.55">',
        f'      <geom type="box" size="0.25 0.22 0.22" {_vis("0.92 0.93 0.95 1",1,1)}/>',
        f'      <geom type="cylinder" size="0.04 0.12" pos="0 0 0.28" {_vis("0.75 0.88 0.95 0.50")}/>',
        f'      <geom type="box" size="0.08 0.01 0.04" pos="0 -0.23 0.10" {_vis("0.15 0.40 0.70 1")}/>',
        "    </body>",
        f'    <body name="ov_ms_pc_{cid}" pos="{x + 0.9:.2f} {y:.2f} 0.55">',
        f'      <geom type="box" size="0.22 0.01 0.14" pos="0 -0.20 0.25" {_vis("0.08 0.10 0.14 1")}/>',
        f'      <geom type="box" size="0.20 0.005 0.12" pos="0 -0.19 0.25" {_vis("0.25 0.55 0.75 1")}/>',
        f'      <geom type="box" size="0.18 0.14 0.02" {_vis("0.85 0.86 0.88 1")}/>',
        "    </body>",
    ]


def _bioreactor_suite(cid: int, x: float, y: float) -> list[str]:
    lines = []
    for i in range(3):
        xx = x + i * 0.85
        lines += [
            f'    <body name="ov_br_{cid}_{i}" pos="{xx:.2f} {y:.2f} 0.70">',
            f'      <geom type="cylinder" size="0.22 0.45" {_vis("0.85 0.90 0.95 0.45",1,1)}/>',
            f'      <geom type="cylinder" size="0.18 0.05" pos="0 0 0.50" {_vis("0.55 0.58 0.62 1")}/>',
            f'      <geom type="cylinder" size="0.03 0.20" pos="0.18 0 0.35" {_vis("0.75 0.78 0.82 1")}/>',
            f'      <geom type="box" size="0.08 0.06 0.04" pos="0 0.20 0.55" {_vis("0.15 0.45 0.85 1")}/>',
            "    </body>",
        ]
    lines += [
        f'    <body name="ov_br_ctrl_{cid}" pos="{x + 1.2:.2f} {y - 0.7:.2f} 0.55">',
        f'      <geom type="box" size="0.30 0.20 0.25" {_vis("0.25 0.28 0.32 1",1,1)}/>',
        f'      <geom type="box" size="0.18 0.01 0.10" pos="0 -0.21 0.08" {_vis("0.15 0.85 0.35 1")}/>',
        "    </body>",
    ]
    return lines


def _flow_cytometry(cid: int, x: float, y: float) -> list[str]:
    return [
        f'    <body name="ov_facs_{cid}" pos="{x:.2f} {y:.2f} 0.70">',
        f'      <geom type="box" size="0.45 0.35 0.40" {_vis("0.92 0.93 0.95 1",1,1)}/>',
        f'      <geom type="box" size="0.25 0.01 0.20" pos="0 -0.36 0.10" {_vis("0.70 0.85 0.95 0.40")}/>',
        f'      <geom type="cylinder" size="0.08 0.15" pos="0.25 0 0.45" {_vis("0.25 0.28 0.32 1")}/>',
        f'      <geom type="box" size="0.10 0.08 0.06" pos="-0.25 0 0.45" {_vis("0.15 0.45 0.85 1")}/>',
        "    </body>",
        f'    <body name="ov_facs_pc_{cid}" pos="{x + 0.9:.2f} {y:.2f} 0.55">',
        f'      <geom type="box" size="0.22 0.01 0.14" pos="0 -0.20 0.25" {_vis("0.08 0.10 0.14 1")}/>',
        f'      <geom type="box" size="0.20 0.005 0.12" pos="0 -0.19 0.25" {_vis("0.25 0.55 0.75 1")}/>',
        f'      <geom type="box" size="0.15 0.10 0.02" {_vis("0.95 0.95 0.90 1")}/>',
        "    </body>",
        f'    <body name="ov_facs_cart_{cid}" pos="{x - 0.8:.2f} {y:.2f} 0.50">',
        f'      <geom type="box" size="0.25 0.20 0.015" {_vis("0.75 0.78 0.82 1",1,1)}/>',
        f'      <geom type="box" size="0.20 0.15 0.12" pos="0 0 0.14" {_vis("0.85 0.90 0.95 0.45")}/>',
        f'      <geom type="cylinder" size="0.03 0.08" pos="-0.08 0.05 0.28" {_vis("0.40 0.25 0.12 1")}/>',
        "    </body>",
    ]


def _cold_hallway(cid: int, x: float, y: float) -> list[str]:
    lines = []
    for i in range(4):
        xx = x + (i % 2) * 1.0
        yy = y + (i // 2) * 1.1
        kind = "fridge" if i % 2 == 0 else "ult"
        h = 0.85 if kind == "fridge" else 0.95
        rgba = "0.88 0.90 0.93 1" if kind == "fridge" else "0.80 0.82 0.86 1"
        lines += [
            f'    <body name="ov_cold_{cid}_{i}" pos="{xx:.2f} {yy:.2f} {h:.2f}">',
            f'      <geom type="box" size="0.40 0.35 {h:.2f}" {_vis(rgba,1,1)}/>',
            f'      <geom type="box" size="0.36 0.02 {h - 0.10:.2f}" pos="0 -0.37 0" {_vis("0.68 0.70 0.75 1")}/>',
            f'      <geom type="box" size="0.08 0.02 0.05" pos="0 -0.40 {h * 0.6:.2f}" {_vis("0.15 0.18 0.22 1")}/>',
            "    </body>",
        ]
    return lines


def _chemical_store(cid: int, x: float, y: float) -> list[str]:
    lines = [
        f'    <body name="ov_chem_{cid}" pos="{x:.2f} {y:.2f} 0.95">',
        f'      <geom type="box" size="0.90 0.30 0.015" pos="0 0 -0.70" {_vis("0.75 0.78 0.82 1",1,1)}/>',
        f'      <geom type="box" size="0.90 0.30 0.015" pos="0 0 -0.20" {_vis("0.75 0.78 0.82 1",1,1)}/>',
        f'      <geom type="box" size="0.90 0.30 0.015" pos="0 0 0.30" {_vis("0.75 0.78 0.82 1",1,1)}/>',
        f'      <geom type="box" size="0.90 0.30 0.015" pos="0 0 0.70" {_vis("0.75 0.78 0.82 1",1,1)}/>',
    ]
    for i in range(12):
        bx = -0.70 + (i % 6) * 0.28
        bz = -0.50 + (i // 6) * 0.50
        rgba = ("0.85 0.12 0.10 1", "0.95 0.85 0.15 1", "0.20 0.55 0.85 0.55", "0.35 0.20 0.10 1")[i % 4]
        lines.append(
            f'      <geom type="cylinder" size="0.04 0.08" pos="{bx:.2f} 0 {bz:.2f}" {_vis(rgba)}/>'
        )
    lines.append("    </body>")
    lines += [
        f'    <body name="ov_flam2_{cid}" pos="{x + 1.3:.2f} {y:.2f} 0.70">',
        f'      <geom type="box" size="0.30 0.28 0.70" {_vis("0.95 0.85 0.15 1",1,1)}/>',
        f'      <geom type="box" size="0.26 0.02 0.55" pos="0 -0.30 0" {_vis("0.90 0.75 0.10 1")}/>',
        "    </body>",
    ]
    return lines


def _tissue_culture_wall(cid: int, x: float, y: float) -> list[str]:
    lines = []
    for i in range(2):
        xx = x + i * 1.5
        lines += [
            f'    <body name="ov_tc_bsc_{cid}_{i}" pos="{xx:.2f} {y:.2f} 1.05">',
            f'      <geom type="box" size="0.60 0.40 0.70" {_vis("0.88 0.90 0.92 1",1,1)}/>',
            f'      <geom type="box" size="0.52 0.01 0.45" pos="0 -0.41 0.05" {_vis("0.55 0.75 0.90 0.35")}/>',
            f'      <light pos="0 0 0.55" dir="0 0 -1" diffuse="0.35 0.5 0.65"/>',
            "    </body>",
            f'    <body name="ov_tc_inc_{cid}_{i}" pos="{xx:.2f} {y + 1.0:.2f} 0.85">',
            f'      <geom type="box" size="0.40 0.35 0.75" {_vis("0.85 0.86 0.88 1",1,1)}/>',
            f'      <geom type="box" size="0.32 0.02 0.55" pos="0 -0.37 0" {_vis("0.70 0.85 0.95 0.40")}/>',
            f'      <geom type="box" size="0.08 0.02 0.04" pos="0 -0.39 0.50" {_vis("0.15 0.15 0.18 1")}/>',
            "    </body>",
        ]
    return lines


def _ngs_prep_bench(cid: int, x: float, y: float) -> list[str]:
    lines = [
        f'    <body name="ov_ngs_{cid}" pos="{x:.2f} {y:.2f} 0.45">',
        f'      <geom type="box" size="1.50 0.45 0.03" {_vis("0.12 0.12 0.14 1",1,1)}/>',
        f'      <geom type="box" size="1.40 0.40 0.40" pos="0 0 -0.43" {_vis("0.55 0.58 0.62 1",1,1)}/>',
        f'      <geom type="box" size="0.28 0.22 0.18" pos="-0.90 0 0.20" {_vis("0.18 0.20 0.24 1")}/>',
        f'      <geom type="box" size="0.22 0.18 0.16" pos="-0.40 0 0.18" {_vis("0.15 0.55 0.45 1")}/>',
        f'      <geom type="box" size="0.18 0.22 0.18" pos="0.10 0 0.20" {_vis("0.92 0.93 0.95 1")}/>',
        f'      <geom type="cylinder" size="0.06 0.10" pos="0.50 0 0.14" {_vis("0.85 0.90 0.95 0.50")}/>',
        f'      <geom type="box" size="0.15 0.12 0.08" pos="0.90 0 0.10" {_vis("0.95 0.85 0.25 1")}/>',
        f'      <geom type="box" size="0.12 0.10 0.06" pos="1.20 0 0.08" {_vis("0.15 0.45 0.85 1")}/>',
    ]
    for i in range(4):
        lines.append(
            f'      <geom type="box" size="0.064 0.043 0.006" pos="{-0.60 + i * 0.25:.2f} 0.30 0.05" '
            f'{_vis("0.20 0.55 0.35 1")}/>'
        )
    lines.append("    </body>")
    return lines


_BUILDERS = {
    "consumables_cage": _consumables_cage,
    "freezer_spillover": _freezer_spillover,
    "bench_bay": _bench_bay,
    "office_nook": _office_nook,
    "vivarium_rack": _vivarium_rack,
    "warehouse_pallet": _warehouse_pallet,
    "qc_cart_row": _qc_cart_row,
    "aisle_clutter": _aisle_clutter,
    "bsc_corridor": _bsc_corridor,
    "ln2_farm": _ln2_farm,
    "media_prep": _media_prep,
    "seq_aisle": _seq_aisle,
    "glasswash": _glasswash,
    "server_rack": _server_rack,
    "gowning_lockers": _gowning_lockers,
    "robot_cell": _robot_cell,
    "hts_island": _hts_island,
    "mass_spec_bay": _mass_spec_bay,
    "bioreactor_suite": _bioreactor_suite,
    "flow_cytometry": _flow_cytometry,
    "cold_hallway": _cold_hallway,
    "chemical_store": _chemical_store,
    "tissue_culture_wall": _tissue_culture_wall,
    "ngs_prep_bench": _ngs_prep_bench,
}


def _theme_for_cycle(cycle: int, state: dict[str, Any] | None = None) -> str:
    """Prefer theme recorded in state history so regenerating XML stays stable."""
    st = state if state is not None else load_state()
    for h in st.get("history") or []:
        if int(h.get("cycle", -1)) == cycle and h.get("theme") in _BUILDERS:
            return str(h["theme"])
    return _THEMES[(cycle - 1) % len(_THEMES)]


def expansion_xml(through_cycle: int | None = None) -> str:
    """Emit all overnight modules up to ``through_cycle`` (inclusive)."""
    state = load_state()
    n = int(through_cycle if through_cycle is not None else state.get("cycle", 0))
    if n <= 0:
        return "    <!-- overnight expansion: none yet -->"
    lines = [
        f'    <!-- ===== Overnight expansion modules 1..{n} ===== -->',
        # Larger floor plane for outer rings
        f'    <geom name="ov_floor_ext" type="plane" size="{10 + n * 0.15:.1f} {9 + n * 0.12:.1f} 0.05" '
        f'pos="0 0 -0.001" {_vis("0.50 0.40 0.28 1")}/>',
    ]
    for c in range(1, n + 1):
        theme = _theme_for_cycle(c, state)
        ox, oy = _module_origin(c)
        lines.extend(_BUILDERS[theme](c, ox, oy))
    return "\n".join(lines)


def gap_entries_for_cycles(n: int) -> list[dict[str, Any]]:
    """Synthetic gap inventory rows for overnight modules."""
    state = load_state()
    out = []
    for c in range(1, n + 1):
        theme = _theme_for_cycle(c, state)
        out.append({
            "id": f"overnight_{theme}_{c}",
            "source": "overnight",
            "kind": "procedural",
            "note": f"Cycle {c} spiral module theme={theme}",
        })
    return out
