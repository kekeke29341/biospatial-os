"""Isaac Sim motion backend — same public surface as `motion/planner.py`.

Import only inside a process where `sim_isaac.app.boot()` has run. The
load-bearing behaviors documented in docs/isaac-integration.md are preserved:
`go_park` clears the camera corridor, `move_to` is closed-loop (measure,
re-solve IK from the settled configuration, repeat), grasps gate on *reach* as
well as aim, and the fixed-joint grasp suspends robot<->payload contacts while
held (SBS labware is wider than the Panda's finger span).

IK: Lula kinematics (Franka descriptor ships with Isaac), warm-started from
the current joint state each round. The commanded pose targets the TCP between
the fingertips; the hand-frame offset is applied before solving.
"""
from __future__ import annotations

import math
from typing import Callable

import numpy as np

from ..config import LABWARE, SIM, WORKSPACE
from ..interfaces.messages import LabwarePose, matrix_to_quaternion
from .types import GraspResult
from ..sim_isaac.world import FINGER_CLOSED, FINGER_OPEN, PANDA_PARK, PANDA_REST, IsaacWorld

StepHook = Callable[[], None] | None

APPROACH_CLEARANCE = 0.18
TRANSIT_HEIGHT = WORKSPACE.table_height + 0.35
GRASP_XY_TOLERANCE = 0.03
TCP_OFFSET = 0.1034  # panda_hand origin -> point between fingertips, along hand +Z

_GRASP_JOINT_PATH = "/World/grasp_joint"


# --- small math helpers ------------------------------------------------------
def _rot_z(a: float) -> np.ndarray:
    c, s = math.cos(a), math.sin(a)
    return np.array([[c, -s, 0.0], [s, c, 0.0], [0.0, 0.0, 1.0]])


def _down_R(yaw: float) -> np.ndarray:
    """Tool pointing straight down, rotated by `yaw` about world z."""
    Rx_pi = np.array([[1.0, 0.0, 0.0], [0.0, -1.0, 0.0], [0.0, 0.0, -1.0]])
    return _rot_z(yaw) @ Rx_pi


def _wxyz(R: np.ndarray) -> np.ndarray:
    x, y, z, w = matrix_to_quaternion(R)
    return np.array([w, x, y, z])


def _quat_wxyz_to_R(q) -> np.ndarray:
    from ..interfaces.messages import quaternion_to_matrix
    w, x, y, z = [float(v) for v in q]
    return quaternion_to_matrix((x, y, z, w))


# --- cached per-world handles ------------------------------------------------
def _hand_prim(world: IsaacWorld):
    if "__hand_rigid" not in world.objects:
        try:
            from isaacsim.core.prims import SingleRigidPrim
        except ImportError:
            from isaacsim.core.prims import RigidPrim as SingleRigidPrim
        world.objects["__hand_rigid"] = SingleRigidPrim(world.hand_prim_path)
    return world.objects["__hand_rigid"]


def _ik_solver(world: IsaacWorld):
    if "__ik" not in world.objects:
        from isaacsim.robot_motion.motion_generation import (
            ArticulationKinematicsSolver,
            LulaKinematicsSolver,
            interface_config_loader,
        )
        cfg = interface_config_loader.load_supported_lula_kinematics_solver_config("Franka")
        lula = LulaKinematicsSolver(**cfg)
        frames = lula.get_all_frame_names()
        frame = "panda_hand" if "panda_hand" in frames else next(
            f for f in frames if "hand" in f or "gripper" in f)
        base_p, base_q = world.robot.get_world_pose()
        lula.set_robot_base_pose(np.asarray(base_p, dtype=float),
                                 np.asarray(base_q, dtype=float))
        world.objects["__ik"] = ArticulationKinematicsSolver(world.robot, lula, frame)
    return world.objects["__ik"]


def _hand_pose(world: IsaacWorld) -> tuple[np.ndarray, np.ndarray]:
    pos, q = _hand_prim(world).get_world_pose()
    return np.asarray(pos, dtype=float), _quat_wxyz_to_R(q)


def ee_position(world: IsaacWorld) -> np.ndarray:
    pos, R = _hand_pose(world)
    return pos + R @ np.array([0.0, 0.0, TCP_OFFSET])


# --- primitive motions -------------------------------------------------------
def _run(world: IsaacWorld, steps: int, hook: StepHook) -> None:
    for _ in range(steps):
        world.sim_world.step(render=world.render_steps)
        if hook is not None:
            hook()


