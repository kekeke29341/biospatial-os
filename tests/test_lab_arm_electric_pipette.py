"""Wetlab arm cell with electric_pipette=True (MuJoCo / WSL)."""
from __future__ import annotations

import pytest

mujoco = pytest.importorskip("mujoco")


def test_electric_flag_compiles_and_has_tip_welds():
    from biospatial_os.sim_mujoco.lab_arm import LabArmSim

    sim = LabArmSim.create(electric_pipette=True)
    assert sim.electric_pipette
    assert sim.pipette_state is not None
    # Mechanism joints present
    assert sim._joint_qposadr("p200_plunger_slide") >= 0
    assert sim._joint_qposadr("p200_ejector_slide") >= 0
    # Tip bodies
    bid = mujoco.mj_name2id(sim.model, mujoco.mjtObj.mjOBJ_BODY, "tip_p200_0")
    assert bid >= 0
    # Tip weld exists and starts inactive
    found = False
    for i in range(sim.model.neq):
        en = mujoco.mj_id2name(sim.model, mujoco.mjtObj.mjOBJ_EQUALITY, i) or ""
        if en == "weld_tip_p200_0":
            found = True
            assert int(sim.data.eq_active[i]) == 0
    assert found


def test_default_create_stays_l0_no_tip_weld():
    from biospatial_os.sim_mujoco.lab_arm import LabArmSim

    sim = LabArmSim.create(electric_pipette=False)
    assert not sim.electric_pipette
    names = [
        mujoco.mj_id2name(sim.model, mujoco.mjtObj.mjOBJ_EQUALITY, i) or ""
        for i in range(sim.model.neq)
    ]
    assert not any(n.startswith("weld_tip_p200") for n in names)


def test_attach_and_eject_tip_p200():
    from biospatial_os.sim_mujoco.lab_arm import LabArmSim

    sim = LabArmSim.create(electric_pipette=True)
    out = sim.try_attach_tip_p200(0, depth_m=0.005)
    assert out["ok"] and out["seated"]
    # weld active
    for i in range(sim.model.neq):
        en = mujoco.mj_id2name(sim.model, mujoco.mjtObj.mjOBJ_EQUALITY, i) or ""
        if en == "weld_tip_p200_0":
            assert int(sim.data.eq_active[i]) == 1
    ej = sim.eject_tip_p200(0)
    assert ej["ok"]
    assert not sim.pipette_state.tip.attached


def test_plunger_qpos_moves():
    from biospatial_os.sim_mujoco.lab_arm import LabArmSim

    sim = LabArmSim.create(electric_pipette=True)
    assert sim.set_p200_plunger(1.0)
    adr = sim._joint_qposadr("p200_plunger_slide")
    assert float(sim.data.qpos[adr]) == pytest.approx(0.008, abs=1e-6)


def test_bad_attach_leaves_weld_off():
    from biospatial_os.sim_mujoco.lab_arm import LabArmSim

    sim = LabArmSim.create(electric_pipette=True)
    out = sim.try_attach_tip_p200(0, depth_m=0.001, lateral_m=0.003)
    assert not out["ok"]
    for i in range(sim.model.neq):
        en = mujoco.mj_id2name(sim.model, mujoco.mjtObj.mjOBJ_EQUALITY, i) or ""
        if en == "weld_tip_p200_0":
            assert int(sim.data.eq_active[i]) == 0


def test_wrong_tip_color_on_arm_rejected():
    from biospatial_os.sim_mujoco.lab_arm import LabArmSim

    sim = LabArmSim.create(electric_pipette=True)
    out = sim.try_attach_tip_p200(0, depth_m=0.005, tip_kind="blue")
    assert not out["ok"]
    assert "tip_mismatch" in (out.get("violations") or ())


def test_electric_transfer_on_arm_cell():
    from biospatial_os.labrules.pipette import Technique, WellState
    from biospatial_os.sim_mujoco.lab_arm import LabArmSim

    sim = LabArmSim.create(electric_pipette=True)
    assert sim.try_attach_tip_p200(0, depth_m=0.005)["ok"]
    assert sim.pipette_set_volume(100.0).ok
    src = WellState("A1", volume_ul=500.0, contents_id="buffer")
    dst = WellState("B1", volume_ul=0.0, capacity_ul=300.0, contents_id="empty")
    a = sim.pipette_aspirate(src, technique=Technique(immersion_m=0.003, prewet=True))
    d = sim.pipette_dispense(dst)
    assert a.ok and d.ok
    assert dst.volume_ul > 90.0
    assert sim.eject_tip_p200(0)["ok"]
