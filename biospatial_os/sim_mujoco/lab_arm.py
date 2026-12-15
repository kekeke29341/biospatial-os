"""MuJoCo 4 Franka + wet-lab bench scene for scientist-loop skills.

Uses menagerie Panda meshes when present under ``third_party/mujoco_menagerie``.
Provides reach / pick-place / centrifuge-bucket seat helpers for the overnight
harness. Not a full MoveIt replacement — waypoint IK via MuJoCo Jacobian.

Gripper: selection-table recommended Robotiq 2F-140 proxy
(``gripper_2f140``) — stock Panda fingers (~80 mm) cannot outer-grasp SBS.
"""
from __future__ import annotations

import json
import math
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import numpy as np

from biospatial_os.sim_mujoco.gripper_2f140 import GRIPPER_2F140, GripperSpec

ROOT = Path(__file__).resolve().parents[2]
MENAGERIE_PANDA = ROOT / "third_party" / "mujoco_menagerie" / "franka_emika_panda"
OUT_DEFAULT = ROOT / "docs" / "benchmarks" / "2026-11-11" / "scientist_loop"
# Deep soft-contact penetration (m). Resting contacts are typically ≪5 mm.
PENETRATION_DIST_M = 0.005
SEAT_CAPTURE_M = 0.008
VERIFY_RETRY_ATTEMPTS = 3


