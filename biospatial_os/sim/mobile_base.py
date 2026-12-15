"""PyBullet mobile manipulator: a Franka Panda on a holonomic base.

The base is a rigid box driven through a *force-limited* world constraint: each
control step the constraint target is advanced by the commanded velocity, and
PyBullet's solver resolves contacts. If the base drives into a bench the
constraint cannot push through it — the base stops and the contact is counted
(no teleporting, so collisions are observable). The Panda is a floating-base
body welded on top of the base, so ``motion.planner`` (PyBullet IK in world
coordinates) works unchanged wherever the base is parked.

A mast-mounted RGB-D camera looks straight down at the work area ahead of the
arm, mirroring the bench ``TopDownCamera`` so the same perception stack runs
on board the robot.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field

import numpy as np
import pybullet as p

from ..config import TOP_DOWN_CAMERA, WORKSPACE
from ..interfaces.frame import Frame
from ..nav.docking import BaseGeometry
from .cameras import Camera
from .world import FINGER_OPEN, PANDA_ARM_JOINTS, PANDA_FINGER_JOINTS

# Arm folded over the base footprint for transit and looking. Solved by IK
# for the EE 0.10 m ahead of the base centre at z = 0.80 m, tool down, within
# joint limits: every link stays within +0.20 / -0.35 m of the base centre
# (inside the 0.35 m nav radius) and out of the mast camera's view. The
# previous tuck put the hand 0.46 m ahead of the base centre — 0.24 m past
# the bumper, over the bench edge when docked, where it hit equipment.
PANDA_TUCK = [0.0, -1.67, 0.0, -2.46, 0.0, 0.79, 0.79]

BASE_MASS = 80.0
GROUND_CLEARANCE = 0.02


@dataclass
class MobileManipulator:
    base: int
    arm: int
    geom: BaseGeometry
    drive_cid: int
    mount_cid: int
    base_z: float
    max_force: float = 6000.0
    # Integrated drive set-point (x, y, yaw); kept within a short leash of the
    # measured pose so a blocked base does not wind up and lunge when freed.
    _sp: np.ndarray = field(default_factory=lambda: np.zeros(3))
    ignore_contacts_with: set[int] = field(default_factory=set)
    # Payloads currently held: their contacts with the world count as robot
    # collisions (a plate clipping a bench while driving is a crash).
    carried: set[int] = field(default_factory=set)
    collision_steps: int = 0
    contact_log: list[tuple[int, int]] = field(default_factory=list)

    # ---- state --------------------------------------------------------------
    def pose(self) -> tuple[np.ndarray, float]:
        pos, orn = p.getBasePositionAndOrientation(self.base)
        return np.array(pos[:2]), float(p.getEulerFromQuaternion(orn)[2])

    def mount_xy(self) -> np.ndarray:
        xy, yaw = self.pose()
        return xy + self.geom.mount_offset * np.array([math.cos(yaw), math.sin(yaw)])

    # ---- actuation ----------------------------------------------------------
    def drive(self, vx: float, vy: float, wz: float, dt: float) -> None:
        """Advance the drive set-point by a world-frame velocity for one step."""
        xy, yaw = self.pose()
        sp = self._sp + np.array([vx * dt, vy * dt, wz * dt])
        # leash: never more than 2 cm / 3 deg ahead of the measured pose
        dxy = sp[:2] - xy
        n = float(np.linalg.norm(dxy))
        if n > 0.02:
            sp[:2] = xy + dxy / n * 0.02
        dyaw = (sp[2] - yaw + math.pi) % (2 * math.pi) - math.pi
        if abs(dyaw) > math.radians(3):
            sp[2] = yaw + math.copysign(math.radians(3), dyaw)
        self._sp = sp
        p.changeConstraint(
            self.drive_cid, [float(sp[0]), float(sp[1]), self.base_z],
            jointChildFrameOrientation=p.getQuaternionFromEuler([0, 0, float(sp[2])]),
            maxForce=self.max_force,
        )

    def hold(self) -> None:
        """Pin the set-point to the measured pose (stop)."""
        xy, yaw = self.pose()
        self._sp = np.array([xy[0], xy[1], yaw])
        self.drive(0.0, 0.0, 0.0, 0.0)

    def set_arm(self, q: list[float]) -> None:
        for j, qi in zip(PANDA_ARM_JOINTS, q):
            p.setJointMotorControl2(self.arm, j, p.POSITION_CONTROL, targetPosition=qi,
                                    force=240, maxVelocity=1.5)

    def clear_height(self, xy, radius: float = 0.30, margin: float = 0.10,
                     overhead_margin: float = 0.10) -> tuple[float, float]:
        """(z_clear, z_ceiling) around ``xy``: the height a held payload's
        underside must exceed to sweep over everything within ``radius``, and
        the underside of any overhead structure there. A 2.5D height map, the
        same information the occupancy grid takes from scene geometry (on a
        real robot: the mast depth camera)."""
        own = {self.base, self.arm} | self.carried
        top_floor = WORKSPACE.table_height
        z_clear, z_ceiling = top_floor, float("inf")
        for body, link in p.getOverlappingObjects(
                [xy[0] - radius, xy[1] - radius, 0.0],
                [xy[0] + radius, xy[1] + radius, 2.5]) or ():
            if body in own:
                continue
            lo, hi = p.getAABB(body, link)
            if lo[2] > top_floor + 0.55:          # shelf / lamp over the bench
                z_ceiling = min(z_ceiling, lo[2] - overhead_margin)
            else:
                z_clear = max(z_clear, hi[2] + margin)
        return z_clear, z_ceiling

    # ---- safety / metrics ---------------------------------------------------
    def contacts(self, ignore: set[int] | frozenset[int] = frozenset()) -> list[tuple[int, int]]:
        """(robot body, other body) pairs currently in contact, excluding the
        floor, the robot itself, anything in ``ignore_contacts_with`` and the
        per-call ``ignore`` set (e.g. the payload being grasped)."""
        out = []
        own = {self.base, self.arm} | self.carried
        for body in own:
            for c in p.getContactPoints(bodyA=body):
                other = c[2]
                if other in own or other in self.ignore_contacts_with or other in ignore:
                    continue
                out.append((body, other))
        return out

    def record_contacts(self) -> int:
        cs = self.contacts()
        if cs:
            self.collision_steps += 1
            self.contact_log.extend(cs[:4])
        return len(cs)


def spawn_mobile_manipulator(xy, yaw: float = 0.0,
                             geom: BaseGeometry | None = None,
                             floor_ids: set[int] | None = None) -> MobileManipulator:
    """Spawn base + Panda at ``xy``; the base top is flush with bench height so
    the arm sees benches exactly like the canonical bench-mounted setup."""
    geom = geom or BaseGeometry()
    top = WORKSPACE.table_height
    h = top - GROUND_CLEARANCE
    half = [geom.half_length, geom.half_width, h / 2]
    base_z = GROUND_CLEARANCE + h / 2
    col = p.createCollisionShape(p.GEOM_BOX, halfExtents=half)
    vis = p.createVisualShape(p.GEOM_BOX, halfExtents=half, rgbaColor=[0.20, 0.22, 0.26, 1.0])
    orn = p.getQuaternionFromEuler([0, 0, yaw])
    base = p.createMultiBody(BASE_MASS, col, vis, [xy[0], xy[1], base_z], orn)
    p.changeDynamics(base, -1, lateralFriction=0.6)

    fwd = np.array([math.cos(yaw), math.sin(yaw)])
    mount = np.asarray(xy, dtype=float)[:2] + geom.mount_offset * fwd
    arm = p.loadURDF("franka_panda/panda.urdf",
                     basePosition=[mount[0], mount[1], top], baseOrientation=orn,
                     useFixedBase=False)
    for j, q in zip(PANDA_ARM_JOINTS, PANDA_TUCK):
        p.resetJointState(arm, j, q)
    for j in PANDA_FINGER_JOINTS:
        p.resetJointState(arm, j, FINGER_OPEN)

    mount_cid = p.createConstraint(
        base, -1, arm, -1, p.JOINT_FIXED, [0, 0, 0],
        parentFramePosition=[geom.mount_offset, 0, h / 2], childFramePosition=[0, 0, 0])
    p.changeConstraint(mount_cid, maxForce=1e5)
    for link in range(-1, p.getNumJoints(arm)):
        if link <= 1:
            p.setCollisionFilterPair(base, arm, -1, link, 0)

    drive_cid = p.createConstraint(base, -1, -1, -1, p.JOINT_FIXED, [0, 0, 0],
                                   [0, 0, 0], [xy[0], xy[1], base_z])
    mm = MobileManipulator(base=base, arm=arm, geom=geom, drive_cid=drive_cid,
                           mount_cid=mount_cid, base_z=base_z)
    mm.ignore_contacts_with = set(floor_ids or ())
    mm._sp = np.array([xy[0], xy[1], yaw])
    mm.drive(0, 0, 0, 0)
    mm.set_arm(PANDA_TUCK)
    return mm


class RobotMastCamera(Camera):
    """Top-down RGB-D camera on a mast, centred ``look_ahead`` metres in front
    of the arm mount — the bench ``TopDownCamera`` carried by the robot."""

    def __init__(self, robot: MobileManipulator, look_ahead: float = 0.42,
                 height_above: float = 0.80, renderer: int | None = None):
        super().__init__(TOP_DOWN_CAMERA, renderer=renderer)
        self.robot = robot
        self.look_ahead = look_ahead
        self.height_above = height_above

    def center(self) -> np.ndarray:
        xy, yaw = self.robot.pose()
        return self.robot.mount_xy() + self.look_ahead * np.array([math.cos(yaw), math.sin(yaw)])

    # The mast telescopes down under overhead structure (reagent shelves over
    # a bench) — a camera cannot sit inside a shelf, and from above it the
    # shelf hides the bench. The eye height also must not coincide with a
    # horizontal face *anywhere in the room*: a vertex exactly on the camera
    # plane has clip-space w == 0 and PyBullet's TinyRenderer (no near-plane
    # clipping) loops forever inside getCameraImage. Authored scenery uses
    # round heights — a partition 6.8 m away topped out at exactly 1.10 m ==
    # the nominal eye — and this hung runs in practice. Offsets of 1e-5 m
    # already avoid it, so a 2 mm margin costs no field of view.
    OVERHEAD_CLEARANCE = 0.12   # keep the eye this far below overhead geometry
    MIN_HEIGHT_ABOVE = 0.40     # lowest the mast goes (above the bench top)
    PROBE_HALF_XY = 0.40        # column checked for overhead structure
    PLANE_PROBE_XY = 30.0       # whole room: far geometry triggers it too
    PLANE_MARGIN = 0.002        # min |eye z - any horizontal AABB face|
    PLANE_STEP = 0.003

    def eye_height(self, c=None) -> float:
        """Eye z: nominal mast height, lowered below overhead structure over
        the work area, then nudged down until no AABB face in the room lies
        within ``PLANE_MARGIN`` of the eye plane.

        "Overhead" means a body whose underside is higher than the mast can
        duck (bench top + ``MIN_HEIGHT_ABOVE`` + clearance): instrument lids or
        buckets standing on the bench are scene to be seen, not a ceiling."""
        c = self.center() if c is None else c
        top = WORKSPACE.table_height
        z = top + self.height_above
        floor_z = top + self.MIN_HEIGHT_ABOVE
        own = {self.robot.base, self.robot.arm} | self.robot.carried
        r = self.PROBE_HALF_XY
        for body, link in p.getOverlappingObjects(
                [c[0] - r, c[1] - r, floor_z], [c[0] + r, c[1] + r, z + 0.5]) or ():
            if body in own:
                continue
            a_lo, _ = p.getAABB(body, link)
            if a_lo[2] > floor_z + self.OVERHEAD_CLEARANCE:
                z = min(z, a_lo[2] - self.OVERHEAD_CLEARANCE)
        z = max(z, floor_z)
        R = self.PLANE_PROBE_XY
        faces = []
        for body, link in p.getOverlappingObjects(
                [c[0] - R, c[1] - R, floor_z - 0.1], [c[0] + R, c[1] + R, z + 0.1]) or ():
            a_lo, a_hi = p.getAABB(body, link)
            faces += [a_lo[2], a_hi[2]]
        faces = np.asarray(faces)
        while faces.size and np.any(np.abs(faces - z) < self.PLANE_MARGIN) and z > floor_z:
            z -= self.PLANE_STEP
        return float(z)

    def snap(self) -> Frame:
        c = self.center()
        top = WORKSPACE.table_height
        _, yaw = self.robot.pose()
        up = (math.cos(yaw), math.sin(yaw), 0.0)
        return self.capture(eye=(c[0], c[1], self.eye_height(c)),
                            target=(c[0], c[1], top), up=up)