def _apply_arm_targets(world: IsaacWorld, q_arm) -> None:
    from isaacsim.core.utils.types import ArticulationAction
    world.robot.get_articulation_controller().apply_action(ArticulationAction(
        joint_positions=np.asarray(q_arm, dtype=float),
        joint_indices=np.asarray(world.arm_dof_indices)))


def _goto_joints(world: IsaacWorld, q: list[float], hook: StepHook = None,
                 steps: int | None = None) -> None:
    _apply_arm_targets(world, q)
    _run(world, steps if steps is not None else SIM.steps_per_action, hook)


def go_home(world: IsaacWorld, hook: StepHook = None) -> None:
    _goto_joints(world, PANDA_REST, hook=hook)


def go_park(world: IsaacWorld, hook: StepHook = None) -> None:
    """Swing the arm out of the top-down camera's line of sight (look-then-move)."""
    _goto_joints(world, PANDA_PARK, hook=hook)


def set_fingers(world: IsaacWorld, opening: float, steps: int = 60,
                hook: StepHook = None) -> None:
    from isaacsim.core.utils.types import ArticulationAction
    world.robot.get_articulation_controller().apply_action(ArticulationAction(
        joint_positions=np.array([opening, opening]),
        joint_indices=np.asarray(world.finger_dof_indices)))
    _run(world, steps, hook)


def move_to(world: IsaacWorld, pos, orn_R: np.ndarray, steps: int | None = None,
            hook: StepHook = None, settle_tol: float = 0.005,
            max_rounds: int = 4) -> None:
    """Closed-loop reach: solve IK for the TCP target, drive, measure, repeat."""
    n = steps if steps is not None else SIM.steps_per_action
    tcp = np.asarray(pos, dtype=float)
    hand_target = tcp - orn_R @ np.array([0.0, 0.0, TCP_OFFSET])
    target_q = _wxyz(orn_R)
    solver = _ik_solver(world)
    for _ in range(max_rounds):
        action, ok = solver.compute_inverse_kinematics(
            target_position=hand_target, target_orientation=target_q)
        if ok:
            world.robot.get_articulation_controller().apply_action(action)
        _run(world, n, hook)
        err = float(np.linalg.norm(ee_position(world) - tcp))
        if err <= settle_tol:
            break


# --- grasp bookkeeping (fixed joint + contact suspension) --------------------
def _payload(world: IsaacWorld, body: int):
    key, _ = world.body_to_labware[body]
    return world.objects[key], world.prim_paths[key]


def _set_robot_collision(world: IsaacWorld, prim_path: str, enable: bool) -> None:
    """Suspend/restore ALL robot<->payload contacts via PhysX filtered pairs."""
    import omni.usd
    from pxr import Sdf, UsdPhysics
    stage = omni.usd.get_context().get_stage()
    prim = stage.GetPrimAtPath(prim_path)
    api = UsdPhysics.FilteredPairsAPI.Apply(prim)
    rel = api.CreateFilteredPairsRel()
    if enable:
        rel.ClearTargets(False)          # no filtering -> contacts live again
    else:
        rel.SetTargets([Sdf.Path(world.robot_prim_path)])


def _attach(world: IsaacWorld, body: int) -> str:
    """Fix the payload to the hand (force-closure stand-in).

    Contacts are already suspended by `execute_pick`. The relative pose comes
    from the PHYSICS views, not USD transforms: with render-free stepping the
    USD hierarchy lags the simulation by whole motions, and a joint authored
    from stale frames "snaps" the payload across the bench (the PhysX
    disjointed-transforms warning).
    """
    import omni.usd
    from pxr import Gf, UsdPhysics
    obj, prim_path = _payload(world, body)

    hand_t, hand_R = _hand_pose(world)
    pay_t, pay_q = obj.get_world_pose()
    pay_R = _quat_wxyz_to_R(pay_q)
    rel_R = hand_R.T @ pay_R
    rel_t = hand_R.T @ (np.asarray(pay_t, dtype=float) - hand_t)
    x, y, z, w = matrix_to_quaternion(rel_R)

    stage = omni.usd.get_context().get_stage()
    joint = UsdPhysics.FixedJoint.Define(stage, _GRASP_JOINT_PATH)
    joint.CreateBody0Rel().SetTargets([world.hand_prim_path])
    joint.CreateBody1Rel().SetTargets([prim_path])
    joint.CreateLocalPos0Attr().Set(Gf.Vec3f(float(rel_t[0]), float(rel_t[1]), float(rel_t[2])))
    joint.CreateLocalRot0Attr().Set(Gf.Quatf(float(w), float(x), float(y), float(z)))
    joint.CreateLocalPos1Attr().Set(Gf.Vec3f(0.0, 0.0, 0.0))
    joint.CreateLocalRot1Attr().Set(Gf.Quatf(1.0, 0.0, 0.0, 0.0))
    return _GRASP_JOINT_PATH