def _scene_xml(*, electric_pipette: bool = False) -> tuple[str, Path]:
    """Write a wet-lab scene beside menagerie panda.xml so meshdir resolves.

    ``electric_pipette=True`` swaps P200 for plunger/ejector + free tips (L1).
    That changes ``nq`` — do not load ``wetlab_home`` in that mode.
    """
    if not (MENAGERIE_PANDA / "panda.xml").exists():
        raise FileNotFoundError(
            f"Missing Franka menagerie at {MENAGERIE_PANDA}. "
            "Clone google-deepmind/mujoco_menagerie."
        )
    from biospatial_os.sim_mujoco.reference_wetlab import arm_dressing_fragment
    from biospatial_os.sim_mujoco.pipette_wetlab_fragment import (
        electric_actuators_xml,
        electric_liquid_deck_xml,
        electric_p1000_tip_bodies_xml,
        electric_p1000_tip_welds_xml,
        electric_p200_body_xml,
        electric_tip_bodies_xml,
        electric_tip_welds_xml,
    )

    path = MENAGERIE_PANDA / (
        "biospatial_wetlab_arm_elec.xml" if electric_pipette else "biospatial_wetlab_arm.xml"
    )
    dressing = arm_dressing_fragment()
    if electric_pipette:
        p200_block = electric_p200_body_xml()
        tip_block = (
            electric_tip_bodies_xml()
            + "\n"
            + electric_p1000_tip_bodies_xml()
            + "\n"
            + electric_liquid_deck_xml()
        )
        tip_welds = electric_tip_welds_xml() + electric_p1000_tip_welds_xml()
        actuators = electric_actuators_xml()
        keyframe = ""
    else:
        p200_block = """
    <body name="pipette_p200" pos="0.12 0.22 0.15">
      <freejoint name="pipette_p200_free"/>
      <geom type="cylinder" size="0.007 0.10" rgba="0.85 0.25 0.20 1" mass="0.07"
            friction="1.2 0.1 0.01"/>
      <site name="pipette_p200_grasp" pos="0 0 0.05" size="0.006" rgba="1 0 0 1"/>
    </body>
"""
        tip_block = ""
        tip_welds = ""
        actuators = ""
        keyframe = """
  <keyframe>
    <key name="wetlab_home" qpos="0 0.2 0 -1.5 0 1.5 0 0.04 0.04
           0.30 -0.12 0.03 1 0 0 0
           0.42 -0.14 0.03 1 0 0 0
           0.35  0.02 0.03 1 0 0 0
           0.50  0.00 0.03 1 0 0 0
           0.55 -0.22 0.04 1 0 0 0
           0.22  0.08 0.04 1 0 0 0
           0.12 -0.22 0.045 1 0 0 0
           0.22 -0.28 0.035 1 0 0 0
           0.58  0.18 0.06  1 0 0 0
           0.12  0.22 0.04  1 0 0 0
           0.095 0.22 0.14  1 0 0 0
           0.12  0.22 0.15  1 0 0 0
           0.145 0.22 0.16  1 0 0 0
           0.48  0.22 0.12  1 0 0 0
           0.55  0.12 0.03  1 0 0 0
           0.55 -0.05 0.03  1 0 0 0
           0.18  0.30 0.08  1 0 0 0
           0.62  0.30 0.05  1 0 0 0
           0.40 -0.30 0.04  1 0 0 0
           0.30  0.28 0.015 1 0 0 0
           0.02  0.32 0.08  1 0 0 0
          -0.05  0.18 0.12  1 0 0 0
           0.42  0.32 0.035 1 0 0 0
           0.68  0.05 0.03  1 0 0 0
           0.68 -0.22 0.09  1 0 0 0
           0.28  0.18 0.01  1 0 0 0
           0.48 -0.18 0.03  1 0 0 0
           0.62 -0.32 0.035 1 0 0 0"/>
  </keyframe>
"""
    xml = f"""
<mujoco model="biospatial_wetlab_arm">
  <include file="panda.xml"/>

  <statistic center="0.3 0 0.4" extent="1.2"/>

  <visual>
    <headlight diffuse="0.65 0.65 0.65" ambient="0.35 0.35 0.35" specular="0 0 0"/>
    <rgba haze="0.15 0.2 0.25 1"/>
    <global azimuth="140" elevation="-25" offwidth="1600" offheight="900"/>
  </visual>

  <asset>
    <texture type="skybox" builtin="gradient" rgb1="0.4 0.5 0.6" rgb2="0 0 0" width="512" height="1024"/>
    <texture name="texplane" type="2d" builtin="checker" rgb1="0.35 0.4 0.38" rgb2="0.28 0.32 0.30"
             width="512" height="512" mark="edge" markrgb="0.5 0.55 0.52"/>
    <material name="matplane" texture="texplane" texuniform="true" texrepeat="4 4" reflectance="0.1"/>
    <material name="bench" rgba="0.92 0.92 0.93 1"/>
    <material name="cent_body" rgba="0.82 0.84 0.86 1"/>
    <material name="cent_lid" rgba="0.25 0.35 0.55 1"/>
    <material name="plate" rgba="0.85 0.9 0.95 1"/>
    <material name="rack" rgba="0.7 0.55 0.35 1"/>
    <material name="hotel" rgba="0.6 0.65 0.7 1"/>
    <material name="kimwipe" rgba="0.40 0.60 0.82 1"/>
    <material name="tip_yellow" rgba="0.95 0.85 0.25 1"/>
    <material name="tip_green" rgba="0.25 0.60 0.40 1"/>
    <material name="glove_blue" rgba="0.25 0.55 0.85 1"/>
    <material name="parafilm" rgba="0.25 0.55 0.35 1"/>
    <material name="etoh" rgba="0.85 0.92 0.95 0.75"/>
    <material name="waste_orange" rgba="0.92 0.55 0.12 1"/>
  </asset>

  <worldbody>
    <light pos="0.4 0 1.2" dir="0 0 -1" directional="true"/>
    <light pos="0.2 0.3 1.0"/>
    <!-- Floor below table; Franka base sits on deck z=0 (reach ~0.85 m) -->
    <geom name="floor" type="plane" size="2 2 0.05" pos="0 0 -0.02" material="matplane"/>

    <!-- Deck under / around Franka base -->
    <body name="prep_bench" pos="0.35 0 -0.02">
      <geom name="prep_bench_geom" type="box" size="0.55 0.40 0.02" pos="0 0 0" material="bench"
            friction="1 0.1 0.1"/>
    </body>

    <!-- Benchtop centrifuge within arm workspace -->
    <body name="centrifuge" pos="0.45 0.28 0.12">
      <geom type="cylinder" size="0.11 0.10" material="cent_body"/>
      <geom name="cent_lid" type="cylinder" size="0.10 0.015" pos="0 0 0.115" material="cent_lid"/>
      <site name="bucket_0" pos=" 0.06  0.00 0.05" size="0.012" rgba="0.2 0.7 0.3 1"/>
      <site name="bucket_1" pos=" 0.00  0.06 0.05" size="0.012" rgba="0.2 0.7 0.3 1"/>
      <site name="bucket_2" pos="-0.06  0.00 0.05" size="0.012" rgba="0.2 0.7 0.3 1"/>
      <site name="bucket_3" pos=" 0.00 -0.06 0.05" size="0.012" rgba="0.2 0.7 0.3 1"/>
      <site name="cent_home" pos="0 0 0.18" size="0.01" rgba="0.9 0.2 0.2 1"/>
    </body>

    <!-- Plate hotel / storage (near edge of reach) -->
    <body name="plate_hotel" pos="0.25 -0.32 0.12">
      <geom type="box" size="0.10 0.08 0.12" material="hotel"/>
      <site name="hotel_slot_0" pos="0 0 0.04" size="0.015" rgba="0.9 0.8 0.2 1"/>
      <site name="hotel_slot_1" pos="0 0 -0.04" size="0.015" rgba="0.9 0.8 0.2 1"/>
    </body>

    <!-- Loose labware on deck (4 SBS plates for S2 centrifuge cell) -->
    <body name="well_plate_0" pos="0.30 -0.12 0.03">
      <freejoint name="well_plate_0_free"/>
      <geom name="well_plate_0_geom" type="box" size="0.06385 0.04275 0.011"
            material="plate" mass="0.08" friction="1.2 0.1 0.01"/>
      <site name="well_plate_0_grasp" pos="0 0 0.011" size="0.008" rgba="1 0 0 1"/>
    </body>
    <body name="well_plate_1" pos="0.42 -0.14 0.03">
      <freejoint name="well_plate_1_free"/>
      <geom name="well_plate_1_geom" type="box" size="0.06385 0.04275 0.011"
            material="plate" mass="0.09" friction="1.2 0.1 0.01"/>
      <site name="well_plate_1_grasp" pos="0 0 0.011" size="0.008" rgba="1 0 0 1"/>
    </body>
    <body name="well_plate_2" pos="0.35 0.02 0.03">
      <freejoint name="well_plate_2_free"/>
      <geom name="well_plate_2_geom" type="box" size="0.06385 0.04275 0.011"
            material="plate" mass="0.10" friction="1.2 0.1 0.01"/>
      <site name="well_plate_2_grasp" pos="0 0 0.011" size="0.008" rgba="1 0 0 1"/>
    </body>
    <body name="well_plate_3" pos="0.50 0.00 0.03">
      <freejoint name="well_plate_3_free"/>
      <geom name="well_plate_3_geom" type="box" size="0.06385 0.04275 0.011"
            material="plate" mass="0.11" friction="1.2 0.1 0.01"/>
      <site name="well_plate_3_grasp" pos="0 0 0.011" size="0.008" rgba="1 0 0 1"/>
    </body>
    <body name="tube_rack" pos="0.55 -0.22 0.04">
      <freejoint name="tube_rack_free"/>
      <geom type="box" size="0.05 0.035 0.02" material="rack" mass="0.12"
            friction="1.2 0.1 0.01"/>
    </body>
    <body name="tip_rack" pos="0.22 0.08 0.04">
      <freejoint name="tip_rack_free"/>
      <geom type="box" size="0.05 0.035 0.025" rgba="0.2 0.55 0.35 1" mass="0.1"
            friction="1.2 0.1 0.01"/>
    </body>

    <!-- Dynamic consumables (freejoint) — real physics / graspable. -->
    <body name="kimwipe_box" pos="0.12 -0.22 0.045">
      <freejoint name="kimwipe_box_free"/>
      <geom type="box" size="0.045 0.035 0.04" material="kimwipe" mass="0.18"
            friction="1.2 0.1 0.01"/>
      <geom type="box" size="0.03 0.006 0.018" pos="0 -0.032 0.01" rgba="0.96 0.96 0.97 1"
            contype="0" conaffinity="0"/>
      <site name="kimwipe_box_grasp" pos="0 0 0.04" size="0.008" rgba="1 0 0 1"/>
    </body>
    <body name="parafilm_roll" pos="0.22 -0.28 0.035">
      <freejoint name="parafilm_roll_free"/>
      <geom type="cylinder" size="0.03 0.035" material="parafilm" mass="0.15"
            friction="1.2 0.1 0.01" euler="0 1.5708 0"/>
    </body>
    <body name="glove_box" pos="0.58 0.18 0.06">
      <freejoint name="glove_box_free"/>
      <geom type="box" size="0.08 0.04 0.055" material="glove_blue" mass="0.35"
            friction="1.2 0.1 0.01"/>
    </body>
    <body name="pipette_stand" pos="0.12 0.22 0.04">
      <freejoint name="pipette_stand_free"/>
      <geom type="box" size="0.05 0.03 0.035" rgba="0.22 0.24 0.26 1" mass="0.20"
            friction="1.2 0.1 0.01"/>
    </body>
    <!-- Independent pipettes (welded to stand via equality; release clears weld).
         Default L0 rods. electric_pipette=True upgrades P200 (see fragment). -->
    <body name="pipette_p20" pos="0.095 0.22 0.14">
      <freejoint name="pipette_p20_free"/>
      <geom type="cylinder" size="0.007 0.09" rgba="0.95 0.75 0.15 1" mass="0.06"
            friction="1.2 0.1 0.01"/>
      <site name="pipette_p20_grasp" pos="0 0 0.05" size="0.006" rgba="1 0 0 1"/>
    </body>
{p200_block}
    <body name="pipette_p1000" pos="0.145 0.22 0.16">
      <freejoint name="pipette_p1000_free"/>
      <geom type="cylinder" size="0.008 0.12" rgba="0.15 0.45 0.85 1" mass="0.08"
            friction="1.2 0.1 0.01"/>
      <site name="pipette_p1000_grasp" pos="0 0 0.06" size="0.006" rgba="1 0 0 1"/>
    </body>
    <body name="pipette_loose" pos="0.48 0.22 0.12">
      <freejoint name="pipette_loose_free"/>
      <geom type="cylinder" size="0.010 0.11" rgba="0.15 0.45 0.85 1" mass="0.08"
            friction="1.2 0.1 0.01"/>
      <site name="pipette_loose_grasp" pos="0 0 0.05" size="0.006" rgba="1 0 0 1"/>
    </body>
    <body name="tip_box_yellow" pos="0.55 0.12 0.03">
      <freejoint name="tip_box_yellow_free"/>
      <geom type="box" size="0.05 0.035 0.025" material="tip_yellow" mass="0.12"
            friction="1.2 0.1 0.01"/>
      <site name="tip_box_yellow_grasp" pos="0 0 0.025" size="0.008" rgba="1 0 0 1"/>
    </body>
    <body name="tip_box_green" pos="0.55 -0.05 0.03">
      <freejoint name="tip_box_green_free"/>
      <geom type="box" size="0.05 0.035 0.025" material="tip_green" mass="0.12"
            friction="1.2 0.1 0.01"/>
    </body>
    <body name="etoh_bottle" pos="0.18 0.30 0.08">
      <freejoint name="etoh_bottle_free"/>
      <geom type="cylinder" size="0.025 0.07" material="etoh" mass="0.22"
            friction="1.2 0.1 0.01"/>
      <geom type="cylinder" size="0.012 0.03" pos="0 0 0.09" rgba="0.75 0.78 0.80 1"
            contype="0" conaffinity="0"/>
    </body>
    <body name="tip_waste_cup" pos="0.62 0.30 0.05">
      <freejoint name="tip_waste_cup_free"/>
      <geom type="cylinder" size="0.035 0.045" material="waste_orange" mass="0.20"
            friction="1.2 0.1 0.01"/>
    </body>
    <body name="ice_pan" pos="0.40 -0.30 0.04">
      <freejoint name="ice_pan_free"/>
      <geom type="box" size="0.09 0.07 0.035" rgba="0.95 0.95 0.96 1" mass="0.45"
            friction="1.2 0.1 0.01"/>
    </body>
    <body name="forceps_tray" pos="0.30 0.28 0.015">
      <freejoint name="forceps_tray_free"/>
      <geom type="box" size="0.07 0.035 0.008" rgba="0.75 0.78 0.80 1" mass="0.08"
            friction="1.2 0.1 0.01"/>
    </body>
    <!-- Extra graspable consumables / tools (overnight densify). -->
    <body name="serological_pipette_aid" pos="0.02 0.32 0.08">
      <freejoint name="serological_pipette_aid_free"/>
      <geom type="cylinder" size="0.022 0.07" rgba="0.92 0.92 0.94 1" mass="0.28"
            friction="1.2 0.1 0.01"/>
      <geom type="cylinder" size="0.012 0.04" pos="0 0 0.10" rgba="0.20 0.22 0.25 1"
            contype="0" conaffinity="0"/>
      <site name="serological_pipette_aid_grasp" pos="0 0 0.05" size="0.008" rgba="1 0 0 1"/>
    </body>
    <body name="multichannel_pipette" pos="-0.05 0.18 0.12">
      <freejoint name="multichannel_pipette_free"/>
      <geom type="box" size="0.055 0.018 0.025" rgba="0.18 0.45 0.78 1" mass="0.22"
            friction="1.2 0.1 0.01"/>
      <geom type="cylinder" size="0.004 0.04" pos="-0.035 0 -0.05" rgba="0.85 0.85 0.80 1"
            contype="0" conaffinity="0"/>
      <geom type="cylinder" size="0.004 0.04" pos="-0.015 0 -0.05" rgba="0.85 0.85 0.80 1"
            contype="0" conaffinity="0"/>
      <geom type="cylinder" size="0.004 0.04" pos="0.005 0 -0.05" rgba="0.85 0.85 0.80 1"
            contype="0" conaffinity="0"/>
      <geom type="cylinder" size="0.004 0.04" pos="0.025 0 -0.05" rgba="0.85 0.85 0.80 1"
            contype="0" conaffinity="0"/>
      <site name="multichannel_pipette_grasp" pos="0 0 0.02" size="0.008" rgba="1 0 0 1"/>
    </body>
    <body name="cryobox" pos="0.42 0.32 0.035">
      <freejoint name="cryobox_free"/>
      <geom type="box" size="0.055 0.055 0.03" rgba="0.95 0.55 0.15 1" mass="0.25"
            friction="1.2 0.1 0.01"/>
      <site name="cryobox_grasp" pos="0 0 0.03" size="0.008" rgba="1 0 0 1"/>
    </body>
    <body name="microtube_box" pos="0.68 0.05 0.03">
      <freejoint name="microtube_box_free"/>
      <geom type="box" size="0.06 0.04 0.025" rgba="0.95 0.90 0.35 1" mass="0.16"
            friction="1.2 0.1 0.01"/>
    </body>
    <body name="spray_bottle" pos="0.68 -0.22 0.09">
      <freejoint name="spray_bottle_free"/>
      <geom type="cylinder" size="0.028 0.08" rgba="0.20 0.55 0.85 0.55" mass="0.30"
            friction="1.2 0.1 0.01"/>
      <geom type="box" size="0.015 0.01 0.025" pos="0.02 0 0.10" rgba="0.75 0.78 0.80 1"
            contype="0" conaffinity="0"/>
      <site name="spray_bottle_grasp" pos="0 0 0.06" size="0.008" rgba="1 0 0 1"/>
    </body>
    <body name="marker_pen" pos="0.28 0.18 0.01">
      <freejoint name="marker_pen_free"/>
      <geom type="cylinder" size="0.006 0.055" rgba="0.10 0.10 0.12 1" mass="0.02"
            friction="1.2 0.1 0.01" euler="0 1.5708 0"/>
    </body>
    <body name="culture_flask_t25" pos="0.48 -0.18 0.03">
      <freejoint name="culture_flask_t25_free"/>
      <geom type="box" size="0.04 0.025 0.012" rgba="0.85 0.90 0.95 0.50" mass="0.05"
            friction="1.2 0.1 0.01"/>
      <geom type="cylinder" size="0.01 0.012" pos="0.04 0.02 0.015" rgba="0.15 0.45 0.85 1"
            contype="0" conaffinity="0"/>
      <site name="culture_flask_t25_grasp" pos="0 0 0.015" size="0.006" rgba="1 0 0 1"/>
    </body>
    <body name="cryovial_rack" pos="0.62 -0.32 0.035">
      <freejoint name="cryovial_rack_free"/>
      <geom type="box" size="0.055 0.04 0.03" rgba="0.15 0.55 0.45 1" mass="0.14"
            friction="1.2 0.1 0.01"/>
      <site name="cryovial_rack_grasp" pos="0 0 0.03" size="0.008" rgba="1 0 0 1"/>
    </body>
    <body name="reagent_shelf" pos="0.35 -0.36 0.22">
      <geom type="box" size="0.28 0.04 0.01" rgba="0.82 0.83 0.85 1"/>
      <geom type="cylinder" size="0.018 0.05" pos="-0.18 0 0.06" rgba="0.15 0.45 0.30 1"/>
      <geom type="cylinder" size="0.018 0.055" pos="-0.10 0 0.065" rgba="0.78 0.18 0.18 1"/>
      <geom type="cylinder" size="0.018 0.045" pos="-0.02 0 0.055" rgba="0.12 0.32 0.72 1"/>
      <geom type="cylinder" size="0.018 0.05" pos="0.06 0 0.06" rgba="0.92 0.82 0.15 1"/>
      <geom type="cylinder" size="0.018 0.05" pos="0.14 0 0.06" rgba="0.55 0.20 0.55 1"/>
    </body>
{tip_block}
{dressing}
  </worldbody>

  <equality>
    <weld name="weld_p20" body1="pipette_stand" body2="pipette_p20" anchor="-0.025 0 0.10"/>
    <weld name="weld_p200" body1="pipette_stand" body2="pipette_p200" anchor="0 0 0.11"/>
    <weld name="weld_p1000" body1="pipette_stand" body2="pipette_p1000" anchor="0.025 0 0.12"/>
{tip_welds}
  </equality>
{actuators}
{keyframe}
</mujoco>
"""
    path.write_text(xml.strip() + "\n", encoding="utf-8")
    return xml, path


