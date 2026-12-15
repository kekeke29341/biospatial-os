"""Bench consumables must be dynamic (mass>0) and move under impulse."""
from __future__ import annotations

import pytest

pytest.importorskip("pybullet")


import pybullet as p

from biospatial_os.sim.bench_tools import BENCH_ESSENTIALS
from biospatial_os.sim.lab_room import build_lab_room


def test_essentials_and_tools_have_mass_and_move():
    room = build_lab_room(gui=False, seed=3, place_instruments=True)
    try:
        # Catalog essentials on prep are dynamic
        for iid in ("kimwipe_dispenser", "multichannel_pipette_stand", "parafilm_dispenser"):
            assert iid in room.bodies, iid
            mass = p.getDynamicsInfo(room.bodies[iid], -1)[0]
            assert mass > 0.0, (iid, mass)

        # Scattered physical tools
        tool_keys = [k for k in room.bodies if "_kimwipe" in k or "_tipbox" in k
                     or "_pipette_stand" in k or "_etoh" in k or "_pipette_loose" in k]
        assert len(tool_keys) >= 8, tool_keys

        # Impulse a Kimwipe box — must translate
        kim = next(k for k in tool_keys if k.endswith("_kimwipe"))
        bid = room.bodies[kim]
        assert p.getDynamicsInfo(bid, -1)[0] > 0.0
        pos0, _ = p.getBasePositionAndOrientation(bid)
        p.applyExternalForce(bid, -1, [25.0, 0.0, 0.0], pos0, p.WORLD_FRAME)
        for _ in range(120):
            room.step(1)
        pos1, _ = p.getBasePositionAndOrientation(bid)
        dx = abs(pos1[0] - pos0[0]) + abs(pos1[1] - pos0[1])
        assert dx > 0.01, (kim, dx, pos0, pos1)

        # Loose pipette also moves
        loose = next(k for k in tool_keys if k.endswith("_pipette_loose"))
        bid = room.bodies[loose]
        pos0, _ = p.getBasePositionAndOrientation(bid)
        p.applyExternalForce(bid, -1, [0.0, 15.0, 0.0], pos0, p.WORLD_FRAME)
        for _ in range(120):
            room.step(1)
        pos1, _ = p.getBasePositionAndOrientation(bid)
        assert abs(pos1[1] - pos0[1]) + abs(pos1[0] - pos0[0]) > 0.01
    finally:
        room.disconnect()


def test_bench_essentials_listed():
    assert "kimwipe_dispenser" in BENCH_ESSENTIALS
    assert "multichannel_pipette_stand" in BENCH_ESSENTIALS
