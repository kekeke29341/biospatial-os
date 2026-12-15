"""Power / data / fluid cabling for instruments (rear ports + drapes + internals).

Not decoration-only: cords have collision capsules so arms / pedestrians can
brush them; mass is 0 (fixtures). Family rules decide which harnesses appear.
"""
from __future__ import annotations

import math
from typing import Any

import pybullet as p

from .instrument_detail import _Ctx, _orn, _rot, _vis_box, _vis_cyl


def _cord_seg(p0, p1, rgba, radius=0.006) -> int:
    """Capsule-ish segment between two points (cylinder + ends)."""
    x0, y0, z0 = p0
    x1, y1, z1 = p1
    dx, dy, dz = x1 - x0, y1 - y0, z1 - z0
    length = math.sqrt(dx * dx + dy * dy + dz * dz) + 1e-9
    mx, my, mz = (x0 + x1) / 2, (y0 + y1) / 2, (z0 + z1) / 2
    # orient cylinder along segment (default cyl is Z-up)
    # approximate with vertical/horizontal boxes when nearly axis-aligned
    if abs(dz) / length > 0.85:
        col = p.createCollisionShape(p.GEOM_CYLINDER, radius=radius, height=length)
        vis = p.createVisualShape(p.GEOM_CYLINDER, radius=radius, length=length, rgbaColor=rgba)
        return p.createMultiBody(0.0, col, vis, [mx, my, mz])
    # horizontal-ish: use thin box along XY
    yaw = math.atan2(dy, dx)
    half = [length / 2, radius, radius]
    col = p.createCollisionShape(p.GEOM_BOX, halfExtents=half)
    vis = p.createVisualShape(p.GEOM_BOX, halfExtents=half, rgbaColor=rgba)
    return p.createMultiBody(0.0, col, vis, [mx, my, mz], _orn(yaw))


def _drape_power(ctx: _Ctx, room_bodies: dict, prefix: str) -> None:
    """IEC inlet on rear + black cord draping down to floor outlet zone."""
    # rear face (+y local → world via yaw)
    rx, ry = _rot(0.0, ctx.sy * 0.48, ctx.yaw)
    inlet = [ctx.x + rx, ctx.y + ry, ctx.z - ctx.sz * 0.15]
    _vis_box([0.02, 0.01, 0.015], (0.12, 0.12, 0.14, 1.0), inlet, ctx.yaw)
    # mid drape
    mid = [inlet[0] + 0.05, inlet[1] + 0.08, 0.35]
    floor = [inlet[0] + 0.12, inlet[1] + 0.18, 0.03]
    room_bodies[f"{prefix}_pwr_a"] = _cord_seg(inlet, mid, (0.08, 0.08, 0.09, 1.0), 0.007)
    room_bodies[f"{prefix}_pwr_b"] = _cord_seg(mid, floor, (0.08, 0.08, 0.09, 1.0), 0.007)
    # floor outlet stub
    room_bodies[f"{prefix}_outlet"] = _cord_seg(
        floor, [floor[0], floor[1], 0.08], (0.85, 0.85, 0.20, 1.0), 0.01,
    )