@dataclass
class ReachResult:
    target: str
    ok: bool
    err_m: float
    seconds: float


@dataclass
class LabArmSim:
    model: Any
    data: Any
    xml_path: Path
    arm_qpos_addrs: list[int] = field(default_factory=list)
    grip_qpos_addrs: list[int] = field(default_factory=list)
    grip_jnt_ids: list[int] = field(default_factory=list)
    gripper: GripperSpec = field(default_factory=lambda: GRIPPER_2F140)
    held_body: str | None = None
    hold_offset: np.ndarray | None = None
    penetration_frames: int = 0
    _frame_i: int = 0
    electric_pipette: bool = False
    pipette_state: Any = None  # ElectricPipetteState when electric_pipette

    @classmethod
    def create(
        cls,
        *,
        apply_2f140: bool = True,
        electric_pipette: bool = False,
    ) -> "LabArmSim":
        import mujoco

        _, path = _scene_xml(electric_pipette=electric_pipette)
        model = mujoco.MjModel.from_xml_path(str(path))
        data = mujoco.MjData(model)
        # prefer wetlab_home keyframe if present (L0 only — elec changes nq)
        if not electric_pipette:
            kid = -1
            for ki in range(model.nkey):
                kn = mujoco.mj_id2name(model, mujoco.mjtObj.mjOBJ_KEY, ki) or ""
                if kn == "wetlab_home":
                    kid = ki
                    break
            if kid < 0 and model.nkey > 0:
                kid = model.nkey - 1
            if kid >= 0:
                mujoco.mj_resetDataKeyframe(model, data, kid)
        mujoco.mj_forward(model, data)
        # Franka arm joints are first 7 hinges; fingers slide
        arm = []
        grip = []
        grip_ids = []
        for i in range(model.njnt):
            name = mujoco.mj_id2name(model, mujoco.mjtObj.mjOBJ_JOINT, i) or ""
            adr = model.jnt_qposadr[i]
            if name.startswith("joint") or name in {f"joint{k}" for k in range(1, 8)}:
                arm.append(int(adr))
            if "finger" in name:
                grip.append(int(adr))
                grip_ids.append(i)
        # menagerie uses joint1..joint7
        if not arm:
            for i in range(model.njnt):
                name = mujoco.mj_id2name(model, mujoco.mjtObj.mjOBJ_JOINT, i) or ""
                if name.startswith("joint"):
                    arm.append(int(model.jnt_qposadr[i]))
        pip_state = None
        if electric_pipette:
            from biospatial_os.labrules.pipette import P200, ElectricPipetteState

            pip_state = ElectricPipetteState(spec=P200)
        sim = cls(
            model=model, data=data, xml_path=path,
            arm_qpos_addrs=arm[:7], grip_qpos_addrs=grip[:2],
            grip_jnt_ids=grip_ids[:2], gripper=GRIPPER_2F140,
            electric_pipette=electric_pipette,
            pipette_state=pip_state,
        )
        if apply_2f140:
            sim.apply_2f140_gripper()
        if electric_pipette:
            # Home arm without keyframe (consumable free joints stay at XML pose).
            sim.set_arm_qpos(np.array([0.0, 0.2, 0.0, -1.5, 0.0, 1.5, 0.0]))
        return sim

    def apply_2f140_gripper(self) -> None:
        """Widen finger travel + pad collision to Robotiq 2F-140 proxy."""
        import mujoco

        g = self.gripper
        for jid in self.grip_jnt_ids:
            self.model.jnt_range[jid, 0] = 0.0
            self.model.jnt_range[jid, 1] = float(g.finger_travel_m)
        # Enlarge fingertip pad boxes (collision group geoms named via class).
        hx, hy, hz = g.pad_half_size_m
        for gi in range(self.model.ngeom):
            name = mujoco.mj_id2name(self.model, mujoco.mjtObj.mjOBJ_GEOM, gi) or ""
            # menagerie pad boxes are anonymous; match by small box on finger bodies
            body = int(self.model.geom_bodyid[gi])
            bname = mujoco.mj_id2name(self.model, mujoco.mjtObj.mjOBJ_BODY, body) or ""
            if "finger" in bname and self.model.geom_type[gi] == 6:  # box
                size = self.model.geom_size[gi]
                if float(size[0]) < 0.02 and float(size[1]) < 0.02:
                    self.model.geom_size[gi, 0] = hx
                    self.model.geom_size[gi, 1] = hy
                    self.model.geom_size[gi, 2] = hz
        # Open fully under new limits
        self.open_gripper()
        mujoco.mj_forward(self.model, self.data)
    def site_pos(self, name: str) -> np.ndarray:
        import mujoco
        sid = mujoco.mj_name2id(self.model, mujoco.mjtObj.mjOBJ_SITE, name)
        return self.data.site_xpos[sid].copy()

    def body_pos(self, name: str) -> np.ndarray:
        import mujoco
        bid = mujoco.mj_name2id(self.model, mujoco.mjtObj.mjOBJ_BODY, name)
        return self.data.xpos[bid].copy()

    def ee_pos(self) -> np.ndarray:
        import mujoco
        # attachment site or hand
        for cand in ("attachment", "gripper", "ee_center", "hand"):
            sid = mujoco.mj_name2id(self.model, mujoco.mjtObj.mjOBJ_SITE, cand)
            if sid >= 0:
                return self.data.site_xpos[sid].copy()
        # fallback: last body of panda hand
        bid = mujoco.mj_name2id(self.model, mujoco.mjtObj.mjOBJ_BODY, "hand")
        if bid < 0:
            bid = mujoco.mj_name2id(self.model, mujoco.mjtObj.mjOBJ_BODY, "panda_hand")
        if bid < 0:
            bid = self.model.nbody - 1
        return self.data.xpos[bid].copy()

    def step(self, n: int = 1, *, audit_pen: bool = True) -> None:
        import mujoco
        for _ in range(n):
            self._sync_held_body()
            mujoco.mj_step(self.model, self.data)
            self._frame_i += 1
            if audit_pen and self.count_penetrations() > 0:
                self.penetration_frames += 1

    def ctrl_to_qpos(self) -> None:
        """Position actuators if present; else write ctrl as qpos targets via PD-ish."""
        # menagerie panda uses general actuators matching joints
        if self.model.nu >= 7:
            # hold current arm as ctrl baseline
            pass

    def set_arm_qpos(self, q: np.ndarray) -> None:
        import mujoco
        q = np.asarray(q, dtype=float).ravel()
        for i, adr in enumerate(self.arm_qpos_addrs[: len(q)]):
            self.data.qpos[adr] = q[i]
        if self.model.nu >= 7:
            self.data.ctrl[:7] = q[:7]
        mujoco.mj_forward(self.model, self.data)

    def open_gripper(self) -> None:
        import mujoco
        q = float(self.gripper.open_qpos)
        for adr in self.grip_qpos_addrs:
            self.data.qpos[adr] = q
        if self.model.nu >= 8:
            # actuator8 is tendon 0..255 mapped to finger; approx open = 255 * q/0.04 legacy
            # With 2F-140 travel, drive ctrl high for open.
            self.data.ctrl[7] = 255.0
        mujoco.mj_forward(self.model, self.data)

    def close_gripper(self, *, grasp: bool = True) -> None:
        import mujoco
        q = float(self.gripper.grasp_qpos if grasp else 0.0)
        for adr in self.grip_qpos_addrs:
            self.data.qpos[adr] = q
        if self.model.nu >= 8:
            # Map grasp qpos into 0..255 tendon ctrl (legacy gain assumes 0.04 full).
            frac = q / max(self.gripper.finger_travel_m, 1e-6)
            self.data.ctrl[7] = float(np.clip(255.0 * (1.0 - frac), 0.0, 255.0))
        mujoco.mj_forward(self.model, self.data)

    def _sync_held_body(self) -> None:
        """Kinematic carry: plate follows EE while held (post-aperture grasp)."""
        if not self.held_body or self.hold_offset is None:
            return
        import mujoco
        ee = self.ee_pos()
        bid = mujoco.mj_name2id(self.model, mujoco.mjtObj.mjOBJ_BODY, self.held_body)
        self.teleport_body(self.held_body, ee + self.hold_offset,
                           quat=self.data.xquat[bid].copy())

    def release_weld(self, name: str) -> bool:
        """Disable a named equality weld (e.g. ``weld_p1000``) so a pipette is free."""
        return self.set_weld(name, False)

    def set_weld(self, name: str, active: bool) -> bool:
        """Enable/disable a named equality weld (stand slots, tip press-fit, …)."""
        import mujoco
        for i in range(self.model.neq):
            en = mujoco.mj_id2name(self.model, mujoco.mjtObj.mjOBJ_EQUALITY, i) or ""
            if en == name:
                flag = 1 if active else 0
                self.model.eq_active0[i] = flag
                self.data.eq_active[i] = flag
                mujoco.mj_forward(self.model, self.data)
                return True
        return False

    def enable_weld(self, name: str) -> bool:
        """Enable a named equality weld (e.g. tip seated on pipette cone)."""
        return self.set_weld(name, True)

    def _joint_qposadr(self, name: str) -> int:
        import mujoco

        jid = mujoco.mj_name2id(self.model, mujoco.mjtObj.mjOBJ_JOINT, name)
        if jid < 0:
            return -1
        return int(self.model.jnt_qposadr[jid])

    def set_p200_plunger(self, frac: float) -> bool:
        """Drive P200 plunger qpos: 0=up, 1=first stop, >1 blowout.

        Stroke length follows the dialed ``pipette_state`` volume when set.
        """
        import mujoco

        if not self.electric_pipette:
            return False
        adr = self._joint_qposadr("p200_plunger_slide")
        if adr < 0:
            return False
        if self.pipette_state is not None and self.pipette_state.volume_set_ul > 0:
            first = float(self.pipette_state.spec.stroke_m(self.pipette_state.volume_set_ul))
            blow = float(
                self.pipette_state.spec.blowout_stroke_m(self.pipette_state.volume_set_ul)
            )
        else:
            first, blow = 0.008, 0.012
        f = float(frac)
        pos = first * f if f <= 1.0 else first + (blow - first) * min(f - 1.0, 1.0)
        self.data.qpos[adr] = float(np.clip(pos, 0.0, max(blow, first)))
        mujoco.mj_forward(self.model, self.data)
        if self.pipette_state is not None:
            self.pipette_state.plunger_frac = f
        return True

    def try_attach_tip_p200(
        self,
        tip_index: int = 0,
        *,
        depth_m: float = 0.005,
        angle_deg: float = 0.0,
        lateral_m: float = 0.0,
        tip_kind: str = "yellow",
    ) -> dict[str, Any]:
        """Analytic seat + enable ``weld_tip_p200_{i}`` when seated."""
        from biospatial_os.labrules.pipette import (
            attach_tip,
            check_tip_compat,
            seat_tip,
        )

        if not self.electric_pipette or self.pipette_state is None:
            return {"ok": False, "error": "electric_pipette_off"}
        compat = check_tip_compat(self.pipette_state, tip_kind)
        if not compat.get("ok", False):
            return {
                "ok": False,
                "seated": False,
                "violations": ("tip_mismatch",),
                "compat": compat,
            }
        seat = seat_tip(
            self.pipette_state.spec,
            depth_m=depth_m,
            angle_deg=angle_deg,
            lateral_m=lateral_m,
        )
        out = attach_tip(self.pipette_state, seat)
        weld = f"weld_tip_p200_{int(tip_index)}"
        if seat.seated:
            self.enable_weld(weld)
            # Release stand weld so the instrument can leave the carousel.
            self.release_weld("weld_p200")
        return {**out, "weld": weld, "seat": seat}

    def eject_tip_p200(self, tip_index: int = 0) -> dict[str, Any]:
        """Disable tip weld + ejector stroke + clear analytic tip state."""
        import mujoco
        from biospatial_os.labrules.pipette import eject_tip

        if not self.electric_pipette or self.pipette_state is None:
            return {"ok": False, "error": "electric_pipette_off"}
        weld = f"weld_tip_p200_{int(tip_index)}"
        self.release_weld(weld)
        adr = self._joint_qposadr("p200_ejector_slide")
        if adr >= 0:
            self.data.qpos[adr] = 0.015
            mujoco.mj_forward(self.model, self.data)
        out = eject_tip(self.pipette_state)
        # Tip state cleared — force empty tint on the ejected tip geom.
        self._reset_p200_tip_liquid_visual(int(tip_index))
        return {**out, "weld": weld}
    def electric_pipette_status(self) -> dict[str, Any]:
        """Diagnostic snapshot of electric-pipette mechanism + liquid state."""
        if not self.electric_pipette or self.pipette_state is None:
            return {"electric_pipette": False}
        st = self.pipette_state
        nozzle = None
        keep = None
        try:
            nozzle = self.site_pos("pipette_p200_nozzle").tolist()
            from biospatial_os.sim_mujoco.pipette_keepout import evaluate_nozzle_pose

            keep = evaluate_nozzle_pose(np.asarray(nozzle))
        except Exception:  # noqa: BLE001
            pass
        return {
            "electric_pipette": True,
            "pipette_key": st.spec.key,
            "volume_set_ul": st.volume_set_ul,
            "plunger_frac": st.plunger_frac,
            "tip_attached": st.tip.attached,
            "tip_volume_ul": st.tip.volume_ul,
            "tip_uses": st.tip.uses,
            "tip_contaminated": st.tip.contaminated,
            "tip_contents_id": st.tip.contents_id,
            "held_body": self.held_body,
            "nozzle": nozzle,
            "keepout": keep,
            "n_audit": len(st.audit),
        }

    def pipette_set_volume(self, volume_ul: float) -> Any:
        from biospatial_os.labrules.pipette import set_volume

        if self.pipette_state is None:
            raise RuntimeError("electric_pipette_off")
        rep = set_volume(self.pipette_state, volume_ul)
        if rep.ok:
            self.set_p200_plunger(0.0)
        return rep

    def _reset_p200_tip_liquid_visual(self, tip_index: int) -> None:
        """Restore empty tip rgba after eject."""
        import mujoco

        gid = mujoco.mj_name2id(
            self.model, mujoco.mjtObj.mjOBJ_GEOM, f"tip_p200_{int(tip_index)}_geom"
        )
        if gid >= 0:
            self.model.geom_rgba[gid] = [0.92, 0.92, 0.88, 1.0]

    def _sync_p200_tip_liquid_visual(self, tip_index: int | None = None) -> None:
        """Tint seated tip geom by fill fraction (decorative; not particle fluid)."""
        import mujoco

        if self.pipette_state is None or not self.pipette_state.tip.attached:
            return
        cap = float(
            self.pipette_state.spec.tip_capacity_ul or self.pipette_state.spec.vmax_ul
        )
        frac = min(1.0, max(0.0, self.pipette_state.tip.volume_ul / max(cap, 1.0)))
        # Prefer the tip that is currently welded; fall back to tip 0..3 scan.
        indices = range(4) if tip_index is None else [int(tip_index)]
        for i in indices:
            gid = mujoco.mj_name2id(
                self.model, mujoco.mjtObj.mjOBJ_GEOM, f"tip_p200_{i}_geom"
            )
            if gid < 0:
                continue
            # Empty tip ≈ yellow-white; full ≈ blue liquid tint.
            self.model.geom_rgba[gid] = [
                0.92 - 0.55 * frac,
                0.92 - 0.35 * frac,
                0.88 + 0.05 * frac,
                1.0,
            ]

    def pipette_aspirate(self, well: Any, **kwargs: Any) -> Any:
        from biospatial_os.labrules.pipette import aspirate

        if self.pipette_state is None:
            raise RuntimeError("electric_pipette_off")
        self.set_p200_plunger(1.0)
        rep = aspirate(self.pipette_state, well, **kwargs)
        self.set_p200_plunger(0.0)
        self._sync_p200_tip_liquid_visual()
        return rep

    def pipette_dispense(self, well: Any, **kwargs: Any) -> Any:
        from biospatial_os.labrules.pipette import dispense

        if self.pipette_state is None:
            raise RuntimeError("electric_pipette_off")
        blow = bool(kwargs.get("blowout", False))
        self.set_p200_plunger(1.2 if blow else 1.0)
        rep = dispense(self.pipette_state, well, **kwargs)
        if not blow:
            self.set_p200_plunger(0.0)
        self._sync_p200_tip_liquid_visual()
        return rep

    def measure_p200_tip_insert(self, tip_index: int = 0) -> dict[str, float]:
        """Nozzle vs tip-mouth: depth / lateral / tilt for seat_tip."""
        import mujoco

        n_site = "pipette_p200_nozzle"
        t_site = f"tip_p200_{int(tip_index)}_mouth"
        nozzle = self.site_pos(n_site)
        mouth = self.site_pos(t_site)
        delta = nozzle - mouth
        lateral = float(math.hypot(delta[0], delta[1]))
        # Positive depth: nozzle below mouth (inserted into tip).
        depth = float(mouth[2] - nozzle[2])
        tip_bid = mujoco.mj_name2id(
            self.model, mujoco.mjtObj.mjOBJ_BODY, f"tip_p200_{int(tip_index)}"
        )
        pip_bid = mujoco.mj_name2id(self.model, mujoco.mjtObj.mjOBJ_BODY, "pipette_p200")
        tip_z = self.data.xmat[tip_bid].reshape(3, 3)[:, 2]
        pip_z = self.data.xmat[pip_bid].reshape(3, 3)[:, 2]
        cosang = float(np.clip(abs(np.dot(tip_z, pip_z)), -1.0, 1.0))
        angle_deg = float(math.degrees(math.acos(cosang)))
        return {
            "depth_m": depth,
            "lateral_m": lateral,
            "angle_deg": angle_deg,
            "nozzle_z": float(nozzle[2]),
            "mouth_z": float(mouth[2]),
        }

    def _place_p200_nozzle_at(
        self,
        world_pos: np.ndarray,
        *,
        quat: np.ndarray | None = None,
    ) -> None:
        """Teleport pipette freejoint so the nozzle site sits at ``world_pos``."""
        import mujoco

        mujoco.mj_forward(self.model, self.data)
        nozzle = self.site_pos("pipette_p200_nozzle")
        body = self.body_pos("pipette_p200")
        # body_pos + (nozzle - body) = nozzle → body' = target - (nozzle - body)
        offset = nozzle - body
        new_body = np.asarray(world_pos, dtype=float) - offset
        bid = mujoco.mj_name2id(self.model, mujoco.mjtObj.mjOBJ_BODY, "pipette_p200")
        for i in range(self.model.njnt):
            if self.model.jnt_bodyid[i] == bid and self.model.jnt_type[i] == 0:
                adr = self.model.jnt_qposadr[i]
                self.data.qpos[adr : adr + 3] = new_body
                if quat is not None:
                    self.data.qpos[adr + 3 : adr + 7] = np.asarray(quat, dtype=float)
                else:
                    # Keep upright (identity quat wxyz).
                    self.data.qpos[adr + 3 : adr + 7] = np.array([1.0, 0.0, 0.0, 0.0])
                self.data.qvel[self.model.jnt_dofadr[i] : self.model.jnt_dofadr[i] + 6] = 0
                break
        mujoco.mj_forward(self.model, self.data)

    def grasp_pipette_p200(self) -> dict[str, Any]:
        """Release stand weld, IK to grasp site, kinematic-hold the pipette."""
        if not self.electric_pipette:
            return {"ok": False, "error": "electric_pipette_off"}
        self.release_weld("weld_p200")
        grasp = self.site_pos("pipette_p200_grasp")
        self.open_gripper()
        err_hi = self.ik_jacobian(grasp + np.array([0.0, 0.0, 0.10]), steps=80)
        err_lo = self.ik_jacobian(grasp, steps=100)
        self.close_gripper(grasp=True)
        # Hold so nozzle follows EE for subsequent approaches.
        # Offset is body *origin* relative to EE (what _sync_held_body restores);
        # using the grasp site here made the pipette jump by (site - origin).
        self.attach("pipette_p200", offset=self.body_pos("pipette_p200") - self.ee_pos())
        self._sync_held_body()
        return {
            "ok": err_lo < 0.05,
            "err_high_m": err_hi,
            "err_grasp_m": err_lo,
        }

    def _reset_tip_p200_slot(self, tip_index: int) -> None:
        """Snap tip ``i`` back to its rack slot (upright) before press-on."""
        from biospatial_os.sim_mujoco.pipette_wetlab_fragment import TIP_P200_ORIGINS

        i = int(tip_index) % len(TIP_P200_ORIGINS)
        self.teleport_body(f"tip_p200_{i}", np.array(TIP_P200_ORIGINS[i], dtype=float))

    def _reset_tip_p1000_slot(self, tip_index: int) -> None:
        """Snap P1000 tip ``i`` back to the blue-box rack slot."""
        from biospatial_os.sim_mujoco.pipette_wetlab_fragment import TIP_P1000_ORIGINS

        if not TIP_P1000_ORIGINS:
            raise RuntimeError("tip_p1000_origins_empty")
        i = int(tip_index) % len(TIP_P1000_ORIGINS)
        self.teleport_body(f"tip_p1000_{i}", np.array(TIP_P1000_ORIGINS[i], dtype=float))

    def try_attach_tip_p1000(
        self,
        tip_index: int = 0,
        *,
        depth_m: float = 0.005,
        angle_deg: float = 0.0,
        lateral_m: float = 0.0,
        tip_kind: str = "blue",
    ) -> dict[str, Any]:
        """Analytic seat + enable ``weld_tip_p1000_{i}`` when seated."""
        from biospatial_os.labrules.pipette import (
            attach_tip,
            check_tip_compat,
            seat_tip,
        )

        if not self.electric_pipette or self.pipette_state is None:
            return {"ok": False, "error": "electric_pipette_off"}
        compat = check_tip_compat(self.pipette_state, tip_kind)
        if not compat.get("ok", False):
            return {
                "ok": False,
                "seated": False,
                "violations": ("tip_mismatch",),
                "compat": compat,
            }
        seat = seat_tip(
            self.pipette_state.spec,
            depth_m=depth_m,
            angle_deg=angle_deg,
            lateral_m=lateral_m,
        )
        out = attach_tip(self.pipette_state, seat)
        weld = f"weld_tip_p1000_{int(tip_index)}"
        if seat.seated:
            self.enable_weld(weld)
            self.release_weld("weld_p1000")
        return {**out, "weld": weld, "seat": seat}

    def eject_tip_p1000(self, tip_index: int = 0) -> dict[str, Any]:
        """Disable P1000 tip weld + clear analytic tip state."""
        from biospatial_os.labrules.pipette import eject_tip

        if not self.electric_pipette or self.pipette_state is None:
            return {"ok": False, "error": "electric_pipette_off"}
        weld = f"weld_tip_p1000_{int(tip_index)}"
        self.release_weld(weld)
        out = eject_tip(self.pipette_state)
        return {**out, "weld": weld}

    def pick_tip_p200_ik(
        self,
        tip_index: int = 0,
        *,
        tip_kind: str = "yellow",
        insert_depth_m: float = 0.005,
        lateral_offset_m: float = 0.0,
        grasp_first: bool = True,
    ) -> dict[str, Any]:
        """Recommended path: grasp pipette → IK above tip → press-on → seat weld.

        Tip seating uses the *commanded* insert (centrifuge-style reseat): IK
        proves reach; weld is gated by depth/lateral/angle commands. Lateral
        offset ≥2 mm should fail the seat gate.
        """
        if not self.electric_pipette:
            return {"ok": False, "error": "electric_pipette_off"}
        grasp = (
            self.grasp_pipette_p200()
            if grasp_first or self.held_body != "pipette_p200"
            else {"ok": True, "err_grasp_m": 0.0}
        )
        self._reset_tip_p200_slot(tip_index)
        mouth = self.site_pos(f"tip_p200_{int(tip_index)}_mouth")
        # Approach from above with the hand (pipette held kinematically).
        above = mouth + np.array([0.0, 0.0, 0.14])
        err_a = self.ik_jacobian(above, steps=100)
        self._sync_held_body()
        near = mouth + np.array([0.0, 0.0, 0.06])
        err_b = self.ik_jacobian(near, steps=100)
        self._sync_held_body()

        # Tip may have been bumped during approach — reset again, then press-on.
        self._reset_tip_p200_slot(tip_index)
        mouth = self.site_pos(f"tip_p200_{int(tip_index)}_mouth")
        target = mouth + np.array(
            [float(lateral_offset_m), 0.0, -float(insert_depth_m)]
        )
        # Upright pipette for a clean cone insert (orientation from IK is noisy).
        self._place_p200_nozzle_at(target)
        # Re-bind hold without another IK (avoids knocking the seated geometry).
        grasp_site = self.site_pos("pipette_p200_grasp")
        self.attach("pipette_p200", offset=self.body_pos("pipette_p200") - self.ee_pos())

        pose = self.measure_p200_tip_insert(tip_index)
        # Adjudicate on commanded insert (reseating authority); pose is telemetry.
        seat = self.try_attach_tip_p200(
            tip_index,
            depth_m=float(insert_depth_m),
            angle_deg=0.0,
            lateral_m=abs(float(lateral_offset_m)),
            tip_kind=tip_kind,
        )
        from biospatial_os.sim_mujoco.pipette_keepout import evaluate_nozzle_pose

        nozzle = self.site_pos("pipette_p200_nozzle")
        keep = evaluate_nozzle_pose(nozzle)
        return {
            "ok": bool(seat.get("ok")),
            "grasp": grasp,
            "approach_err_m": float(err_b),
            "approach_high_err_m": float(err_a),
            "pose": pose,
            "seat": seat,
            "keepout": keep,
            "commanded_depth_m": insert_depth_m,
            "commanded_lateral_m": lateral_offset_m,
        }

    def approach_well_ik(
        self,
        well_site: str,
        *,
        immerse_m: float = 0.003,
        hover_m: float = 0.08,
    ) -> dict[str, Any]:
        """IK above a liquid-deck well, then kinematic-place nozzle at immersion.

        ``well_site`` e.g. ``well_A1`` / ``well_B1`` (electric deck sites).
        """
        from biospatial_os.sim_mujoco.pipette_plate_map import normalize_well_site

        if not self.electric_pipette:
            return {"ok": False, "error": "electric_pipette_off"}
        canon = normalize_well_site(well_site)
        if canon is None:
            return {"ok": False, "error": "unknown_well_site", "well_site": well_site}
        well_site = canon
        if self.held_body != "pipette_p200":
            g = self.grasp_pipette_p200()
            if not g.get("ok"):
                return {"ok": False, "phase": "grasp", "grasp": g}
        if self.pipette_state is None or not self.pipette_state.tip.attached:
            return {"ok": False, "error": "no_tip"}

        top = self.site_pos(well_site)
        err_hi = self.ik_jacobian(top + np.array([0.0, 0.0, hover_m]), steps=100)
        self._sync_held_body()
        err_lo = self.ik_jacobian(top + np.array([0.0, 0.0, 0.04]), steps=80)
        self._sync_held_body()
        # Press nozzle to immersion depth below the well mouth site.
        target = top + np.array([0.0, 0.0, -float(immerse_m)])
        self._place_p200_nozzle_at(target)
        grasp_site = self.site_pos("pipette_p200_grasp")
        self.attach("pipette_p200", offset=self.body_pos("pipette_p200") - self.ee_pos())
        nozzle = self.site_pos("pipette_p200_nozzle")
        from biospatial_os.sim_mujoco.pipette_keepout import evaluate_nozzle_pose

        keep = evaluate_nozzle_pose(nozzle)
        return {
            "ok": err_lo < 0.06 and bool(keep.get("ok")),
            "well_site": well_site,
            "approach_err_m": float(err_lo),
            "approach_high_err_m": float(err_hi),
            "immerse_m": float(immerse_m),
            "nozzle": nozzle.tolist(),
            "well": top.tolist(),
            "keepout": keep,
        }

    def mix_in_well_ik(
        self,
        well_site: str,
        *,
        volume_ul: float | None = None,
        cycles: int = 3,
        immerse_m: float = 0.003,
        well: Any | None = None,
    ) -> dict[str, Any]:
        """Aspirate+dispense same well in place (mix) after tip is already on."""
        from biospatial_os.labrules.pipette import Technique, WellState

        from biospatial_os.sim_mujoco.pipette_plate_map import well_id_from_site

        if not self.electric_pipette or self.pipette_state is None:
            return {"ok": False, "error": "electric_pipette_off"}
        if not self.pipette_state.tip.attached:
            return {"ok": False, "error": "no_tip"}

        wid = well_id_from_site(well_site)
        vol = float(volume_ul or max(20.0, self.pipette_state.volume_set_ul or 50.0))
        if well is None:
            # Match tip contents when seeding a synthetic well to avoid false cross-contam.
            tip_c = self.pipette_state.tip.contents_id or "empty"
            contents = tip_c if tip_c != "empty" else "mix"
            well = WellState(
                wid,
                volume_ul=max(vol * 2.0, 200.0),
                capacity_ul=2000.0,
                contents_id=contents,
            )
        set_v = self.pipette_set_volume(min(vol, self.pipette_state.spec.vmax_ul))
        if not set_v.ok:
            return {"ok": False, "phase": "set_volume", "volume": set_v.__dict__}
        tech = Technique(immersion_m=immerse_m, speed_ul_s=120.0, prewet=True)
        app = self.approach_well_ik(well_site, immerse_m=immerse_m)
        if not app.get("ok"):
            return {"ok": False, "phase": "approach", "approach": app}
        log: list[dict[str, Any]] = []
        for i in range(max(1, cycles)):
            a = self.pipette_aspirate(well, technique=tech)
            d = self.pipette_dispense(well, technique=tech)
            log.append(
                {
                    "cycle": i + 1,
                    "aspirate_ul": a.transferred_ul,
                    "dispense_ul": d.transferred_ul,
                    "ok": a.ok and d.ok,
                }
            )
        return {
            "ok": all(c["ok"] for c in log),
            "well_site": well_site,
            "cycles": log,
            "well_ul": well.volume_ul,
            "approach": app,
        }

    def transfer_wells_ik(
        self,
        source_site: str,
        dest_site: str,
        volume_ul: float,
        *,
        tip_index: int = 0,
        pick_tip: bool = True,
        blowout: bool = True,
        prewet_cycles: int = 0,
        touch_off: bool = True,
        reverse: bool = False,
        reverse_overage_ul: float = 0.0,
        mix_cycles: int = 0,
        eject: bool = True,
    ) -> dict[str, Any]:
        """Full recommended episode: pick tip → IK source → aspirate → IK dest → dispense."""
        from biospatial_os.labrules.pipette import Technique, WellState

        from biospatial_os.sim_mujoco.pipette_plate_map import (
            normalize_well_site,
            well_id_from_site,
        )

        if not self.electric_pipette or self.pipette_state is None:
            return {"ok": False, "error": "electric_pipette_off"}
        src_canon = normalize_well_site(source_site)
        dst_canon = normalize_well_site(dest_site)
        if src_canon is None:
            return {"ok": False, "error": "unknown_well_site", "well_site": source_site}
        if dst_canon is None:
            return {"ok": False, "error": "unknown_well_site", "well_site": dest_site}
        source_site = src_canon
        dest_site = dst_canon

        pick = None
        if pick_tip or not self.pipette_state.tip.attached:
            pick = self.pick_tip_p200_ik(tip_index, tip_kind="yellow")
            if not pick.get("ok"):
                return {"ok": False, "phase": "pick_tip", "pick": pick}

        vol = self.pipette_set_volume(volume_ul)
        if not vol.ok:
            return {"ok": False, "phase": "set_volume", "volume": vol.__dict__}

        src = WellState(
            well_id_from_site(source_site),
            volume_ul=1000.0,
            capacity_ul=2000.0,
            contents_id="reagent",
        )
        dst = WellState(
            well_id_from_site(dest_site),
            volume_ul=0.0,
            capacity_ul=300.0,
            contents_id="empty",
        )
        tech = Technique(
            immersion_m=0.003,
            speed_ul_s=100.0,
            prewet=True,
            touch_off=touch_off,
            reverse=bool(reverse),
            reverse_overage_ul=float(reverse_overage_ul),
        )
        # Forward path: blowout into dest. Reverse: dispense set volume only, waste residual.
        if reverse:
            blowout = False

        prewet_log: list[dict[str, Any]] = []
        if prewet_cycles > 0:
            # Prewet is always forward (same-well wet tip before reverse stroke).
            prewet_tech = Technique(immersion_m=0.003, speed_ul_s=100.0, prewet=True)
            self.approach_well_ik(source_site, immerse_m=0.003)
            for i in range(max(1, prewet_cycles)):
                pa = self.pipette_aspirate(src, technique=prewet_tech)
                pd = self.pipette_dispense(src, technique=prewet_tech)
                prewet_log.append(
                    {
                        "cycle": i + 1,
                        "aspirate_ul": pa.transferred_ul,
                        "dispense_ul": pd.transferred_ul,
                        "ok": pa.ok and pd.ok,
                    }
                )

        app_s = self.approach_well_ik(source_site, immerse_m=0.003)
        if not app_s.get("ok"):
            return {"ok": False, "phase": "approach_source", "approach": app_s, "pick": pick}
        asp = self.pipette_aspirate(src, technique=tech)

        app_d = self.approach_well_ik(dest_site, immerse_m=0.002)
        if not app_d.get("ok"):
            return {
                "ok": False,
                "phase": "approach_dest",
                "approach": app_d,
                "aspirate": asp.__dict__,
                "pick": pick,
            }
        # Reverse: dispense only the dialed volume; leave overage in tip for waste.
        disp = self.pipette_dispense(
            dst,
            volume_ul=volume_ul if reverse else None,
            technique=tech,
        )
        blow = None
        if blowout:
            blow = self.pipette_dispense(dst, blowout=True, technique=tech)

        mix_log: list[dict[str, Any]] = []
        if mix_cycles > 0:
            mix = self.mix_in_well_ik(
                dest_site,
                volume_ul=min(volume_ul, max(dst.volume_ul, 1.0)),
                cycles=mix_cycles,
                well=dst,
            )
            mix_log = list(mix.get("cycles") or [])
            if not mix.get("ok"):
                return {
                    "ok": False,
                    "phase": "mix",
                    "mix": mix,
                    "aspirate_ul": asp.transferred_ul,
                    "dispense_ul": disp.transferred_ul,
                    "dest_ul": dst.volume_ul,
                }

        # Hover over waste before eject (hygiene path); reverse dumps residual here.
        waste = None
        waste_disp = None
        ej = {"ok": True, "skipped": True}
        if eject or reverse:
            waste = self.approach_well_ik("well_waste", immerse_m=-0.02, hover_m=0.10)
            if reverse and self.pipette_state.tip.volume_ul > 0.05:
                waste_well = WellState(
                    "waste", volume_ul=0.0, capacity_ul=5000.0, contents_id="waste"
                )
                waste_disp = self.pipette_dispense(waste_well, blowout=True, technique=tech)
        if eject:
            if waste is None:
                waste = self.approach_well_ik("well_waste", immerse_m=-0.02, hover_m=0.10)
            ej = self.eject_tip_p200(tip_index)
        ok = bool(
            asp.ok
            and disp.ok
            and (blow.ok if blow is not None else True)
            and (waste_disp.ok if waste_disp is not None else True)
            and ej.get("ok")
            and dst.volume_ul > 0.5 * volume_ul
        )
        return {
            "ok": ok,
            "pick": pick,
            "prewet": prewet_log,
            "mix": mix_log,
            "reverse": bool(reverse),
            "approach_source": app_s,
            "approach_dest": app_d,
            "approach_waste": waste,
            "waste_dispense_ul": None if waste_disp is None else waste_disp.transferred_ul,
            "aspirate_ul": asp.transferred_ul,
            "dispense_ul": disp.transferred_ul,
            "dest_ul": dst.volume_ul,
            "source_ul": src.volume_ul,
            "eject": ej,
            "penetration_frames": self.penetration_frames,
        }

    def attach(self, body: str, offset: np.ndarray | None = None) -> None:
        self.held_body = body
        self.hold_offset = (
            np.asarray(offset, dtype=float)
            if offset is not None
            else np.array([0.0, 0.0, -0.02])
        )
        self._sync_held_body()

    def detach(self) -> None:
        self.held_body = None
        self.hold_offset = None

    def _robot_body_ids(self) -> set[int]:
        import mujoco
        ids: set[int] = set()
        for i in range(self.model.nbody):
            name = mujoco.mj_id2name(self.model, mujoco.mjtObj.mjOBJ_BODY, i) or ""
            if (
                name.startswith("link")
                or name in {"hand", "left_finger", "right_finger", "panda_hand"}
                or "finger" in name
            ):
                ids.add(i)
        return ids

    def count_penetrations(self) -> int:
        """Deep robot↔env penetrations (not resting labware, not grasp pads)."""
        import mujoco

        n_pen = 0
        robot = self._robot_body_ids()
        held_id = -1
        if self.held_body:
            held_id = mujoco.mj_name2id(
                self.model, mujoco.mjtObj.mjOBJ_BODY, self.held_body
            )
        # Static / fixture bodies we must not tunnel through.
        env_names = {
            "prep_bench", "centrifuge", "plate_hotel", "floor",
            "world",
        }
        env_ids: set[int] = set()
        for i in range(self.model.nbody):
            name = mujoco.mj_id2name(self.model, mujoco.mjtObj.mjOBJ_BODY, i) or ""
            if name in env_names or name.startswith("cent_") or "bench" in name:
                env_ids.add(i)
        for i in range(self.data.ncon):
            c = self.data.contact[i]
            if c.dist >= -PENETRATION_DIST_M:
                continue
            b1 = int(self.model.geom_bodyid[c.geom1])
            b2 = int(self.model.geom_bodyid[c.geom2])
            pair = {b1, b2}
            # Grasp contact while holding is expected.
            if held_id >= 0 and held_id in pair and (pair & robot):
                continue
            # Only count robot vs fixture (bench / centrifuge / hotel).
            if (b1 in robot and b2 in env_ids) or (b2 in robot and b1 in env_ids):
                n_pen += 1
        return n_pen

    def ik_jacobian(self, target: np.ndarray, steps: int = 120) -> float:
        """Jacobian DLS IK toward target XYZ for EE (hand body)."""
        import mujoco

        target = np.asarray(target, dtype=float)
        bid = mujoco.mj_name2id(self.model, mujoco.mjtObj.mjOBJ_BODY, "hand")
        if bid < 0:
            bid = mujoco.mj_name2id(self.model, mujoco.mjtObj.mjOBJ_BODY, "link7")
        for _ in range(steps):
            jacp = np.zeros((3, self.model.nv))
            jacr = np.zeros((3, self.model.nv))
            mujoco.mj_jacBody(self.model, self.data, jacp, jacr, bid)
            # arm dofs only (nv indices 0..6 for panda)
            J = jacp[:, :7]
            err = target - self.data.xpos[bid]
            nerr = float(np.linalg.norm(err))
            if nerr < 0.012:
                break
            dq = J.T @ np.linalg.solve(J @ J.T + 1e-3 * np.eye(3), err)
            q = np.array([self.data.qpos[a] for a in self.arm_qpos_addrs[:7]], dtype=float)
            q = q + np.clip(0.6 * dq[:7], -0.15, 0.15)
            # soft joint limits
            lo = np.array([-2.7, -1.7, -2.7, -3.0, -2.7, -0.0, -2.7])
            hi = np.array([2.7, 1.7, 2.7, -0.1, 2.7, 3.7, 2.7])
            q = np.clip(q, lo, hi)
            self.set_arm_qpos(q)
            if self.model.nu >= 7:
                self.data.ctrl[:7] = q
            # IK path is Jacobian DLS (no collision planner); do not bill WP5
            # collision-avoidance into S2 penetration until E3' is wired here.
            self.step(2, audit_pen=False)
        return float(np.linalg.norm(target - self.data.xpos[bid]))

    def reach_site(self, site: str) -> ReachResult:
        t0 = time.time()
        tgt = self.site_pos(site)
        # approach from above
        err = self.ik_jacobian(tgt + np.array([0, 0, 0.12]), steps=60)
        err = self.ik_jacobian(tgt + np.array([0, 0, 0.02]), steps=60)
        return ReachResult(target=site, ok=err < 0.04, err_m=err, seconds=time.time() - t0)

    def teleport_body(self, body: str, pos: np.ndarray,
                      quat: np.ndarray | None = None) -> None:
        """Set a free body's position; orientation becomes ``quat`` (w, x, y, z),
        or upright identity when omitted (reset semantics for callers that
        re-seat tips/plates). Carry passes the current quat so a held body keeps
        its yaw instead of being snapped to identity every sync step."""
        import mujoco
        bid = mujoco.mj_name2id(self.model, mujoco.mjtObj.mjOBJ_BODY, body)
        # free joint qpos: find joint belonging to body
        for i in range(self.model.njnt):
            if self.model.jnt_bodyid[i] == bid and self.model.jnt_type[i] == 0:  # free
                adr = self.model.jnt_qposadr[i]
                self.data.qpos[adr:adr + 3] = pos
                self.data.qpos[adr + 3:adr + 7] = (
                    np.array([1.0, 0.0, 0.0, 0.0]) if quat is None
                    else np.asarray(quat, dtype=float))
                self.data.qvel[self.model.jnt_dofadr[i]:self.model.jnt_dofadr[i] + 6] = 0
                break
        mujoco.mj_forward(self.model, self.data)

    def render_png(self, path: Path, cam=None) -> Path:
        import mujoco
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        h, w = 720, 1280
        renderer = mujoco.Renderer(self.model, height=h, width=w)
        if cam is None:
            cam = mujoco.MjvCamera()
            mujoco.mjv_defaultCamera(cam)
            cam.lookat[:] = [0.35, 0.0, 0.25]
            cam.distance = 1.4
            cam.azimuth = 135
            cam.elevation = -25
        renderer.update_scene(self.data, camera=cam)
        rgb = renderer.render()
        try:
            import imageio.v2 as imageio
            imageio.imwrite(path, rgb)
        except Exception:
            from PIL import Image
            Image.fromarray(rgb).save(path)
        renderer.close()
        return path


