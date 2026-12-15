"""Detachable parts across instrument families: release → independent motion."""
from __future__ import annotations

import pytest

pytest.importorskip("pybullet")


import pybullet as p

from biospatial_os.sim.lab_room import build_lab_room


def test_many_families_have_welded_parts():
    room = build_lab_room(gui=False, seed=3, place_instruments=True)
    try:
        part_keys = [k for k in room.tool_constraints if "__" in k]
        families_hit = {k.split("__", 1)[0] for k in part_keys}
        # At least several distinct instruments got removable parts
        assert len(part_keys) >= 15, (len(part_keys), list(part_keys)[:8])
        assert len(families_hit) >= 5, families_hit

        # Release one lid / plate / bucket if present and shove
        candidates = [
            k for k in part_keys
            if k.endswith("__lid") or k.endswith("__plate") or k.endswith("__bucket_0")
            or k.endswith("__boat") or k.endswith("__cryobox")
        ]
        assert candidates, part_keys[:10]
        key = candidates[0]
        assert room.release_tool(key)
        body = room.bodies[key]
        p0, _ = p.getBasePositionAndOrientation(body)
        p.applyExternalForce(body, -1, [18.0, 0.0, 5.0], p0, p.WORLD_FRAME)
        for _ in range(100):
            room.step(1)
        p1, _ = p.getBasePositionAndOrientation(body)
        assert abs(p1[0] - p0[0]) + abs(p1[1] - p0[1]) + abs(p1[2] - p0[2]) > 0.01
    finally:
        room.disconnect()


def test_centrifuge_has_lid_and_buckets_when_present():
    room = build_lab_room(gui=False, seed=3, place_instruments=True)
    try:
        if "centrifuge_benchtop_4bucket" not in room.bodies:
            return
        assert "centrifuge_benchtop_4bucket__lid" in room.tool_constraints
        assert "centrifuge_benchtop_4bucket__bucket_0" in room.tool_constraints
    finally:
        room.disconnect()
