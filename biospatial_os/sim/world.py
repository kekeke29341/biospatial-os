"""Builds the PyBullet bench scene: table, Franka Panda, and randomly-placed labware.

The Panda base is mounted on the bench top so labware on the same surface is in
reach. Labware is placed at randomised positions and yaw ("cluttered" bench) to
exercise the zero-teaching perception path.
"""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
import pybullet as p
import pybullet_data

from ..config import LABWARE, WORKSPACE, SIM, LabwareSpec
from ..scene import sample_positions
from .labware import spawn_labware

# Franka Panda joint layout (franka_panda/panda.urdf)
PANDA_ARM_JOINTS = [0, 1, 2, 3, 4, 5, 6]
PANDA_FINGER_JOINTS = [9, 10]
PANDA_EE_LINK = 11
PANDA_REST = [0.0, -0.35, 0.0, -1.9, 0.0, 1.6, 0.79]
# Perception-safe park: the rest fold swung ~166 deg about the base so no link
# hangs between the top-down camera and the labware region (look-then-move).
PANDA_PARK = [2.9, -0.35, 0.0, -1.9, 0.0, 1.6, 0.79]
FINGER_OPEN = 0.04
FINGER_CLOSED = 0.0


@dataclass
class World:
    """Handle to the simulated bench and everything the pipeline needs from it."""
    client: int
    robot: int
    table: int
    plane: int
    bodies: dict[str, int]                       # labware key -> body id
    body_to_labware: dict[int, tuple[str, str]]  # body id -> (key, label)
    specs: dict[str, LabwareSpec]
    rng: np.random.Generator

    arm_joints: list[int] = field(default_factory=lambda: list(PANDA_ARM_JOINTS))
    finger_joints: list[int] = field(default_factory=lambda: list(PANDA_FINGER_JOINTS))
    ee_link: int = PANDA_EE_LINK

    def step(self, n: int | None = None) -> None:
        for _ in range(n if n is not None else SIM.steps_per_action):
            p.stepSimulation()

    def body_of(self, key: str) -> int | None:
        return self.bodies.get(key)

    def get_pose(self, key: str) -> tuple[np.ndarray, float] | None:
        """Ground-truth (position, yaw) of a labware body, for scoring/fallbacks."""
        body = self.bodies.get(key)
        if body is None:
            return None
        pos, orn = p.getBasePositionAndOrientation(body)
        return np.asarray(pos, dtype=float), float(p.getEulerFromQuaternion(orn)[2])

    def body_z(self, key: str) -> float | None:
        pose = self.get_pose(key)
        return None if pose is None else float(pose[0][2])

    def disconnect(self) -> None:
        try:
            p.disconnect(self.client)
        except Exception:
            pass


def build_world(
    gui: bool = False,
    labware_keys: list[str] | None = None,
    seed: int | None = None,
    *,
    dress_wet_lab: bool = False,
    clutter_boxes: int = 0,
    min_sep: float = 0.14,
) -> World:
    """Construct the scene and return a `World` handle.

    Defaults match the 7534b34 / 2026-09-05 canonical bench (plane.urdf, no dress,
    centrifuge randomly placed with movables, primitive labware). Optional
    ``dress_wet_lab`` / ``clutter_boxes`` are for hero/E1 axes only.
    """
    rng = np.random.default_rng(SIM.seed if seed is None else seed)
    client = p.connect(p.GUI if gui else p.DIRECT)
    p.setAdditionalSearchPath(pybullet_data.getDataPath())
    p.setGravity(0, 0, SIM.gravity)
    p.setTimeStep(SIM.timestep)
    if gui:
        p.configureDebugVisualizer(p.COV_ENABLE_GUI, 0)
        p.resetDebugVisualizerCamera(cameraDistance=1.1, cameraYaw=50,
                                     cameraPitch=-35, cameraTargetPosition=[0.4, 0, 0.3])

    plane = p.loadURDF("plane.urdf")

    # Bench: a static box whose top sits at WORKSPACE.table_height.
    tsx, tsy, tsz = WORKSPACE.table_size
    half = [tsx / 2.0, tsy / 2.0, tsz / 2.0]
    tcol = p.createCollisionShape(p.GEOM_BOX, halfExtents=half)
    tvis = p.createVisualShape(p.GEOM_BOX, halfExtents=half, rgbaColor=[0.9, 0.9, 0.92, 1.0])
    table = p.createMultiBody(
        baseMass=0.0, baseCollisionShapeIndex=tcol, baseVisualShapeIndex=tvis,
        basePosition=[WORKSPACE.table_center[0], WORKSPACE.table_center[1], tsz / 2.0],
    )

    if dress_wet_lab:
        from .lab_env import dress_wet_lab as _dress
        _dress(table_id=table)

    # Franka Panda mounted on the bench top.
    robot = p.loadURDF(
        "franka_panda/panda.urdf",
        basePosition=[0.0, 0.0, WORKSPACE.table_height],
        useFixedBase=True,
    )
    for j, q in zip(PANDA_ARM_JOINTS, PANDA_REST):
        p.resetJointState(robot, j, q)
    for j in PANDA_FINGER_JOINTS:
        p.resetJointState(robot, j, FINGER_OPEN)

    keys = labware_keys or ["well_plate", "tube_rack", "centrifuge"]
    specs = {k: LABWARE[k] for k in keys}
    positions = sample_positions(specs, WORKSPACE.place_region, rng, min_sep=min_sep)

    bodies: dict[str, int] = {}
    body_to_labware: dict[int, tuple[str, str]] = {}
    for key, spec in specs.items():
        x, y = positions[key]
        z = WORKSPACE.table_height + spec.size[2] / 2.0 + 0.001
        yaw = float(rng.uniform(-np.pi / 4, np.pi / 4))
        body = spawn_labware(spec, position=(x, y, z), yaw=yaw)
        bodies[key] = body
        body_to_labware[body] = (key, spec.label)

    for i in range(max(0, int(clutter_boxes))):
        h = [0.03, 0.03, 0.04]
        col = p.createCollisionShape(p.GEOM_BOX, halfExtents=h)
        vis = p.createVisualShape(p.GEOM_BOX, halfExtents=h, rgbaColor=[0.55, 0.35, 0.25, 1.0])
        x = float(rng.uniform(WORKSPACE.place_region[0], WORKSPACE.place_region[1]))
        y = float(rng.uniform(WORKSPACE.place_region[2], WORKSPACE.place_region[3]))
        z = WORKSPACE.table_height + h[2] + 0.001
        bodies[f"clutter_{i}"] = p.createMultiBody(0.0, col, vis, [x, y, z])

    world = World(client=client, robot=robot, table=table, plane=plane,
                  bodies=bodies, body_to_labware=body_to_labware, specs=specs, rng=rng)
    world.step(120)  # let everything settle
    return world
