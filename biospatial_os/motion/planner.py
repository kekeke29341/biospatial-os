"""IK-based pick-and-place primitives for the Franka Panda.

This is the MVP stand-in for MoveIt 2: instead of a full OMPL/STOMP planner we use
PyBullet inverse kinematics with an approach/retreat waypoint scheme that keeps a
safe clearance above the bench (collision avoidance by construction). The grasp
itself is realised with a fixed constraint once the tool is aligned with the
object's estimated 6DoF pose — a reliable stand-in for a force-closure grasp.
"""
from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Callable

import numpy as np
import pybullet as p

from ..config import LABWARE, SIM, WORKSPACE
from ..interfaces.messages import LabwarePose
from ..sim.world import World, FINGER_OPEN, FINGER_CLOSED

StepHook = Callable[[], None] | None

# Clearance above the bench top for pre-grasp / transit waypoints.
APPROACH_CLEARANCE = 0.18
TRANSIT_HEIGHT = WORKSPACE.table_height + 0.35
GRASP_XY_TOLERANCE = 0.03  # m: tool must land this close to the object centre


def _down_orientation(yaw: float):
    """Tool pointing straight down, rotated by `yaw` about world z."""
    return p.getQuaternionFromEuler([math.pi, 0.0, yaw])


def _ik(world: World, pos, orn):
    return p.calculateInverseKinematics(
        world.robot, world.ee_link, list(pos), list(orn),
        maxNumIterations=200, residualThreshold=1e-4,
    )


def _run(steps: int, hook: StepHook):
    for _ in range(steps):
        p.stepSimulation()
        if hook is not None:
            hook()


def move_to(world: World, pos, orn, steps: int | None = None, hook: StepHook = None,
            settle_tol: float = 0.005, max_rounds: int = 4):
    """Drive the arm so the end-effector reaches (pos, orn).

    Closed-loop kinematics: PyBullet IK is seeded from the current joint state,
    so a single solve from a distant configuration can settle centimetres off
    target — and a long base swing (park -> bench is up to ~3.3 rad) simply
    cannot finish inside one round's step budget at realistic joint speeds.
    After each round the actual EE position is measured; if outside
    `settle_tol`, IK is re-solved from the now-closer configuration and the
    drive repeated with a full budget, up to `max_rounds`.
    """
    n = steps if steps is not None else SIM.steps_per_action
    for _ in range(max_rounds):
        q = _ik(world, pos, orn)
        for i, j in enumerate(world.arm_joints):
            p.setJointMotorControl2(world.robot, j, p.POSITION_CONTROL,
                                    targetPosition=q[i], force=240, maxVelocity=2.0)
        _run(n, hook)
        err = float(np.linalg.norm(ee_position(world) - np.asarray(pos, dtype=float)))
        if err <= settle_tol:
            break


def set_fingers(world: World, opening: float, steps: int = 60, hook: StepHook = None):
    for j in world.finger_joints:
        p.setJointMotorControl2(world.robot, j, p.POSITION_CONTROL,
                                targetPosition=opening, force=60)
    _run(steps, hook)


def ee_position(world: World) -> np.ndarray:
    return np.asarray(p.getLinkState(world.robot, world.ee_link)[0], dtype=float)


# Gripper links whose contacts are suspended while a payload is constraint-held
# (hand, both fingers, grasp target).
GRIPPER_LINKS = (8, 9, 10, 11)


def _set_gripper_collision(world: World, body: int, enable: bool) -> None:
    for link in GRIPPER_LINKS:
        p.setCollisionFilterPair(world.robot, body, link, -1, 1 if enable else 0)


def _attach(world: World, body: int) -> int:
    """Fix the payload to the EE (the MVP's force-closure stand-in).

    While the constraint holds, gripper<->payload contacts are suspended: SBS
    labware (85.5 mm wide) is wider than the Panda's 80 mm finger span, so with
    contacts live the payload stays *wedged* between the open fingers after the
    constraint is removed — it never drops at release and gets batted across
    the bench by the retreating arm. The constraint is the grip; the contacts
    come back after release (see `execute_place`).
    """
    _set_gripper_collision(world, body, False)
    ee_pos, ee_orn = p.getLinkState(world.robot, world.ee_link)[:2]
    obj_pos, obj_orn = p.getBasePositionAndOrientation(body)
    inv_pos, inv_orn = p.invertTransform(ee_pos, ee_orn)
    rel_pos, rel_orn = p.multiplyTransforms(inv_pos, inv_orn, obj_pos, obj_orn)
    return p.createConstraint(
        world.robot, world.ee_link, body, -1, p.JOINT_FIXED,
        jointAxis=[0, 0, 0], parentFramePosition=list(rel_pos),
        childFramePosition=[0, 0, 0], parentFrameOrientation=list(rel_orn),
    )


from .types import GraspResult  # noqa: E402  (shared across planner backends)


