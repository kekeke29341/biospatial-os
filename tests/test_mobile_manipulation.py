"""PyBullet integration tests for the mobile manipulator (room-scale).

These exercise physics, not bookkeeping: the base is driven through a
force-limited constraint, so a wall really stops it, and success requires the
plate to physically end up on the centrifuge (scored from ground truth only
after the run).
"""
from __future__ import annotations

import math

import numpy as np
import pytest

p = pytest.importorskip("pybullet")

from biospatial_os.config import SIM  # noqa: E402
from biospatial_os.nav.navigator import Navigator  # noqa: E402
from biospatial_os.nav.occupancy import from_pybullet  # noqa: E402
from biospatial_os.sim.mobile_base import spawn_mobile_manipulator  # noqa: E402
from biospatial_os.sim.mobile_lab import ROOM_BOUNDS, build_mobile_lab  # noqa: E402


@pytest.fixture
def empty_world():
    cid = p.connect(p.DIRECT)
    import pybullet_data
    p.setAdditionalSearchPath(pybullet_data.getDataPath())
    p.setGravity(0, 0, SIM.gravity)
    p.setTimeStep(SIM.timestep)
    plane = p.loadURDF("plane.urdf")
    yield plane
    p.disconnect(cid)


def test_base_is_physically_blocked_by_wall(empty_world):
    """Driving straight into a wall must stop the base and register contact
    (no teleporting through obstacles)."""
    wall = p.createMultiBody(0, p.createCollisionShape(p.GEOM_BOX, halfExtents=[0.05, 1.0, 0.5]),
                             -1, [1.0, 0.0, 0.5])
    mm = spawn_mobile_manipulator((0.0, 0.0), 0.0, floor_ids={empty_world})
    for _ in range(int(4.0 / SIM.timestep)):
        mm.drive(0.5, 0.0, 0.0, SIM.timestep)
        p.stepSimulation()
        mm.record_contacts()
    xy, _ = mm.pose()
    assert xy[0] < 1.0 - 0.05 - mm.geom.half_length + 0.02, xy   # did not pass the wall
    assert mm.collision_steps > 0
    assert wall in {b for _, b in mm.contact_log}


def test_navigator_drives_around_obstacle(empty_world):
    p.createMultiBody(0, p.createCollisionShape(p.GEOM_BOX, halfExtents=[0.1, 1.0, 0.5]),
                      -1, [1.5, 0.0, 0.5])
    mm = spawn_mobile_manipulator((0.0, 0.0), 0.0, floor_ids={empty_world})
    bounds = (-2.0, 4.0, -2.5, 2.5)
    nav = Navigator(mm, bounds, dt=SIM.timestep, step=p.stepSimulation,
                    map_builder=lambda ex: from_pybullet(bounds, exclude=ex))
    res = nav.go_to(3.0, 0.0, math.pi / 2)
    assert res.success, res
    assert res.collision_steps == 0
    assert res.final_err_xy_m < 0.02 and res.final_err_yaw_rad < math.radians(2)
    assert res.path_length_m > 3.0     # had to go around the obstacle


def test_tuck_pose_stays_inside_nav_footprint(empty_world):
    """The carry/look posture must not overhang the footprint the planner
    inflates the map by — an overhanging hand hits bench equipment when
    docked even though the base itself is clear."""
    mm = spawn_mobile_manipulator((0.0, 0.0), 0.0, floor_ids={empty_world})
    for _ in range(int(3.0 / SIM.timestep)):   # motors reach the tuck under gravity
        mm.hold()
        p.stepSimulation()
    r = mm.geom.radius
    for j in range(-1, p.getNumJoints(mm.arm)):
        lo, hi = p.getAABB(mm.arm, j)
        assert max(abs(lo[0]), abs(hi[0])) <= r, (j, lo, hi)
        assert max(abs(lo[1]), abs(hi[1])) <= r, (j, lo, hi)
    hand_fwd = max(p.getAABB(mm.arm, j)[1][0] for j in range(7, p.getNumJoints(mm.arm)))
    assert hand_fwd <= mm.geom.half_length    # hand over the base, not the bench