def detach(world: IsaacWorld, constraint_id, body, hook: StepHook = None) -> None:
    """Drop the grasp joint, restore contacts, open the fingers."""
    import omni.usd
    stage = omni.usd.get_context().get_stage()
    if constraint_id and stage.GetPrimAtPath(constraint_id).IsValid():
        stage.RemovePrim(constraint_id)
    if body is not None:
        _set_robot_collision(world, _payload(world, body)[1], True)
    set_fingers(world, FINGER_OPEN, steps=30, hook=hook)


# --- pick / place ------------------------------------------------------------
def execute_pick(world: IsaacWorld, pose: LabwarePose, body: int,
                 xy_offset=(0.0, 0.0), yaw_offset: float = 0.0,
                 hook: StepHook = None) -> GraspResult:
    _, _, yaw = pose.euler
    grasp_yaw = ((yaw + yaw_offset + math.pi / 2) % math.pi) - math.pi / 2
    orn_R = _down_R(grasp_yaw)

    cx, cy, cz = pose.translation
    tx, ty = cx + xy_offset[0], cy + xy_offset[1]
    top = WORKSPACE.table_height
    half_h = LABWARE[pose.key].size[2] / 2.0 if pose.key in LABWARE else 0.0
    pre = (tx, ty, top + APPROACH_CLEARANCE)
    grasp = (tx, ty, cz + half_h + 0.01)

    set_fingers(world, FINGER_OPEN, steps=30, hook=hook)
    move_to(world, pre, orn_R, hook=hook)

    # Suspend robot<->payload contacts BEFORE descending: SBS labware (85.5 mm)
    # is wider than the finger span (80 mm), so even open fingers interpenetrate
    # its sides, and PhysX's stiff drives resolve that by firing the payload
    # across the bench (PyBullet's softer solver merely pinched it). The
    # constraint is the grip; every non-attached exit re-enables contacts.
    obj, payload_path = _payload(world, body)
    _set_robot_collision(world, payload_path, False)
    move_to(world, grasp, orn_R, hook=hook)

    obj_pos = np.asarray(obj.get_world_pose()[0], dtype=float)
    xy_err = float(np.linalg.norm(np.array([tx, ty]) - obj_pos[:2]))
    ee = ee_position(world)
    ee_xy_err = float(np.linalg.norm(ee[:2] - np.array([tx, ty])))
    reached = bool(ee_xy_err <= 0.02 and abs(float(ee[2]) - grasp[2]) <= 0.03)

    set_fingers(world, FINGER_CLOSED, steps=60, hook=hook)

    constraint_id = None
    attached = bool(xy_err <= GRASP_XY_TOLERANCE and reached)
    if attached:
        constraint_id = _attach(world, body)
    move_to(world, pre, orn_R, hook=hook)
    if not attached:
        _set_robot_collision(world, payload_path, True)
    return GraspResult(attached=attached, constraint_id=constraint_id,
                       target_xy_error=xy_err, ee_xy_error=ee_xy_err)


def execute_place(world: IsaacWorld, dest_pose: LabwarePose, body: int,
                  constraint_id, release_z: float | None = None,
                  hook: StepHook = None) -> None:
    import omni.usd
    dx, dy, _ = dest_pose.translation
    top = WORKSPACE.table_height
    orn_R = _down_R(0.0)

    move_to(world, (dx, dy, TRANSIT_HEIGHT), orn_R, hook=hook)
    move_to(world, (dx, dy, top + APPROACH_CLEARANCE + 0.05), orn_R, hook=hook)
    if release_z is not None:
        move_to(world, (dx, dy, max(release_z, top + 0.02)), orn_R, hook=hook)
    stage = omni.usd.get_context().get_stage()
    if constraint_id and stage.GetPrimAtPath(constraint_id).IsValid():
        stage.RemovePrim(constraint_id)
    set_fingers(world, FINGER_OPEN, steps=60, hook=hook)
    move_to(world, (dx, dy, TRANSIT_HEIGHT), orn_R, hook=hook)
    if body is not None:
        _set_robot_collision(world, _payload(world, body)[1], True)
