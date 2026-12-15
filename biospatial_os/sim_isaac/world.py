"""Isaac Sim bench scene — the `sim/world.py` counterpart on Omniverse.

Import only after `sim_isaac.app.boot()`. Builds the same randomized bench
(ground, table, Franka Panda on the bench top, labware from the registry) and
returns an `IsaacWorld` satisfying the contract in docs/isaac-integration.md:
`bodies` (key -> small int id used in segmentation remapping),
`body_to_labware`, `specs`, `step()`, `get_pose()`, `body_z()`,
`disconnect()`, plus Isaac-specific handles the motion layer needs.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Any

import numpy as np

from ..config import LABWARE, SIM, WORKSPACE, LabwareSpec
from ..scene import sample_positions

# Same joint-space poses as the PyBullet backend (identical robot).
PANDA_REST = [0.0, -0.35, 0.0, -1.9, 0.0, 1.6, 0.79]
PANDA_PARK = [2.9, -0.35, 0.0, -1.9, 0.0, 1.6, 0.79]
FINGER_OPEN = 0.04
FINGER_CLOSED = 0.0

ARM_JOINT_NAMES = [f"panda_joint{i}" for i in range(1, 8)]
FINGER_JOINT_NAMES = ["panda_finger_joint1", "panda_finger_joint2"]

# Candidate Franka USD locations across Isaac Sim releases.
FRANKA_USD_CANDIDATES = [
    "/Isaac/Robots/FrankaRobotics/FrankaPanda/franka.usd",
    "/Isaac/Robots/Franka/franka.usd",
    "/Isaac/Robots/Franka/franka_alt_fingers.usd",
]


@dataclass
class IsaacWorld:
    sim_world: Any                       # isaacsim.core.api.World
    robot: Any                           # single articulation wrapper
    robot_prim_path: str
    hand_prim_path: str
    arm_dof_indices: list[int]
    finger_dof_indices: list[int]
    bodies: dict[str, int]               # labware key -> internal int id (for seg)
    body_to_labware: dict[int, tuple[str, str]]
    prim_paths: dict[str, str]           # labware key -> prim path
    specs: dict[str, LabwareSpec]
    rng: np.random.Generator
    objects: dict[str, Any] = field(default_factory=dict)  # key -> core object
    # Render every physics step so a human can watch (GUI mode); headless
    # batches render only at camera captures for speed.
    render_steps: bool = False

    def step(self, n: int | None = None) -> None:
        for _ in range(n if n is not None else SIM.steps_per_action):
            self.sim_world.step(render=self.render_steps)

    def get_pose(self, key: str) -> tuple[np.ndarray, float] | None:
        obj = self.objects.get(key)
        if obj is None:
            return None
        pos, quat_wxyz = obj.get_world_pose()
        w, x, y, z = [float(v) for v in quat_wxyz]
        yaw = math.atan2(2.0 * (w * z + x * y), 1.0 - 2.0 * (y * y + z * z))
        return np.asarray(pos, dtype=float), yaw

    def body_z(self, key: str) -> float | None:
        pose = self.get_pose(key)
        return None if pose is None else float(pose[0][2])

    def disconnect(self) -> None:
        from .app import get_app
        try:
            get_app().close()
        except Exception:
            pass


def _bench_material():
    """Grippy, dead (no-bounce) contact material for labware and bench.

    PhysX's default restitution lets a released plate bounce and skate off its
    destination in a way PyBullet's solver never showed.
    """
    from isaacsim.core.api.materials import PhysicsMaterial
    return PhysicsMaterial(prim_path="/World/Physics_Materials/labware_mat",
                           static_friction=1.0, dynamic_friction=1.0,
                           restitution=0.0)


def _spawn_labware(world, key: str, spec: LabwareSpec, position, yaw: float):
    """Create one labware body as a core-API object; returns the object."""
    from isaacsim.core.api.objects import DynamicCuboid, DynamicCylinder, FixedCuboid
    try:
        from isaacsim.core.api.objects import FixedCylinder
    except ImportError:  # not in every release; a heavy dynamic body is close enough
        FixedCylinder = None
    from isaacsim.core.utils.rotations import euler_angles_to_quat

    prim_path = f"/World/labware_{key}"
    orient = euler_angles_to_quat(np.array([0.0, 0.0, yaw]))
    color = np.asarray(spec.color[:3], dtype=float)
    if spec.shape == "cylinder":
        cls = DynamicCylinder if (spec.graspable or FixedCylinder is None) else FixedCylinder
        kwargs = {"mass": spec.mass} if cls is DynamicCylinder else {}
        obj = world.scene.add(cls(
            prim_path=prim_path, name=f"labware_{key}",
            position=np.asarray(position, dtype=float), orientation=orient,
            radius=spec.size[0] / 2.0, height=spec.size[2], color=color,
            **kwargs))
    else:
        cls = DynamicCuboid if spec.graspable else FixedCuboid
        obj = world.scene.add(cls(
            prim_path=prim_path, name=f"labware_{key}",
            position=np.asarray(position, dtype=float), orientation=orient,
            scale=np.asarray(spec.size, dtype=float), color=color,
            **({"mass": spec.mass} if spec.graspable else {})))
    return obj, prim_path


def _disable_sleep(prim_path: str) -> None:
    """Keep dynamic labware awake (same rationale as the PyBullet backend)."""
    import omni.usd
    from pxr import PhysxSchema
    stage = omni.usd.get_context().get_stage()
    prim = stage.GetPrimAtPath(prim_path)
    api = PhysxSchema.PhysxRigidBodyAPI.Apply(prim)
    api.CreateSleepThresholdAttr(0.0)


def _find_hand_prim(robot_prim_path: str) -> str:
    import omni.usd
    from pxr import Usd
    stage = omni.usd.get_context().get_stage()
    root = stage.GetPrimAtPath(robot_prim_path)
    for prim in Usd.PrimRange(root):
        if prim.GetName() == "panda_hand":
            return str(prim.GetPath())
    raise RuntimeError(f"panda_hand prim not found under {robot_prim_path}")


def _load_franka(world, prim_path: str = "/World/franka", base_position=None):
    """Reference the Franka USD onto the stage and wrap it as an articulation."""
    from isaacsim.core.utils.stage import add_reference_to_stage
    from isaacsim.storage.native import get_assets_root_path
    import omni.usd

    assets_root = get_assets_root_path()
    if assets_root is None:
        raise RuntimeError("Isaac assets root not found (no Nucleus/cloud access?)")
    stage = omni.usd.get_context().get_stage()
    last_exc = None
    for cand in FRANKA_USD_CANDIDATES:
        try:
            add_reference_to_stage(usd_path=assets_root + cand, prim_path=prim_path)
            if stage.GetPrimAtPath(prim_path).IsValid():
                break
        except Exception as exc:  # try the next known location
            last_exc = exc
    else:
        raise RuntimeError(f"could not load Franka USD: {last_exc}")

    try:
        from isaacsim.core.prims import SingleArticulation as Articulation
    except ImportError:
        from isaacsim.core.api.robots import Robot as Articulation
    if base_position is None:
        base_position = (0.0, 0.0, WORKSPACE.table_height)
    robot = world.scene.add(Articulation(prim_path=prim_path, name="franka",
                                         position=np.asarray(base_position, dtype=float)))
    return robot


def build_world(labware_keys: list[str] | None = None,
                seed: int | None = None) -> IsaacWorld:
    """Construct the Isaac scene and return an `IsaacWorld` handle."""
    import omni.usd
    from isaacsim.core.api import World
    from isaacsim.core.api.objects import FixedCuboid
    from isaacsim.core.api.objects.ground_plane import GroundPlane

    # The core World is a singleton and stages accumulate prims: start every
    # build from a blank stage so episode N is independent of episode N-1.
    try:
        World.clear_instance()
    except Exception:
        pass
    omni.usd.get_context().new_stage()

    rng = np.random.default_rng(SIM.seed if seed is None else seed)
    world = World(physics_dt=SIM.timestep, rendering_dt=SIM.timestep, stage_units_in_meters=1.0)

    # A blank stage has no light: depth/segmentation don't care, but RGB
    # renders black. Lab-style ambient dome + a keylight for shading.
    from pxr import UsdLux
    stage = omni.usd.get_context().get_stage()
    dome = UsdLux.DomeLight.Define(stage, "/World/dome_light")
    dome.CreateIntensityAttr(1500.0)
    key = UsdLux.DistantLight.Define(stage, "/World/key_light")
    key.CreateIntensityAttr(3000.0)
    key.AddRotateXYZOp().Set((-35.0, 25.0, 0.0))

    world.scene.add(GroundPlane(prim_path="/World/ground", size=10.0))

    material = _bench_material()
    tsx, tsy, tsz = WORKSPACE.table_size
    bench = world.scene.add(FixedCuboid(
        prim_path="/World/bench", name="bench",
        position=np.array([WORKSPACE.table_center[0], WORKSPACE.table_center[1], tsz / 2.0]),
        scale=np.array([tsx, tsy, tsz]), color=np.array([0.9, 0.9, 0.92])))
    bench.apply_physics_material(material)

    robot = _load_franka(world)

    keys = labware_keys or ["well_plate", "tube_rack", "centrifuge"]
    specs = {k: LABWARE[k] for k in keys}
    positions = sample_positions(specs, WORKSPACE.place_region, rng)

    objects: dict[str, Any] = {}
    prim_paths: dict[str, str] = {}
    bodies: dict[str, int] = {}
    body_to_labware: dict[int, tuple[str, str]] = {}
    for i, (key, spec) in enumerate(specs.items(), start=1):
        x, y = positions[key]
        z = WORKSPACE.table_height + spec.size[2] / 2.0 + 0.001
        yaw = float(rng.uniform(-np.pi / 4, np.pi / 4))
        obj, path = _spawn_labware(world, key, spec, (x, y, z), yaw)
        obj.apply_physics_material(material)
        objects[key] = obj
        prim_paths[key] = path
        bodies[key] = i
        body_to_labware[i] = (key, spec.label)

    world.reset()

    for key, spec in specs.items():
        if spec.graspable:
            _disable_sleep(prim_paths[key])

    # Joint bookkeeping + rest pose.
    dof_names = list(robot.dof_names)
    arm_idx = [dof_names.index(n) for n in ARM_JOINT_NAMES]
    finger_idx = [dof_names.index(n) for n in FINGER_JOINT_NAMES]
    q = robot.get_joint_positions()
    for i, j in enumerate(arm_idx):
        q[j] = PANDA_REST[i]
    for j in finger_idx:
        q[j] = FINGER_OPEN
    robot.set_joint_positions(q)

    from .app import is_gui
    iw = IsaacWorld(sim_world=world, robot=robot, robot_prim_path="/World/franka",
                    hand_prim_path=_find_hand_prim("/World/franka"),
                    arm_dof_indices=arm_idx, finger_dof_indices=finger_idx,
                    bodies=bodies, body_to_labware=body_to_labware,
                    prim_paths=prim_paths, specs=specs, rng=rng, objects=objects,
                    render_steps=is_gui())
    iw.step(120)  # settle
    return iw