def test_mast_camera_ducks_under_overhead_shelf(empty_world):
    """A shelf over the work area must lower the mast (and the snap must
    return — geometry a few cm from the eye used to hang TinyRenderer)."""
    from biospatial_os.config import WORKSPACE
    from biospatial_os.sim.mobile_base import RobotMastCamera
    mm = spawn_mobile_manipulator((0.0, 0.0), 0.0, floor_ids={empty_world})
    cam = RobotMastCamera(mm)
    top = WORKSPACE.table_height
    # no overhead structure: nominal height (up to a few mm of face-plane nudge)
    assert cam.eye_height() == pytest.approx(top + cam.height_above, abs=0.02)
    c = cam.center()
    shelf_z = top + cam.height_above - 0.05          # just below the nominal eye
    p.createMultiBody(0, p.createCollisionShape(p.GEOM_BOX, halfExtents=[1.0, 0.15, 0.01]),
                      p.createVisualShape(p.GEOM_BOX, halfExtents=[1.0, 0.15, 0.01]),
                      [c[0], c[1], shelf_z + 0.01])
    z = cam.eye_height()
    assert z <= shelf_z - cam.OVERHEAD_CLEARANCE + 1e-6
    assert z >= top + cam.MIN_HEIGHT_ABOVE
    frame = cam.snap()
    assert frame.depth.shape == (frame.height, frame.width)


def test_mast_eye_avoids_faces_on_camera_plane(empty_world):
    """A face exactly at the nominal eye height (a partition top at 1.10 m,
    6.8 m away in the lab room) hung TinyRenderer (w == 0). The eye must move
    off that plane. Checked on eye_height() so a regression fails, not hangs."""
    from biospatial_os.config import WORKSPACE
    from biospatial_os.sim.mobile_base import RobotMastCamera
    mm = spawn_mobile_manipulator((0.0, 0.0), 0.0, floor_ids={empty_world})
    cam = RobotMastCamera(mm)
    nominal = WORKSPACE.table_height + cam.height_above
    c = cam.center()
    he = [0.03, 0.03, nominal / 2]                     # faucet-like post, top == eye
    p.createMultiBody(0, p.createCollisionShape(p.GEOM_BOX, halfExtents=he),
                      -1, [c[0] - 0.8, c[1], nominal / 2])
    z = cam.eye_height()
    assert abs(z - nominal) >= cam.PLANE_MARGIN - 1e-9
    assert z < nominal


def test_room_build_independent_of_python_hash_seed():
    """Same seed -> same room in every process. ``hash(str)`` is salted per
    process; a fridge-door seed derived from it made benchmark seeds
    irreproducible (same seed passed in one run, failed in another)."""
    import os
    import subprocess
    import sys
    code = ("import pybullet as p; from biospatial_os.sim.mobile_lab import build_mobile_lab;"
            "build_mobile_lab(seed=3);"
            "print(repr(round(sum(sum(p.getBasePositionAndOrientation(b)[0]) + sum(p.getBasePositionAndOrientation(b)[1])"
            " for b in range(p.getNumBodies())), 9)))")
    outs = []
    for hs in ("0", "12345"):
        env = dict(os.environ, PYTHONHASHSEED=hs)
        r = subprocess.run([sys.executable, "-c", code], env=env, capture_output=True,
                           text=True, timeout=300, cwd=str(__import__("pathlib").Path(__file__).resolve().parents[1]))
        assert r.returncode == 0, r.stderr[-2000:]
        outs.append(r.stdout.strip().splitlines()[-1])
    assert outs[0] == outs[1]


@pytest.mark.slow
def test_mobile_plate_to_centrifuge_end_to_end():
    from biospatial_os.app.run_mobile_demo import build_stack
    from biospatial_os.compliance.audit import AuditLog
    from biospatial_os.protocol import parser

    lab = build_mobile_lab(seed=7)
    try:
        orch, nav, _ = build_stack(lab, AuditLog(None), 7)
        graph = parser.parse("Take the 96-well plate to the centrifuge", prefer_claude=False)
        res = orch.run(graph)
        assert res.success, res.primitives
        assert lab.robot.collision_steps == 0          # no contact while driving
        plate = lab.world.get_pose("well_plate")[0]
        cfg = lab.world.get_pose("centrifuge")[0]
        assert np.linalg.norm(plate[:2] - cfg[:2]) < 0.06
        assert plate[2] > cfg[2]                       # resting on top of it
    finally:
        lab.world.disconnect()
