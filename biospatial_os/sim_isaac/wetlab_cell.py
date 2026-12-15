"""Isaac twin of the MuJoCo wet-lab arm cell (`sim_mujoco/lab_arm.py`).

The Franka base is at the world origin. Deck, centrifuge, hotel, plates,
racks, consumables, the pipette stand, P20/P200/P1000, loose tools, the
reagent shelf, four P200 tips, and the liquid-deck tubes use the MJCF body
positions. MuJoCo box `size` is a half-extent; Isaac cuboid `scale` is the
full edge.

Pipettes that MuJoCo welds to the stand are fixed here, so the weld is not
a PhysX contact. Freejoint bodies stay dynamic. Call only after
`sim_isaac.app.boot()`.

Still MuJoCo-only: the reference room, plunger and ejector slides, and
press-fit tip welds.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import numpy as np

from ..config import SIM, LabwareSpec
from ..labrules.pipette_geometry import ARM, ARM_DECK_TUBES, ARM_TIP_ORIGINS
from .world import (
    ARM_JOINT_NAMES,
    FINGER_JOINT_NAMES,
    FINGER_OPEN,
    IsaacWorld,
    _disable_sleep,
    _find_hand_prim,
    _load_franka,
)

# Arm qpos from the MuJoCo `wetlab_home` keyframe (joint1..joint7).
WETLAB_HOME = [0.0, 0.2, 0.0, -1.5, 0.0, 1.5, 0.0]
# Grasp site on the welded P200, matching pipette_p200_grasp.
GRASP_OFFSET = np.array([0.0, 0.0, 0.05])
PLATE_GRASP_Z = 0.011
CLEARANCE_M = 0.002
# prep_bench center (0.35, 0), full size (1.10, 0.80). Deck top is z = 0.
BENCH_CENTER_XY = np.array([0.35, 0.0])
BENCH_HALF_XY = np.array([0.55, 0.40])
# Filled by build_wetlab_cell. Authored MJCF centers vs the depenetrated spawn.
AUTHORED_CENTERS: dict[str, tuple[float, float, float]] = {}
RESOLVED_CENTERS: dict[str, tuple[float, float, float]] = {}


@dataclass(frozen=True)
class _Prop:
    name: str
    kind: str  # "box" | "cyl"
    center: tuple[float, float, float]
    size: tuple[float, ...]  # box half-extents, or (radius, half-height)
    color: tuple[float, float, float]
    mass: float
    dynamic: bool = True
    axis_x: bool = False


def _props() -> list[_Prop]:
    """One entry per MJCF body on the arm cell, plus electric tips and tubes."""
    plate = (0.85, 0.90, 0.95)
    rack = (0.70, 0.55, 0.35)
    rows: list[_Prop] = [
        _Prop("well_plate_0", "box", (0.30, -0.12, 0.03), (0.06385, 0.04275, 0.011), plate, 0.08),
        _Prop("well_plate_1", "box", (0.42, -0.14, 0.03), (0.06385, 0.04275, 0.011), plate, 0.09),
        _Prop("well_plate_2", "box", (0.35, 0.02, 0.03), (0.06385, 0.04275, 0.011), plate, 0.10),
        _Prop("well_plate_3", "box", (0.50, 0.00, 0.03), (0.06385, 0.04275, 0.011), plate, 0.11),
        _Prop("tube_rack", "box", (0.55, -0.22, 0.04), (0.05, 0.035, 0.02), rack, 0.12),
        _Prop("tip_rack", "box", (0.22, 0.08, 0.04), (0.05, 0.035, 0.025), (0.20, 0.55, 0.35), 0.10),
        _Prop("kimwipe_box", "box", (0.12, -0.22, 0.045), (0.045, 0.035, 0.04), (0.40, 0.60, 0.82), 0.18),
        _Prop("parafilm_roll", "cyl", (0.22, -0.28, 0.035), (0.03, 0.035), (0.25, 0.55, 0.35), 0.15, True, True),
        _Prop("glove_box", "box", (0.58, 0.18, 0.06), (0.08, 0.04, 0.055), (0.25, 0.55, 0.85), 0.35),
        _Prop("pipette_stand", "box", (0.12, 0.22, 0.04), (0.05, 0.03, 0.035), (0.22, 0.24, 0.26), 0.20, False),
        _Prop("pipette_p20", "cyl", (0.095, 0.22, 0.14), (0.007, 0.09), (0.95, 0.75, 0.15), 0.06, False),
        _Prop("pipette_p200", "cyl", (0.12, 0.22, 0.15), (0.007, 0.10), (0.85, 0.25, 0.20), 0.07, False),
        _Prop("pipette_p1000", "cyl", (0.145, 0.22, 0.16), (0.008, 0.12), (0.15, 0.45, 0.85), 0.08, False),
        _Prop("pipette_loose", "cyl", (0.48, 0.22, 0.12), (0.010, 0.11), (0.15, 0.45, 0.85), 0.08),
        _Prop("tip_box_yellow", "box", (0.55, 0.12, 0.03), (0.05, 0.035, 0.025), (0.95, 0.85, 0.25), 0.12),
        _Prop("tip_box_green", "box", (0.55, -0.05, 0.03), (0.05, 0.035, 0.025), (0.25, 0.60, 0.40), 0.12),
        _Prop("etoh_bottle", "cyl", (0.18, 0.30, 0.08), (0.025, 0.07), (0.85, 0.92, 0.95), 0.22),
        _Prop("tip_waste_cup", "cyl", (0.62, 0.30, 0.05), (0.035, 0.045), (0.92, 0.55, 0.12), 0.20),
        _Prop("ice_pan", "box", (0.40, -0.30, 0.04), (0.09, 0.07, 0.035), (0.95, 0.95, 0.96), 0.45),
        _Prop("forceps_tray", "box", (0.30, 0.28, 0.015), (0.07, 0.035, 0.008), (0.75, 0.78, 0.80), 0.08),
        _Prop("serological_pipette_aid", "cyl", (0.02, 0.32, 0.08), (0.022, 0.07), (0.92, 0.92, 0.94), 0.28),
        _Prop("multichannel_pipette", "box", (-0.05, 0.18, 0.12), (0.055, 0.018, 0.025), (0.18, 0.45, 0.78), 0.22),
        _Prop("cryobox", "box", (0.42, 0.32, 0.035), (0.055, 0.055, 0.03), (0.95, 0.55, 0.15), 0.25),
        _Prop("microtube_box", "box", (0.68, 0.05, 0.03), (0.06, 0.04, 0.025), (0.95, 0.90, 0.35), 0.16),
        _Prop("spray_bottle", "cyl", (0.68, -0.22, 0.09), (0.028, 0.08), (0.20, 0.55, 0.85), 0.30),
        _Prop("marker_pen", "cyl", (0.28, 0.18, 0.01), (0.006, 0.055), (0.10, 0.10, 0.12), 0.02, True, True),
        _Prop("culture_flask_t25", "box", (0.48, -0.18, 0.03), (0.04, 0.025, 0.012), (0.85, 0.90, 0.95), 0.05),
        _Prop("cryovial_rack", "box", (0.62, -0.32, 0.035), (0.055, 0.04, 0.03), (0.15, 0.55, 0.45), 0.14),
        _Prop("reagent_shelf", "box", (0.35, -0.36, 0.22), (0.28, 0.04, 0.01), (0.82, 0.83, 0.85), 1.0, False),
    ]
    shelf = np.array((0.35, -0.36, 0.22))
    bottle_colors = (
        (0.15, 0.45, 0.30),
        (0.78, 0.18, 0.18),
        (0.12, 0.32, 0.72),
        (0.92, 0.82, 0.15),
        (0.55, 0.20, 0.55),
    )
    for i, (dx, z_off, half_h, color) in enumerate(
        ((-0.18, 0.06, 0.05, bottle_colors[0]), (-0.10, 0.065, 0.055, bottle_colors[1]),
         (-0.02, 0.055, 0.045, bottle_colors[2]), (0.06, 0.06, 0.05, bottle_colors[3]),
         (0.14, 0.06, 0.05, bottle_colors[4]))
    ):
        center = shelf + np.array((dx, 0.0, z_off))
        rows.append(_Prop(
            f"shelf_bottle_{i}", "cyl", tuple(float(v) for v in center),
            (0.018, half_h), color, 0.2, False,
        ))
    for i, origin in enumerate(ARM_TIP_ORIGINS):
        rows.append(_Prop(
            f"tip_p200_{i}", "cyl", origin,
            (ARM.tip_radius_m, ARM.tip_half_height_m),
            (0.92, 0.92, 0.88), ARM.tip_mass_kg,
        ))
    for tube in ARM_DECK_TUBES:
        rgb = tuple(float(v) for v in tube.rgba.split()[:3])
        rows.append(_Prop(
            f"{tube.name}_tube", "cyl", (tube.x, tube.y, tube.z),
            (ARM.tube_radius_m, ARM.tube_half_height_m), rgb, 0.04,
        ))
    return rows


def _half_extents(prop: _Prop) -> np.ndarray:
    if prop.kind == "box":
        return np.asarray(prop.size, dtype=float)
    radius, half_h = prop.size
    if prop.axis_x:
        return np.array([half_h, radius, radius], dtype=float)
    return np.array([radius, radius, half_h], dtype=float)


def _on_deck(center: np.ndarray, half: np.ndarray) -> bool:
    """Footprint on the bench and bottom on or above the deck."""
    if float(center[2] - half[2]) < 0.001:
        return False
    lo = center[:2] - half[:2]
    hi = center[:2] + half[:2]
    bench_lo = BENCH_CENTER_XY - BENCH_HALF_XY
    bench_hi = BENCH_CENTER_XY + BENCH_HALF_XY
    return bool(np.all(lo >= bench_lo - 1e-9) and np.all(hi <= bench_hi + 1e-9))


def _penetration(center: np.ndarray, half: np.ndarray,
                 other_center: np.ndarray, other_half: np.ndarray) -> float:
    pen = half + other_half - np.abs(center - other_center)
    return float(np.min(pen))


def _separate(center: np.ndarray, half: np.ndarray,
              other_center: np.ndarray, other_half: np.ndarray,
              blocked: list[tuple[np.ndarray, np.ndarray]]) -> np.ndarray:
    """Leave one overlap without burying the body or stepping into another.

    The shortest overlap with the hotel and the centrifuge is downward, which
    buried the parafilm roll and the cryobox. PhysX then launched the roll.
    The ice pan's shortest horizontal exit runs into the tube rack, so a clear
    direction wins over the shortest one.
    """
    delta = center - other_center
    pen = half + other_half - np.abs(delta)
    if float(np.min(pen)) <= 0.0:
        return center
    trials: list[np.ndarray] = []
    for axis in (int(i) for i in np.argsort(pen)):
        trial = center.copy()
        sign = 1.0 if delta[axis] >= 0.0 else -1.0
        trial[axis] = trial[axis] + sign * (float(pen[axis]) + CLEARANCE_M)
        if _on_deck(trial, half):
            trials.append(trial)
    if not trials:
        lifted = center.copy()
        lifted[2] = max(float(lifted[2]), 0.001 + float(half[2]))
        return lifted
    clear = [
        trial for trial in trials
        if all(_penetration(trial, half, solid, solid_half) <= 0.0
               for solid, solid_half in blocked)
    ]
    if clear:
        return min(clear, key=lambda trial: float(np.linalg.norm(trial - center)))
    return min(
        trials,
        key=lambda trial: max(
            (_penetration(trial, half, solid, solid_half) for solid, solid_half in blocked),
            default=0.0,
        ),
    )


def _drop_to_support(center: np.ndarray, half: np.ndarray,
                     solids: list[tuple[np.ndarray, np.ndarray]]) -> np.ndarray:
    """Lower a separated body onto the deck or the solid already under it."""
    support = 0.001 + float(half[2])
    for other_center, other_half in solids:
        if abs(float(center[0] - other_center[0])) >= float(half[0] + other_half[0]):
            continue
        if abs(float(center[1] - other_center[1])) >= float(half[1] + other_half[1]):
            continue
        top = float(other_center[2] + other_half[2] + CLEARANCE_M + half[2])
        if top < float(center[2]):
            support = max(support, top)
    if float(center[2]) > support + 1e-9:
        dropped = center.copy()
        dropped[2] = support
        return dropped
    return center


def _nearest_free(center: np.ndarray, half: np.ndarray,
                 solids: list[tuple[np.ndarray, np.ndarray]]) -> np.ndarray:
    """Closest on-deck pose that overlaps nothing.

    Axis pushes oscillate when a body is wider than the gap between two
    neighbors (the yellow tip box between the centrifuge and the glove box).
    """
    def _clear(trial: np.ndarray) -> bool:
        return _on_deck(trial, half) and all(
            _penetration(trial, half, solid, solid_half) <= 1e-6
            for solid, solid_half in solids
        )

    resting = _drop_to_support(center, half, solids)
    if _clear(resting):
        return resting
    best: np.ndarray | None = None
    best_d = 1.0e9
    for radius in np.linspace(0.01, 0.25, 25):
        for ang in np.linspace(0.0, 2.0 * np.pi, 16, endpoint=False):
            trial = center.copy()
            trial[0] += float(radius) * float(np.cos(ang))
            trial[1] += float(radius) * float(np.sin(ang))
            trial = _drop_to_support(trial, half, solids)
            if not _clear(trial):
                deck = trial.copy()
                deck[2] = 0.001 + float(half[2])
                if not _clear(deck):
                    continue
                trial = deck
            dist = float(np.linalg.norm(trial[:2] - center[:2]))
            if dist < best_d:
                best, best_d = trial, dist
        if best is not None and best_d <= float(radius) + 1e-9:
            return best
    return center if best is None else best


def _resolve(props: list[_Prop]) -> list[_Prop]:
    """Push dynamic bodies out of each other and out of the fixed station.

    The MJCF authors several free bodies inside their neighbors (the two
    front plates, the loose pipette inside the centrifuge radius, tips
    inside the yellow box). PhysX resolves that by launching them.
    """
    centers = {prop.name: np.array(prop.center, dtype=float) for prop in props}
    AUTHORED_CENTERS.clear()
    AUTHORED_CENTERS.update({name: tuple(float(v) for v in c) for name, c in centers.items()})
    obstacles = [
        (np.array([0.45, 0.28, 0.12]), np.array([0.11, 0.11, 0.10])),
        (np.array([0.25, -0.32, 0.12]), np.array([0.10, 0.08, 0.12])),
    ]
    dynamic = [prop for prop in props if prop.dynamic]
    fixed = [prop for prop in props if not prop.dynamic]
    for _ in range(24):
        for prop in dynamic:
            center = centers[prop.name]
            half = _half_extents(prop)
            if center[2] - half[2] < 0.001:
                center[2] = 0.001 + half[2]
            solids = [(centers[other.name], _half_extents(other)) for other in fixed]
            solids.extend(obstacles)
            for other in dynamic:
                if other.name == prop.name:
                    continue
                solids.append((centers[other.name], _half_extents(other)))
            for index, (other_center, other_half) in enumerate(solids):
                blocked = solids[:index] + solids[index + 1:]
                center = _separate(center, half, other_center, other_half, blocked)
            center = _drop_to_support(center, half, solids)
            centers[prop.name] = center
    for _ in range(8):
        moved = False
        for prop in dynamic:
            center = centers[prop.name]
            half = _half_extents(prop)
            solids = [(centers[other.name], _half_extents(other)) for other in fixed]
            solids.extend(obstacles)
            for other in dynamic:
                if other.name == prop.name:
                    continue
                solids.append((centers[other.name], _half_extents(other)))
            if any(_penetration(center, half, solid, solid_half) > 1e-6
                   for solid, solid_half in solids) or not _on_deck(center, half):
                freed = _nearest_free(center, half, solids)
                if float(np.linalg.norm(freed - center)) > 1e-9:
                    moved = True
                centers[prop.name] = freed
        if not moved:
            break
    RESOLVED_CENTERS.clear()
    RESOLVED_CENTERS.update({name: tuple(float(v) for v in c) for name, c in centers.items()})
    resolved = []
    for prop in props:
        center = centers[prop.name]
        resolved.append(_Prop(
            prop.name, prop.kind, (float(center[0]), float(center[1]), float(center[2])),
            prop.size, prop.color, prop.mass, prop.dynamic, prop.axis_x,
        ))
    return resolved


def _blank_world():
    import omni.usd
    from isaacsim.core.api import World
    from pxr import UsdLux

    try:
        World.clear_instance()
    except Exception:
        pass
    omni.usd.get_context().new_stage()
    world = World(physics_dt=SIM.timestep, rendering_dt=SIM.timestep, stage_units_in_meters=1.0)
    stage = omni.usd.get_context().get_stage()
    dome = UsdLux.DomeLight.Define(stage, "/World/dome_light")
    dome.CreateIntensityAttr(1500.0)
    key = UsdLux.DistantLight.Define(stage, "/World/key_light")
    key.CreateIntensityAttr(3000.0)
    key.AddRotateXYZOp().Set((-35.0, 25.0, 0.0))
    return world


def _add_fixed_box(world, name: str, center, full_size, color) -> None:
    from isaacsim.core.api.objects import FixedCuboid

    world.scene.add(FixedCuboid(
        prim_path=f"/World/{name}",
        name=name,
        position=np.asarray(center, dtype=float),
        scale=np.asarray(full_size, dtype=float),
        color=np.asarray(color, dtype=float),
    ))


def _add_fixed_cylinder(world, name: str, center, radius: float, height: float, color) -> None:
    from isaacsim.core.api.objects import FixedCylinder

    world.scene.add(FixedCylinder(
        prim_path=f"/World/{name}",
        name=name,
        position=np.asarray(center, dtype=float),
        radius=radius,
        height=height,
        color=np.asarray(color, dtype=float),
    ))


def _spawn(world, prop: _Prop):
    from isaacsim.core.api.objects import DynamicCuboid, DynamicCylinder, FixedCuboid, FixedCylinder
    from isaacsim.core.utils.rotations import euler_angles_to_quat

    orient = euler_angles_to_quat(np.array([0.0, np.pi / 2.0, 0.0] if prop.axis_x else [0.0, 0.0, 0.0]))
    common = {
        "prim_path": f"/World/{prop.name}",
        "name": prop.name,
        "position": np.asarray(prop.center, dtype=float),
        "orientation": orient,
        "color": np.asarray(prop.color, dtype=float),
    }
    mass = {"mass": prop.mass} if prop.dynamic else {}
    if prop.kind == "box":
        hx, hy, hz = prop.size
        cls = DynamicCuboid if prop.dynamic else FixedCuboid
        return world.scene.add(cls(scale=np.array([2 * hx, 2 * hy, 2 * hz]), **common, **mass))
    radius, half_h = prop.size
    cls = DynamicCylinder if prop.dynamic else FixedCylinder
    body = world.scene.add(cls(radius=radius, height=2 * half_h, **common, **mass))
    if prop.dynamic and prop.axis_x:
        _keep_from_rolling(common["prim_path"])
    return body


def _keep_from_rolling(prim_path: str) -> None:
    """A pen or a roll on its side picks up a long travel from a light brush."""
    import omni.usd
    from pxr import PhysxSchema

    prim = omni.usd.get_context().get_stage().GetPrimAtPath(prim_path)
    api = PhysxSchema.PhysxRigidBodyAPI.Apply(prim)
    api.CreateAngularDampingAttr(25.0)
    api.CreateLinearDampingAttr(2.0)


def build_wetlab_cell() -> IsaacWorld:
    """Franka plus the wet-lab station the MuJoCo arm cell uses."""
    from isaacsim.core.api.objects.ground_plane import GroundPlane

    world = _blank_world()
    world.scene.add(GroundPlane(prim_path="/World/ground", size=10.0))
    # prep_bench: MJCF size 0.55 0.40 0.02 at (0.35, 0, -0.02).
    _add_fixed_box(world, "prep_bench", (0.35, 0.0, -0.02), (1.10, 0.80, 0.04), (0.92, 0.92, 0.93))
    _add_fixed_cylinder(world, "centrifuge", (0.45, 0.28, 0.12), 0.11, 0.20, (0.82, 0.84, 0.86))
    _add_fixed_box(world, "plate_hotel", (0.25, -0.32, 0.12), (0.20, 0.16, 0.24), (0.60, 0.65, 0.70))

    objects: dict[str, Any] = {}
    prim_paths: dict[str, str] = {}
    bodies: dict[str, int] = {}
    body_to_labware: dict[int, tuple[str, str]] = {}
    specs: dict[str, LabwareSpec] = {}
    for i, prop in enumerate(_resolve(_props()), start=1):
        objects[prop.name] = _spawn(world, prop)
        prim_paths[prop.name] = f"/World/{prop.name}"
        bodies[prop.name] = i
        if prop.kind == "box":
            full = tuple(2.0 * float(v) for v in prop.size)
            shape = "box"
        else:
            radius, half_h = prop.size
            full = (2.0 * radius, 2.0 * radius, 2.0 * half_h)
            shape = "cylinder"
        spec = LabwareSpec(
            key=prop.name, label=prop.name.replace("_", " "), shape=shape,
            size=full, color=(*prop.color, 1.0), mass=prop.mass, graspable=prop.dynamic,
        )
        specs[prop.name] = spec
        body_to_labware[i] = (prop.name, spec.label)

    robot = _load_franka(world, base_position=(0.0, 0.0, 0.0))
    world.reset()
    for prop in _props():
        if prop.dynamic:
            _disable_sleep(f"/World/{prop.name}")

    dof_names = list(robot.dof_names)
    arm_idx = [dof_names.index(n) for n in ARM_JOINT_NAMES]
    finger_idx = [dof_names.index(n) for n in FINGER_JOINT_NAMES]
    q = robot.get_joint_positions()
    for i, j in enumerate(arm_idx):
        q[j] = WETLAB_HOME[i]
    for j in finger_idx:
        q[j] = FINGER_OPEN
    robot.set_joint_positions(q)

    from .app import is_gui
    cell = IsaacWorld(
        sim_world=world,
        robot=robot,
        robot_prim_path="/World/franka",
        hand_prim_path=_find_hand_prim("/World/franka"),
        arm_dof_indices=arm_idx,
        finger_dof_indices=finger_idx,
        bodies=bodies,
        body_to_labware=body_to_labware,
        prim_paths=prim_paths,
        specs=specs,
        rng=np.random.default_rng(0),
        objects=objects,
        render_steps=is_gui(),
    )
    cell.step(90)
    return cell


def grasp_point(world: IsaacWorld, key: str = "pipette_p200", z_offset: float = 0.05) -> np.ndarray:
    """World point above a settled body origin."""
    pos, _ = world.get_pose(key)
    if pos is None:
        raise RuntimeError(f"{key} has no pose")
    return np.asarray(pos, dtype=float) + np.array([0.0, 0.0, z_offset])
