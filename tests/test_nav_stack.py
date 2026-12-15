"""Simulator-free tests for the room-scale navigation stack."""
from __future__ import annotations

import math

import numpy as np
import pytest

from biospatial_os.nav.controller import ControllerParams, PathFollower
from biospatial_os.nav.docking import BaseGeometry, dock_candidates, footprint_free
from biospatial_os.nav.global_planner import NoPathError, path_length, plan_path
from biospatial_os.nav.occupancy import from_boxes

BOUNDS = (0.0, 6.0, 0.0, 4.0)


def _room_with_wall(gap: bool = True):
    """6x4 m room, a wall at x=3 with (optionally) a 1 m doorway at y in [1.5, 2.5]."""
    boxes = [((2.9, 0.0, 0.0), (3.1, 1.5, 2.0))]
    boxes.append(((2.9, 2.5, 0.0), (3.1, 4.0, 2.0)) if gap
                 else ((2.9, 1.5, 0.0), (3.1, 4.0, 2.0)))
    boxes.append(((0.0, 0.0, -0.1), (6.0, 4.0, 0.0)))    # floor: below the band
    boxes.append(((0.0, 0.0, 2.6), (6.0, 4.0, 2.7)))     # ceiling light: above
    return from_boxes(boxes, BOUNDS, resolution=0.05)


def test_height_band_ignores_floor_and_ceiling():
    g = _room_with_wall()
    assert g.is_free((1.0, 1.0)) and g.is_free((5.0, 3.0))
    assert not g.is_free((3.0, 0.5))


def test_inflation_closes_narrow_doorway():
    g = _room_with_wall()
    assert g.inflated(0.30).is_free((3.0, 2.0))       # 1.0 m door, 0.6 m robot
    assert not g.inflated(0.55).is_free((3.0, 2.0))   # 1.1 m robot cannot pass


def test_astar_routes_through_doorway():
    raw = _room_with_wall()
    free = raw.inflated(0.3)
    path = plan_path(free, (1.0, 0.5), (5.0, 0.5), clearance=raw.distance_field())
    assert np.allclose(path[0], (1.0, 0.5)) and np.allclose(path[-1], (5.0, 0.5))
    # must pass through the doorway band, and every segment must be free
    assert any(1.5 < p[1] < 2.5 for p in path)
    for a, b in zip(path, path[1:]):
        assert free.segment_free(a, b)
    assert path_length(path) < 8.0


def test_no_path_when_wall_closed():
    free = _room_with_wall(gap=False).inflated(0.3)
    with pytest.raises(NoPathError):
        plan_path(free, (1.0, 0.5), (5.0, 0.5))


def test_dock_pose_faces_target_and_is_free():
    # a bench along y in [3.0, 3.75] spanning x 1..5; target on the bench
    raw = from_boxes([((1.0, 3.0, 0.0), (5.0, 3.75, 0.30))], BOUNDS, 0.05)
    geom = BaseGeometry()
    free = raw.inflated(geom.radius)
    target = (3.0, 3.25)
    cands = dock_candidates(target, free, raw.distance_field(), geom)
    assert cands, "no dock pose"
    best = cands[0]
    assert free.is_free(best.xy)
    assert best.y < 3.0                         # approached from the open side
    mount = best.xy + geom.mount_offset * np.array([math.cos(best.yaw), math.sin(best.yaw)])
    assert 0.30 <= float(np.linalg.norm(mount - np.array(target))) <= 0.70
    to_target = math.atan2(target[1] - best.y, target[0] - best.x)
    assert abs((to_target - best.yaw + math.pi) % (2 * math.pi) - math.pi) < 0.05


def test_rect_footprint_docks_closer_than_circle():
    """A plate 0.43 m deep on a 0.75 m bench: the circle-inflated check
    cannot get the arm within 0.70 m (it failed in the room benchmark), the
    oriented footprint can — and it still refuses to overlap the bench."""
    raw = from_boxes([((1.0, 3.0, 0.0), (5.0, 3.75, 0.30))], BOUNDS, 0.05)
    geom = BaseGeometry()
    free = raw.inflated(geom.radius)
    target = (3.0, 3.43)
    assert not dock_candidates(target, free, raw.distance_field(), geom)
    cands = dock_candidates(target, free, raw.distance_field(), geom, raw_grid=raw)
    assert cands and cands[0].reach <= 0.62
    best = cands[0]
    assert footprint_free(raw, best.x, best.y, best.yaw, geom)
    assert best.y + geom.half_length <= 3.0          # bumper short of the bench edge
    assert not footprint_free(raw, best.x, 3.0 - geom.half_length + 0.03, best.yaw, geom)


def test_controller_single_point_path_only_turns():
    """Already at the dock xy (path = [goal]): must not crash (it did,
    IndexError in _carrot) and must only rotate toward the goal yaw."""
    f = PathFollower([np.array([1.0, 1.0])], goal_yaw=1.0)
    vx, vy, wz = f.command((1.0 + 0.03, 1.0), 0.0, 1 / 240)
    assert abs(vx) < 0.01 and abs(vy) < 0.01 and wz > 0


def test_controller_tracks_path_to_tolerance():
    raw = _room_with_wall()
    free = raw.inflated(0.3)
    path = plan_path(free, (1.0, 0.5), (5.0, 0.6), clearance=raw.distance_field())
    f = PathFollower(path, goal_yaw=math.pi / 2, params=ControllerParams())
    xy, yaw, dt = np.array([1.0, 0.5]), 0.0, 1 / 60
    vmax_seen = 0.0
    for _ in range(int(60 / dt)):
        if f.done(xy, yaw):
            break
        vx, vy, wz = f.command(xy, yaw, dt)
        vmax_seen = max(vmax_seen, math.hypot(vx, vy))
        xy = xy + np.array([vx, vy]) * dt
        yaw += wz * dt
        assert free.is_free(xy) or raw.is_free(xy)
    assert f.done(xy, yaw), (xy, yaw)
    assert vmax_seen <= ControllerParams().v_max + 1e-9
