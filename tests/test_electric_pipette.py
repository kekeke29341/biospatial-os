"""Electric pipette controller + aliquot protocol."""
from __future__ import annotations

from biospatial_os.sim_mujoco.electric_pipette import (
    ElectricPipette,
    aliquot_protocol,
    prewet,
    serial_dilution,
)
from biospatial_os.labrules.pipette import Technique, WellState, load_calibration


def test_controller_analytic_transfer():
    pip = ElectricPipette(use_mujoco=False)
    assert pip.try_attach_tip(depth_m=0.005)["ok"]
    pip.set_volume(100.0)
    src = WellState("A1", volume_ul=500.0, contents_id="buffer")
    dst = WellState("B1", volume_ul=0.0, capacity_ul=300.0, contents_id="empty")
    a = pip.aspirate(src, technique=Technique(immersion_m=0.003, prewet=True))
    b = pip.dispense(dst)
    assert a.ok and b.ok
    assert dst.volume_ul > 90.0
    assert pip.eject()["ok"]


def test_aliquot_fresh_tips_clean():
    r = aliquot_protocol(n_dest=3, reuse_tip=False, use_mujoco=False)
    assert r["ok"], r
    assert all(v > 90.0 for v in r["dest_volumes_ul"].values())


def test_aliquot_reuse_detects_contamination():
    r = aliquot_protocol(n_dest=3, reuse_tip=True, use_mujoco=False)
    assert r["ok"], r
    assert any(v["event"] == "tip_reuse_contamination" for v in r["violations"])


def test_serial_dilution_clean():
    r = serial_dilution(n_steps=3, use_mujoco=False)
    assert r["ok"], r
    assert r["volumes_ul"]["D3"] > 0.0


def test_calibration_stub_loads():
    data = load_calibration()
    assert data.get("schema", "").startswith("biospatial.pipette")
    assert "p200" in data["pipettes"]


def test_prewet_cycles_same_well():
    pip = ElectricPipette(use_mujoco=False)
    pip.try_attach_tip(depth_m=0.005)
    pip.set_volume(50.0)
    well = WellState("A1", volume_ul=300.0, contents_id="buffer")
    before = well.volume_ul
    out = prewet(pip, well, cycles=2)
    assert out["ok"]
    # Net liquid should stay in the well (aspirate+dispense same well).
    assert abs(well.volume_ul - before) < 5.0
