#!/usr/bin/env python3
"""Smoke: wetlab arm + electric_pipette tip attach → transfer → eject.

Usage:
  bash scripts/run_mujoco_wsl.sh experiments/mujoco_pipette_wetlab.py
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from biospatial_os.labrules.pipette import Technique, WellState
from biospatial_os.sim_mujoco.lab_arm import LabArmSim


def main() -> int:
    sim = LabArmSim.create(electric_pipette=True)
    attach = sim.try_attach_tip_p200(0, depth_m=0.005)
    vol = sim.pipette_set_volume(80.0)
    src = WellState("A1", volume_ul=500.0, contents_id="buffer")
    dst = WellState("B1", volume_ul=0.0, capacity_ul=300.0, contents_id="empty")
    asp = sim.pipette_aspirate(src, technique=Technique(immersion_m=0.003, prewet=True))
    disp = sim.pipette_dispense(dst)
    ej = sim.eject_tip_p200(0)
    report = {
        "attach_ok": bool(attach.get("ok")),
        "volume_ok": bool(vol.ok),
        "aspirate_ul": asp.transferred_ul,
        "dispense_ul": disp.transferred_ul,
        "dest_ul": dst.volume_ul,
        "eject_ok": bool(ej.get("ok")),
        "pass": bool(
            attach.get("ok") and vol.ok and asp.ok and disp.ok and ej.get("ok")
            and dst.volume_ul > 70.0
        ),
    }
    out = ROOT / "docs" / "benchmarks" / "2026-11-13" / "pipette_wetlab_smoke.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps(report, indent=2))
    print(f"wrote {out}")
    return 0 if report["pass"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