def _internal_harness(ctx: _Ctx, room_bodies: dict, prefix: str, *, kind: str) -> None:
    """Visible internal runs (as if panel open / translucent chassis)."""
    if kind == "motor":
        # centrifuge / shaker: motor below chamber → control board
        a = [ctx.x, ctx.y, ctx.z - ctx.sz * 0.25]
        b = [ctx.x + ctx.sx * 0.25, ctx.y - ctx.sy * 0.2, ctx.z - ctx.sz * 0.05]
        room_bodies[f"{prefix}_int_motor"] = _cord_seg(a, b, (0.15, 0.15, 0.18, 1.0), 0.005)
        _vis_cyl(0.025, 0.04, (0.35, 0.38, 0.42, 1.0), a, ctx.yaw)
    elif kind == "fluid":
        # liquid handler / bath: tubing manifold
        for i, dx in enumerate((-0.06, 0.0, 0.06)):
            wx, wy = _rot(dx, 0.0, ctx.yaw)
            a = [ctx.x + wx, ctx.y + wy, ctx.z + ctx.sz * 0.2]
            b = [ctx.x + wx, ctx.y + wy - ctx.sy * 0.35, ctx.z - ctx.sz * 0.2]
            col = (0.20, 0.55, 0.85, 1.0) if i != 1 else (0.85, 0.35, 0.20, 1.0)
            room_bodies[f"{prefix}_tube_{i}"] = _cord_seg(a, b, col, 0.004)
    elif kind == "gas":
        # incubator / BSC: CO2 / air lines
        wx, wy = _rot(ctx.sx * 0.4, ctx.sy * 0.4, ctx.yaw)
        a = [ctx.x + wx, ctx.y + wy, ctx.z]
        b = [ctx.x + wx + 0.15, ctx.y + wy + 0.1, 0.4]
        c = [ctx.x + wx + 0.25, ctx.y + wy + 0.2, 0.05]
        room_bodies[f"{prefix}_gas_a"] = _cord_seg(a, b, (0.75, 0.75, 0.78, 1.0), 0.008)
        room_bodies[f"{prefix}_gas_b"] = _cord_seg(b, c, (0.75, 0.75, 0.78, 1.0), 0.008)
    elif kind == "data":
        # reader / cycler: ribbon to front panel
        a = [ctx.x, ctx.y, ctx.z]
        fx, fy = _rot(0.0, -ctx.sy * 0.4, ctx.yaw)
        b = [ctx.x + fx, ctx.y + fy, ctx.z - ctx.sz * 0.1]
        room_bodies[f"{prefix}_ribbon"] = _cord_seg(a, b, (0.25, 0.55, 0.35, 1.0), 0.004)
    elif kind == "vacuum":
        wx, wy = _rot(-ctx.sx * 0.35, ctx.sy * 0.4, ctx.yaw)
        a = [ctx.x + wx, ctx.y + wy, ctx.z + ctx.sz * 0.1]
        b = [a[0] - 0.1, a[1] + 0.12, 0.25]
        room_bodies[f"{prefix}_vac"] = _cord_seg(a, b, (0.55, 0.25, 0.20, 1.0), 0.009)


_FAMILY_HARNESS = {
    "centrifuge": ("motor", "vacuum"),
    "thermocycler": ("data",),
    "plate_reader": ("data",),
    "liquid_handler": ("fluid", "data"),
    "bath": ("fluid",),
    "hotplate": ("data",),
    "shaker": ("motor",),
    "heat_block": ("data",),
    "vortex": ("motor",),
    "cold_storage": ("gas",),
    "chamber": ("gas",),
    "enclosure": ("gas",),  # BSC / hood
    "imaging": ("data",),
    "automation": ("data", "fluid"),
    "balance": ("data",),
    "pipette": (),
    "benchtop": ("data",),
}


def dress_instrument_cabling(
    ctx: _Ctx,
    room_bodies: dict[str, int],
    *,
    family: str | None = None,
    always_power: bool = True,
    chassis: int | None = None,
) -> dict[str, Any]:
    """Attach rear power + family harnesses into ``room_bodies``.

    Pass the instrument's ``chassis`` body: cords start inside its solid
    proxy box (internal runs, rear inlet), and as static colliders they would
    eject a dynamic chassis at the first physics step — benchtop devices slid
    up to 0.6 m off their spots and into the aisles. Cords still collide with
    everything else (arms, other devices, the mobile base)."""
    fam = family or ctx.family
    prefix = f"cable_{ctx.key}"
    before = set(room_bodies)
    if always_power and ctx.sz > 0.12:
        _drape_power(ctx, room_bodies, prefix)
    kinds = _FAMILY_HARNESS.get(fam, ("data",))
    for kind in kinds:
        _internal_harness(ctx, room_bodies, prefix, kind=kind)
    if chassis is not None:
        # Iterate in insertion order instead of set difference order: str
        # hashes are salted per process (PYTHONHASHSEED).
        for k in room_bodies:
            if k not in before:
                p.setCollisionFilterPair(chassis, room_bodies[k], -1, -1, 0)
    return {"family": fam, "harness": list(kinds), "power": always_power and ctx.sz > 0.12}