def execute_pick(world: World, pose: LabwarePose, body: int,
                 xy_offset=(0.0, 0.0), yaw_offset: float = 0.0,
                 hook: StepHook = None) -> GraspResult:
    """Approach from above, close on the object, attach if aligned, and lift.

    `xy_offset` / `yaw_offset` let the recovery agent (or a demo perturbation)
    deliberately shift the grasp to model a miss.
    """
    _, _, yaw = pose.euler
    # A parallel gripper is itself 180-degree symmetric: fold the commanded yaw
    # into (-90, 90] so a flipped pose estimate never demands a wrist wind-up.
    grasp_yaw = ((yaw + yaw_offset + math.pi / 2) % math.pi) - math.pi / 2
    orn = _down_orientation(grasp_yaw)

    cx, cy, cz = pose.translation
    tx, ty = cx + xy_offset[0], cy + xy_offset[1]
    top = WORKSPACE.table_height
    pre = (tx, ty, top + APPROACH_CLEARANCE)
    # Grasp with the EE just above the object's TOP surface. With a pose that
    # names the true centre, centre+1 cm would bury the tool a full half-height
    # deep — for a plate that is 11 mm lower, brushing the Panda's base plane
    # where IK strains to converge (seed-dependent ~3 cm residuals).
    # Prefer live world specs so consumables (pipettes, Kimwipes, …) grasp correctly.
    spec = world.specs.get(pose.key) or LABWARE.get(pose.key)
    half_h = float(spec.size[2]) / 2.0 if spec is not None else 0.0
    grasp = (tx, ty, cz + half_h + 0.01)

    set_fingers(world, FINGER_OPEN, steps=30, hook=hook)
    move_to(world, pre, orn, hook=hook)
    move_to(world, grasp, orn, hook=hook)

    # Grasp quality has two gates: the *aim* (commanded grasp point vs the
    # object's true centre — perception error plus any deliberate perturbation)
    # and the *reach* (did the EE actually arrive at the commanded point). The
    # second gate matters: attaching after a failed approach would tether the
    # payload to a wrist half a metre away and drag it across the bench.
    obj_pos = np.asarray(p.getBasePositionAndOrientation(body)[0])
    xy_err = float(np.linalg.norm(np.array([tx, ty]) - obj_pos[:2]))
    ee = ee_position(world)
    ee_xy_err = float(np.linalg.norm(ee[:2] - np.array([tx, ty])))
    reached = bool(ee_xy_err <= 0.02 and abs(float(ee[2]) - grasp[2]) <= 0.03)

    set_fingers(world, FINGER_CLOSED, steps=60, hook=hook)

    constraint_id = None
    attached = bool(xy_err <= GRASP_XY_TOLERANCE and reached)
    if attached:
        constraint_id = _attach(world, body)
    # Lift back to the approach height regardless (a miss simply lifts nothing).
    move_to(world, pre, orn, hook=hook)
    return GraspResult(attached=attached, constraint_id=constraint_id,
                       target_xy_error=xy_err, ee_xy_error=ee_xy_err)


def execute_place(world: World, dest_pose: LabwarePose, body: int,
                  constraint_id: int | None, release_z: float | None = None,
                  hook: StepHook = None) -> None:
    """Carry the held object over the destination, lower it, and release.

    `release_z` is the end-effector height at release; callers that know the
    destination's and payload's geometry pass a value just above the stack so the
    payload is set down gently instead of dropped (bio payloads slosh and crack).
    """
    dx, dy, _ = dest_pose.translation
    top = WORKSPACE.table_height

    transit = (dx, dy, TRANSIT_HEIGHT)
    over = (dx, dy, top + APPROACH_CLEARANCE + 0.05)
    # Align the payload with the destination instead of world-x: the grasp
    # folded the payload's yaw into the tool frame, so commanding the
    # destination's (180°-folded) yaw seats it square on a rotated rotor/deck.
    _, _, dyaw = dest_pose.euler
    orn = _down_orientation(((dyaw + math.pi / 2) % math.pi) - math.pi / 2)

    move_to(world, transit, orn, hook=hook)
    move_to(world, over, orn, hook=hook)
    if release_z is not None:
        move_to(world, (dx, dy, max(release_z, top + 0.02)), orn, hook=hook)
    if constraint_id is not None:
        p.removeConstraint(constraint_id)
    p.changeDynamics(body, -1, activationState=p.ACTIVATION_STATE_WAKE_UP)
    set_fingers(world, FINGER_OPEN, steps=60, hook=hook)
    # Retreat clear of the payload, then restore gripper<->payload contacts.
    move_to(world, (dx, dy, TRANSIT_HEIGHT), orn, hook=hook)
    _set_gripper_collision(world, body, True)


def _goto_joints(world: World, q: list[float], hook: StepHook = None):
    for i, j in enumerate(world.arm_joints):
        p.setJointMotorControl2(world.robot, j, p.POSITION_CONTROL,
                                targetPosition=q[i], force=240)
    _run(SIM.steps_per_action, hook)


def go_home(world: World, hook: StepHook = None):
    from ..sim.world import PANDA_REST
    _goto_joints(world, PANDA_REST, hook=hook)


def detach(world: World, constraint_id: int | None, body: int | None,
           hook: StepHook = None) -> None:
    """Cleanly let go of a constraint-held payload: drop the constraint, restore
    gripper<->payload contacts, and open the fingers."""
    if constraint_id is not None:
        p.removeConstraint(constraint_id)
    if body is not None:
        p.changeDynamics(body, -1, activationState=p.ACTIVATION_STATE_WAKE_UP)
        _set_gripper_collision(world, body, True)
    set_fingers(world, FINGER_OPEN, steps=30, hook=hook)


def go_park(world: World, hook: StepHook = None):
    """Swing the arm out of the top-down camera's line of sight (look-then-move).

    With the arm at rest it hangs *between* the camera and the bench, occluding
    whatever labware sits under it — the visible-point centroid then lands tens of
    millimetres off the true centre. Parking before every perception snap removes
    that systematic bias.
    """
    from ..sim.world import PANDA_PARK
    _goto_joints(world, PANDA_PARK, hook=hook)
