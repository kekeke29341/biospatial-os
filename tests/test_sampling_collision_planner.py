"""Unit tests for E3' SamplingCollisionPlanner + registry (no long benches)."""
from __future__ import annotations

import pytest

pytest.importorskip("pybullet")


import pybullet as p
import pytest

from biospatial_os.motion import planner as default_planner
from biospatial_os.motion import planner_registry as reg
from biospatial_os.motion import sampling_collision_planner as scp
from biospatial_os.sim.world import build_world


def test_registry_default_and_sampling_aliases():
    assert reg.resolve_planner_module_path("default").endswith(".planner")
    assert reg.resolve_planner_module_path(None).endswith(".planner")
    assert reg.is_sampling_planner(name="sampling")
    assert reg.is_sampling_planner(name="e3prime")
    mod = reg.resolve_planner("sampling")
    assert getattr(mod, "PLANNER_ID") == "sampling_collision"
    assert reg.resolve_planner_module_path("ik").endswith(".planner")
    assert callable(getattr(default_planner, "execute_pick"))


def test_registry_env_override(monkeypatch):
    monkeypatch.setenv(reg.ENV_VAR, "sampling")
    assert reg.normalize_planner_name(None) == "sampling"
    monkeypatch.delenv(reg.ENV_VAR, raising=False)
    assert reg.normalize_planner_name(None) == "default"


def test_registry_unknown_raises():
    with pytest.raises(ValueError, match="unknown planner"):
        reg.resolve_planner("moveit2")


def test_config_penetrates_detects_box_overlap():
    world = build_world(gui=False, seed=0, clutter_boxes=0, min_sep=0.14)
    try:
        scp.reset_metrics()
        ee = scp.ee_position(world)
        half = [0.08, 0.08, 0.08]
        col = p.createCollisionShape(p.GEOM_BOX, halfExtents=half)
        vis = p.createVisualShape(
            p.GEOM_BOX, halfExtents=half, rgbaColor=[1, 0, 0, 0.3],
        )
        blocker = p.createMultiBody(
            0.0, col, vis, [float(ee[0]), float(ee[1]), float(ee[2])],
        )
        world.bodies["blocker"] = blocker
        assert scp.config_penetrates(world, None), "box on EE must penetrate"
    finally:
        world.disconnect()


def test_plan_rejects_buried_goal_configs_and_tracks_time():
    world = build_world(gui=False, seed=1, clutter_boxes=0)
    try:
        scp.reset_metrics()
        # Wall that blankets the reachable bench so no clear goal sample exists.
        half = [0.55, 0.55, 0.45]
        col = p.createCollisionShape(p.GEOM_BOX, halfExtents=half)
        vis = p.createVisualShape(
            p.GEOM_BOX, halfExtents=half, rgbaColor=[0.8, 0.2, 0.2, 0.4],
        )
        blocker = p.createMultiBody(0.0, col, vis, [0.45, 0.0, 0.55])
        world.bodies["blocker"] = blocker

        orn = scp._down_orientation(0.0)
        buried = (0.45, 0.0, 0.55)
        q_buried = list(scp._ik(world, buried, orn))[: len(world.arm_joints)]
        assert scp.config_penetrates(world, q_buried)

        path = scp.plan_collision_free_q(world, buried, orn, seed=0)
        assert path is None
        snap = scp.snapshot_metrics()
        assert snap["rejected_paths"] >= 1
        assert snap["plan_time_total_s"] >= 0.0
        assert len(snap["plan_times_s"]) >= 1
    finally:
        world.disconnect()


def test_clear_pregrasp_plans_accepted():
    world = build_world(gui=False, seed=2, clutter_boxes=0, min_sep=0.18)
    try:
        scp.reset_metrics()
        plate = world.bodies["well_plate"]
        pos, _ = p.getBasePositionAndOrientation(plate)
        pre = (float(pos[0]), float(pos[1]), 0.75)
        orn = scp._down_orientation(0.0)
        path = scp.plan_collision_free_q(
            world, pre, orn, ignore=(plate,), seed=0,
        )
        assert path is not None and len(path) >= 1
        snap = scp.snapshot_metrics()
        assert snap["accepted_paths"] >= 1
        assert snap["execution_penetrations"] == 0
    finally:
        world.disconnect()


def test_public_surface_matches_default():
    needed = {
        "move_to", "set_fingers", "ee_position", "execute_pick",
        "execute_place", "go_home", "go_park", "detach",
    }
    for name in needed:
        assert callable(getattr(scp, name))
        assert callable(getattr(default_planner, name))