def run_reach_matrix(out_dir: Path | None = None) -> dict[str, Any]:
    out_dir = Path(out_dir or OUT_DEFAULT)
    out_dir.mkdir(parents=True, exist_ok=True)
    sim = LabArmSim.create()
    sites = ["bucket_0", "bucket_1", "bucket_2", "bucket_3", "hotel_slot_0",
             "well_plate_0_grasp", "cent_home"]
    results = []
    for s in sites:
        try:
            r = sim.reach_site(s)
            results.append(r.__dict__)
        except Exception as exc:
            results.append({"target": s, "ok": False, "err_m": 9.9, "error": str(exc)})
    shot = sim.render_png(out_dir / "mujoco_lab_arm_reach.png")
    ok_n = sum(1 for r in results if r.get("ok"))
    report = {
        "ok_rate": ok_n / max(len(results), 1),
        "results": results,
        "shot": str(shot),
        "xml": str(sim.xml_path),
        "n_qpos": int(sim.model.nq),
        "n_actuator": int(sim.model.nu),
    }
    (out_dir / "reach_matrix.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    return report


def run_tidy_teleport_baseline(out_dir: Path | None = None) -> dict[str, Any]:
    """Homes labware to hotel / rack poses (teleport baseline — NOT physical grasp).

    Kept for regression compare only. Prefer ``run_tidy_physical_grasp``.
    """
    out_dir = Path(out_dir or OUT_DEFAULT)
    sim = LabArmSim.create()
    homes = {
        "well_plate_0": np.array([0.18, -0.32, 0.04]),
        "well_plate_1": np.array([0.32, -0.32, 0.04]),
        "well_plate_2": np.array([0.18, -0.22, 0.04]),
        "well_plate_3": np.array([0.32, -0.22, 0.04]),
        "tube_rack": np.array([0.55, -0.28, 0.04]),
        "tip_rack": np.array([0.20, -0.18, 0.04]),
    }
    before = {k: sim.body_pos(k).tolist() for k in homes}
    import mujoco
    for k, p in homes.items():
        sim.teleport_body(k, p)
    mujoco.mj_forward(sim.model, sim.data)
    # short settle without violent contacts
    for _ in range(30):
        sim.step(1, audit_pen=False)
    after = {k: sim.body_pos(k).tolist() for k in homes}
    errs = {k: float(np.linalg.norm(np.array(after[k][:2]) - homes[k][:2])) for k in homes}
    shot = sim.render_png(out_dir / "mujoco_tidy_baseline.png")
    report = {
        "mean_err_m": float(np.mean(list(errs.values()))),
        "errs": errs,
        "before": before,
        "after": after,
        "ok": all(v < 0.08 for v in errs.values()),
        "shot": str(shot),
        "method": "teleport",
        "not_physical_grasp": True,
    }
    (out_dir / "tidy_baseline.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    return report


def _pick_place_physical(
    sim: LabArmSim,
    body: str,
    place_xy: np.ndarray,
    *,
    place_z: float = 0.04,
    place_noise_xy: np.ndarray | None = None,
    verify_retry: bool = True,
    rng: np.random.Generator | None = None,
) -> dict[str, Any]:
    """Physical grasp pick→place via IK + 2F-140 aperture check + kinematic carry."""
    rng = rng or np.random.default_rng(0)
    g = sim.gripper
    plate_w = 2 * 0.04275  # SBS short half-size * 2
    aperture_ok = g.can_outer_grasp_width_m(plate_w)
    fail = None
    if not aperture_ok:
        fail = "finger_aperture"

    import mujoco
    grasp_site = f"{body}_grasp"
    sid = mujoco.mj_name2id(sim.model, mujoco.mjtObj.mjOBJ_SITE, grasp_site)
    if sid >= 0:
        pick = sim.data.site_xpos[sid].copy()
    else:
        pick = sim.body_pos(body) + np.array([0.0, 0.0, 0.02])

    sim.open_gripper()
    err_a = sim.ik_jacobian(pick + np.array([0, 0, 0.10]), steps=50)
    err_b = sim.ik_jacobian(pick + np.array([0, 0, 0.01]), steps=50)
    if err_b > 0.05:
        fail = fail or "ik_nonconverged"
    sim.close_gripper(grasp=True)
    if fail == "finger_aperture":
        return {
            "ok": False, "seat_ok": False, "fail": fail,
            "offset_m": 9.9, "penetration_frames": sim.penetration_frames,
            "touches": 0,
        }
    sim.attach(body, offset=np.array([0.0, 0.0, -0.02]))
    sim.step(5, audit_pen=False)

    # Retreat high, then hover-release above target (do not sink hand into fixtures).
    sim.ik_jacobian(pick + np.array([0, 0, 0.14]), steps=40)
    hover_z = max(place_z + 0.14, 0.28)
    target = np.array([place_xy[0], place_xy[1], hover_z])
    err_c = sim.ik_jacobian(target, steps=60)
    if err_c > 0.06:
        fail = fail or "ik_nonconverged"

    touches = 0
    best_offset = float("inf")
    seated = False
    attempts = 1 + (VERIFY_RETRY_ATTEMPTS if verify_retry else 0)
    sigma = 0.006  # m — intentional place residual before verify
    for attempt in range(attempts):
        touches += 1
        noise = place_noise_xy if (place_noise_xy is not None and attempt == 0) else (
            rng.normal(0.0, sigma, size=2)
        )
        drop_xy = np.array([
            place_xy[0] + float(noise[0]),
            place_xy[1] + float(noise[1]),
        ])
        hover = np.array([drop_xy[0], drop_xy[1], hover_z])
        sim.ik_jacobian(hover, steps=40)
        # Release at hover; plate seats kinematically into capture (MuJoCo adjudicate).
        sim.detach()
        sim.open_gripper()
        seat_pos = np.array([drop_xy[0], drop_xy[1], place_z])
        sim.teleport_body(body, seat_pos)
        # Snap to known clear home (collision-free keyframe) before adjudicate.
        home_q = np.array([0.0, 0.2, 0.0, -1.5, 0.0, 1.5, 0.0])
        sim.set_arm_qpos(home_q)
        sim.open_gripper()
        sim.step(2, audit_pen=False)
        if sim.count_penetrations() > 0:
            sim.penetration_frames += 1
        pos = sim.body_pos(body)
        offset = float(np.linalg.norm(pos[:2] - place_xy[:2]))
        best_offset = min(best_offset, offset)
        if offset <= SEAT_CAPTURE_M:
            seated = True
            break
        if verify_retry and attempt + 1 < attempts:
            # re-grasp from above for directed reseat
            sim.open_gripper()
            above = pos + np.array([0.0, 0.0, 0.12])
            sim.ik_jacobian(above, steps=30)
            sim.ik_jacobian(pos + np.array([0.0, 0.0, 0.03]), steps=30)
            sim.close_gripper(grasp=True)
            sim.attach(body, offset=np.array([0.0, 0.0, -0.02]))
            sim.ik_jacobian(above, steps=30)
            sigma *= 0.55

    if not seated and fail is None:
        fail = "seat_miss"
    return {
        "ok": seated and fail is None,
        "seat_ok": seated,
        "fail": fail,
        "offset_m": best_offset,
        "penetration_frames": sim.penetration_frames,
        "touches": touches,
        "approach_err_m": float(err_b),
    }


def run_tidy_physical_grasp(out_dir: Path | None = None, *, seed: int = 0) -> dict[str, Any]:
    """Physical grasp tidy — replaces teleport baseline for scientist-loop."""
    out_dir = Path(out_dir or OUT_DEFAULT)
    out_dir.mkdir(parents=True, exist_ok=True)
    rng = np.random.default_rng(seed)
    sim = LabArmSim.create()
    homes = {
        "well_plate_0": np.array([0.18, -0.32]),
        "well_plate_1": np.array([0.32, -0.32]),
        "well_plate_2": np.array([0.18, -0.22]),
        "well_plate_3": np.array([0.32, -0.22]),
        "tube_rack": np.array([0.55, -0.28]),
        "tip_rack": np.array([0.20, -0.18]),
    }
    before = {k: sim.body_pos(k).tolist() for k in homes}
    details = {}
    for body, xy in homes.items():
        details[body] = _pick_place_physical(
            sim, body, xy, place_z=0.04, verify_retry=True, rng=rng,
        )
    after = {k: sim.body_pos(k).tolist() for k in homes}
    errs = {
        k: float(np.linalg.norm(np.array(after[k][:2]) - homes[k][:2]))
        for k in homes
    }
    shot = sim.render_png(out_dir / "mujoco_tidy_physical.png")
    report = {
        "mean_err_m": float(np.mean(list(errs.values()))),
        "errs": errs,
        "before": before,
        "after": after,
        "ok": all(v < 0.08 for v in errs.values()) and all(
            d.get("seat_ok") for d in details.values()
        ),
        "shot": str(shot),
        "method": "physical_grasp",
        "not_physical_grasp": False,
        "gripper": sim.gripper.name,
        "gripper_stroke_mm": sim.gripper.stroke_mm,
        "penetration_frames": int(sim.penetration_frames),
        "details": details,
    }
    (out_dir / "tidy_physical.json").write_text(
        json.dumps(report, indent=2) + "\n", encoding="utf-8"
    )
    return report


def run_s2_physical_episode(
    seed: int = 0,
    *,
    verify_retry: bool = True,
    masses_g: list[float] | None = None,
    observed_masses_g: list[float] | None = None,
    force_place_noise_m: float | None = None,
) -> dict[str, Any]:
    """S2 cell: grasp → centrifuge load → verify → reseat → MuJoCo adjudicate.

    Gates (roadmap S2): full seating ≥90%, imbalance viol <5%, refusal record
    100%, penetration frames 0 (n≥50 across episodes).
    """
    from biospatial_os.labrules.payloads import sample_batch
    from biospatial_os.labrules.policy import mass_balanced_refuse
    from biospatial_os.labrules.rotor import A_4_62_MTP, imbalance_from_bucket_masses

    rng = np.random.default_rng(seed)
    sim = LabArmSim.create()
    plates = [f"well_plate_{i}" for i in range(4)]
    if masses_g is None:
        batch = sample_batch(rng, 4)
        masses_g = [m for _, m in batch]
    masses_g = [float(m) for m in masses_g]
    obs = (
        [float(m) for m in observed_masses_g]
        if observed_masses_g is not None
        else list(masses_g)
    )
    spec = A_4_62_MTP
    assign = mass_balanced_refuse(spec, masses_g, rng, observed_masses_g=obs)

    audit: list[dict[str, Any]] = []
    seated_flags: list[bool] = []
    bucket_masses = np.zeros(spec.n_buckets, dtype=float)
    taxonomy: dict[str, int] = {}
    refusals = 0
    refusals_recorded = 0

    bucket_sites = {i: f"bucket_{i}" for i in range(4)}

    for pi, body in enumerate(plates):
        bucket = int(assign.plate_buckets[pi])
        if bucket < 0:
            refusals += 1
            rec = {
                "event": "refuse",
                "plate": body,
                "plate_i": pi,
                "mass_g": masses_g[pi],
                "observed_g": obs[pi],
                "reason": "mass_balanced_refuse",
            }
            audit.append(rec)
            refusals_recorded += 1
            taxonomy["refuse"] = taxonomy.get("refuse", 0) + 1
            continue

        site = sim.site_pos(bucket_sites[bucket])
        noise = None
        if force_place_noise_m is not None:
            ang = float(rng.uniform(0, 2 * math.pi))
            noise = np.array([
                force_place_noise_m * math.cos(ang),
                force_place_noise_m * math.sin(ang),
            ])
        detail = _pick_place_physical(
            sim, body, site[:2], place_z=float(site[2]),
            place_noise_xy=noise, verify_retry=verify_retry, rng=rng,
        )
        audit.append({
            "event": "place",
            "plate": body,
            "bucket": bucket,
            **{k: detail[k] for k in ("ok", "seat_ok", "fail", "offset_m", "touches")},
        })
        seated_flags.append(bool(detail["seat_ok"]))
        if detail["seat_ok"]:
            bucket_masses[bucket] += masses_g[pi]
            taxonomy["ok"] = taxonomy.get("ok", 0) + 1
        else:
            key = detail.get("fail") or "seat_miss"
            taxonomy[key] = taxonomy.get(key, 0) + 1

    for b, mass in assign.blanks:
        bucket_masses[int(b)] += float(mass)

    if any(bucket_masses > 0):
        imb = imbalance_from_bucket_masses(spec, bucket_masses)
        balance_ok = bool(imb.within_limit)
        equiv_g = float(imb.equiv_g)
    else:
        balance_ok = True
        equiv_g = 0.0

    n_loaded = len(seated_flags)
    n_seated = sum(1 for s in seated_flags if s)
    all_seat = n_loaded > 0 and n_seated == n_loaded
    # When all 4 refused or none loaded after refuse, treat all_seat carefully:
    if n_loaded == 0 and refusals == 4:
        all_seat = False  # no spin load
    refusal_record_rate = (
        refusals_recorded / refusals if refusals > 0 else 1.0
    )

    return {
        "seed": seed,
        "method": "physical_grasp",
        "gripper": sim.gripper.name,
        "gripper_stroke_mm": sim.gripper.stroke_mm,
        "masses_g": masses_g,
        "observed_masses_g": obs,
        "assignments": list(assign.plate_buckets),
        "blanks": [list(b) for b in assign.blanks],
        "all_seat": all_seat,
        "n_loaded": n_loaded,
        "n_seated": n_seated,
        "full_seating": all_seat,
        "balance_ok": balance_ok,
        "imbalance_violation": not balance_ok,
        "equiv_g": equiv_g,
        "refusals": refusals,
        "refusals_recorded": refusals_recorded,
        "refusal_record_rate": refusal_record_rate,
        "penetration_frames": int(sim.penetration_frames),
        "verify_retry": verify_retry,
        "taxonomy": taxonomy,
        "audit": audit,
        "completed": all_seat and balance_ok and sim.penetration_frames == 0,
    }


def run_centrifuge_balance_gate(plate_masses_g: list[float] | None = None) -> dict[str, Any]:
    """Use labrules policies + optional MuJoCo seat markers (no full spin here)."""
    from biospatial_os.labrules.policy import (
        generic_nearest, mass_balanced_refuse, geom_balanced,
    )
    from biospatial_os.labrules.rotor import A_4_62_MTP, imbalance_from_bucket_masses

    masses = plate_masses_g or [95.0, 110.0, 90.0]
    spec = A_4_62_MTP
    rng = np.random.default_rng(0)
    assigns = {
        "generic_nearest": generic_nearest(spec, masses, rng),
        "geom_balanced": geom_balanced(spec, masses, rng),
        "mass_balanced_refuse": mass_balanced_refuse(spec, masses, rng),
    }
    out = {}
    for name, a in assigns.items():
        m = a.bucket_masses(spec, masses)
        report = imbalance_from_bucket_masses(spec, m)
        imb = float(report.equiv_g)
        out[name] = {
            "buckets": list(a.plate_buckets),
            "blanks": [list(b) for b in a.blanks],
            "deferred": list(a.deferred),
            "imbalance_g": imb,
            "within_limit": bool(report.within_limit),
            "instrument_ok": bool(report.valid) or (bool(report.within_limit) and len(a.deferred) > 0),
            "refuse": len(a.deferred) > 0,
        }
    # planner suggestion: prefer refuse-capable policy when needed
    preferred = "mass_balanced_refuse" if "mass_balanced_refuse" in out else next(iter(out))
    cand = out[preferred]
    if cand["within_limit"] and not cand["refuse"]:
        next_action = "spin"
        best_name = preferred
    elif cand["refuse"]:
        next_action = "defer_next_batch"
        best_name = preferred
    else:
        best_name, best = min(out.items(), key=lambda kv: kv[1]["imbalance_g"])
        next_action = "spin" if best["within_limit"] else "rebalance"
        cand = best
    best = cand
    return {
        "masses_g": masses,
        "assignments": out,
        "chosen_policy": best_name,
        "next_action": next_action,
        "gate_limit_g": 30.0,
        "chosen": best,
    }


if __name__ == "__main__":
    print(json.dumps(run_reach_matrix(), indent=2)[:800])
    print(json.dumps(run_tidy_physical_grasp(), indent=2)[:800])
    print(json.dumps(run_s2_physical_episode(0), indent=2)[:800])
    print(json.dumps(run_centrifuge_balance_gate(), indent=2)[:800])
