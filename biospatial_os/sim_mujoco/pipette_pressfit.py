"""Physics press-fit of a pipette tip onto a tapered nozzle (gate PF).

Unlike ``pipette_rig`` (where ``seat_tip`` decides on commanded values), here
MuJoCo decides: a hollow tapered tip sits in a rack hole, a compliant nozzle
presses into it and lifts, and the verdict is read from simulated poses.

MuJoCo only collides convex geoms, so the hollow bore, entry chamfer and collar
are rings of thin boxes. Geometry is nominal (not caliper-measured).
"""
from __future__ import annotations

import math
from dataclasses import asdict, dataclass, field
from typing import Any

import numpy as np

MM = 1e-3


@dataclass(frozen=True)
class TipGeometry:
    """Nominal P200-class tip + nozzle geometry (metres). NOT caliper-measured."""

    measured: bool = False
    n_seg: int = 16                   # boxes per ring
    wall: float = 0.4 * MM            # wall thickness
    # Bore (inner surface) — mouth at tip-local z=0, going down.
    bore_r_mouth: float = 3.0 * MM
    bore_r_bottom: float = 2.0 * MM
    bore_depth: float = 14.0 * MM
    bore_rings: int = 4
    # Entry chamfer above the mouth.
    chamfer_r_top: float = 4.2 * MM
    chamfer_h: float = 1.5 * MM
    # Collar resting on the rack.
    collar_r_in: float = 3.3 * MM
    collar_r_out: float = 5.0 * MM
    collar_z: tuple[float, float] = (-3.0 * MM, -1.0 * MM)
    tip_mass: float = 1.0e-3
    # Rack hole.
    rack_hole_r: float = 4.0 * MM
    # Nozzle cone: end radius → radius at cone_h above the end.
    nozzle_r_end: float = 2.2 * MM
    nozzle_r_top: float = 3.2 * MM
    nozzle_cone_h: float = 12.0 * MM
    nozzle_cone_segs: int = 6
    friction: float = 0.8


@dataclass(frozen=True)
class PressParams:
    approach_above: float = 20.0 * MM
    press_depth_cmd: float = 13.0 * MM    # commanded depth of nozzle end below mouth
    press_speed: float = 0.04             # m/s
    force_limit_n: float = 15.0
    lift: float = 40.0 * MM
    hold_s: float = 0.1
    post_hold_s: float = 0.3
    timestep: float = 2.0e-4
    weld_solref: tuple[float, float] = (0.01, 1.0)   # wrist compliance


def _frustum_ring_xml(prefix: str, r_bot: float, z_bot: float, r_top: float,
                      z_top: float, g: TipGeometry, outward: bool = True,
                      extra: str = "") -> list[str]:
    """Ring of boxes whose inner face spans (r_bot,z_bot)→(r_top,z_top)."""
    out: list[str] = []
    dz = z_top - z_bot
    dr = r_top - r_bot
    L = math.hypot(dz, dr)
    s = np.array([0.0, 0.0, 0.0])
    r_mid = 0.5 * (r_bot + r_top)
    z_mid = 0.5 * (z_bot + z_top)
    half_w = math.pi * (r_mid + g.wall) / g.n_seg * 1.08
    for k in range(g.n_seg):
        phi = 2.0 * math.pi * k / g.n_seg
        er = np.array([math.cos(phi), math.sin(phi), 0.0])
        et = np.array([-math.sin(phi), math.cos(phi), 0.0])
        s = (dr * er + np.array([0.0, 0.0, dz])) / L        # slant (local z)
        nx = np.cross(et, s)                                 # local x ≈ outward normal
        sign = 1.0 if outward else -1.0
        center = (r_mid * er + np.array([0.0, 0.0, z_mid])
                  + sign * 0.5 * g.wall * nx)
        out.append(
            f'<geom name="{prefix}_{k}" type="box" '
            f'size="{0.5 * g.wall:.6f} {half_w:.6f} {0.5 * L:.6f}" '
            f'pos="{center[0]:.6f} {center[1]:.6f} {center[2]:.6f}" '
            f'xyaxes="{nx[0]:.6f} {nx[1]:.6f} {nx[2]:.6f} '
            f'{et[0]:.6f} {et[1]:.6f} {et[2]:.6f}" {extra}/>'
        )
    return out


def build_mjcf(g: TipGeometry, p: PressParams, *, lateral: float = 0.0,
               tilt_deg: float = 0.0, rack_top: float = 0.05) -> str:
    mouth_z = rack_top - g.collar_z[0]          # collar bottom rests on rack
    contact = (f'friction="{g.friction} 0.005 0.0001" solref="0.002 1" '
               f'solimp="0.95 0.99 0.0002" condim="4"')
    # --- tip geoms (tip-local, mouth at z=0)
    tip_geoms: list[str] = []
    for i in range(g.bore_rings):
        z0 = -g.bore_depth * i / g.bore_rings
        z1 = -g.bore_depth * (i + 1) / g.bore_rings
        r0 = g.bore_r_mouth + (g.bore_r_bottom - g.bore_r_mouth) * i / g.bore_rings
        r1 = g.bore_r_mouth + (g.bore_r_bottom - g.bore_r_mouth) * (i + 1) / g.bore_rings
        tip_geoms += _frustum_ring_xml(f"bore{i}", r1, z1, r0, z0, g, extra=contact)
    tip_geoms += _frustum_ring_xml("chamfer", g.bore_r_mouth, 0.0, g.chamfer_r_top,
                                   g.chamfer_h, g, extra=contact)
    # collar: flat ring of boxes
    cr = 0.5 * (g.collar_r_in + g.collar_r_out)
    chw = 0.5 * (g.collar_r_out - g.collar_r_in)
    chz = 0.5 * (g.collar_z[1] - g.collar_z[0])
    cz = 0.5 * (g.collar_z[1] + g.collar_z[0])
    for k in range(g.n_seg):
        phi = 2.0 * math.pi * k / g.n_seg
        tw = math.pi * g.collar_r_out / g.n_seg * 1.08
        tip_geoms.append(
            f'<geom name="collar_{k}" type="box" size="{chw:.6f} {tw:.6f} {chz:.6f}" '
            f'pos="{cr * math.cos(phi):.6f} {cr * math.sin(phi):.6f} {cz:.6f}" '
            f'euler="0 0 {phi:.6f}" {contact}/>'
        )
    # lower barrel (passes through rack hole)
    tip_geoms.append(
        f'<geom name="barrel" type="cylinder" size="{g.bore_r_bottom + g.wall:.6f} 0.018" '
        f'pos="0 0 {-g.bore_depth - 0.018:.6f}" contype="0" conaffinity="0" '
        f'rgba="0.92 0.92 0.85 0.6"/>'
    )
    # --- rack: ring of boxes around the hole
    rack: list[str] = []
    rr_in, rr_out = g.rack_hole_r, g.rack_hole_r + 8.0 * MM
    for k in range(g.n_seg):
        phi = 2.0 * math.pi * k / g.n_seg
        tw = math.pi * rr_out / g.n_seg * 1.1
        rr = 0.5 * (rr_in + rr_out)
        rack.append(
            f'<geom name="rack_{k}" type="box" size="{0.5 * (rr_out - rr_in):.6f} {tw:.6f} 0.002" '
            f'pos="{rr * math.cos(phi):.6f} {rr * math.sin(phi):.6f} {rack_top - 0.002:.6f}" '
            f'euler="0 0 {phi:.6f}" {contact} rgba="0.3 0.35 0.4 1"/>'
        )
    # --- nozzle cone (nozzle-local, end at z=0)
    noz: list[str] = []
    seg_h = g.nozzle_cone_h / g.nozzle_cone_segs
    for i in range(g.nozzle_cone_segs):
        zc = (i + 0.5) * seg_h
        r = g.nozzle_r_end + (g.nozzle_r_top - g.nozzle_r_end) * (i + 0.5) / g.nozzle_cone_segs
        noz.append(
            f'<geom name="cone{i}" type="cylinder" size="{r:.6f} {0.5 * seg_h:.6f}" '
            f'pos="0 0 {zc:.6f}" {contact} rgba="0.8 0.2 0.15 1"/>'
        )
    noz.append(
        f'<geom name="shaft" type="cylinder" size="0.004 0.02" '
        f'pos="0 0 {g.nozzle_cone_h + 0.002 + 0.02:.6f}" contype="0" conaffinity="0" '
        f'rgba="0.8 0.2 0.15 1"/>'
    )
    th = math.radians(tilt_deg)
    q = (math.cos(th / 2), 0.0, math.sin(th / 2), 0.0)
    nz0 = mouth_z + p.approach_above
    nq = f"{q[0]:.6f} {q[1]:.6f} {q[2]:.6f} {q[3]:.6f}"
    return f"""
<mujoco model="pipette_pressfit">
  <option timestep="{p.timestep}" cone="elliptic" impratio="10" noslip_iterations="3"/>
  <worldbody>
    <light pos="0 0 0.5"/>
    <body name="rack" pos="0 0 0">{''.join(rack)}</body>
    <body name="tip" pos="0 0 {mouth_z:.6f}">
      <freejoint name="tip_free"/>
      <inertial pos="0 0 -0.01" mass="{g.tip_mass}" diaginertia="2e-8 2e-8 5e-9"/>
      {''.join(tip_geoms)}
      <site name="tip_mouth" pos="0 0 0" size="0.0005"/>
    </body>
    <body name="nozzle_target" mocap="true" pos="{lateral:.6f} 0 {nz0:.6f}" quat="{nq}"/>
    <body name="nozzle" pos="{lateral:.6f} 0 {nz0:.6f}" quat="{nq}">
      <freejoint name="nozzle_free"/>
      <inertial pos="0 0 0.01" mass="0.05" diaginertia="1e-5 1e-5 1e-6"/>
      {''.join(noz)}
      <site name="nozzle_end" pos="0 0 0" size="0.0005"/>
    </body>
  </worldbody>
  <equality>
    <weld body1="nozzle_target" body2="nozzle" solref="{p.weld_solref[0]} {p.weld_solref[1]}"/>
  </equality>
</mujoco>
"""


@dataclass
class PressResult:
    lateral_mm: float
    tilt_deg: float
    picked: bool
    retained_after_hold: bool
    tip_rise_mm: float
    depth_mm: float
    rel_tilt_deg: float
    peak_force_n: float
    reason: str
    extra: dict[str, Any] = field(default_factory=dict)


def _axis_z(data: Any, bid: int) -> np.ndarray:
    return data.xmat[bid].reshape(3, 3)[:, 2].copy()


def run_press_trial(lateral: float, tilt_deg: float, *,
                    g: TipGeometry | None = None, p: PressParams | None = None,
                    phi: float = 0.0) -> PressResult:
    """One press-fit trial. ``lateral`` in metres along direction ``phi``."""
    import mujoco

    g = g or TipGeometry()
    p = p or PressParams()
    xml = build_mjcf(g, p, lateral=0.0, tilt_deg=tilt_deg)
    m = mujoco.MjModel.from_xml_string(xml)
    d = mujoco.MjData(m)
    tip = mujoco.mj_name2id(m, mujoco.mjtObj.mjOBJ_BODY, "tip")
    noz = mujoco.mj_name2id(m, mujoco.mjtObj.mjOBJ_BODY, "nozzle")
    s_mouth = mujoco.mj_name2id(m, mujoco.mjtObj.mjOBJ_SITE, "tip_mouth")
    s_end = mujoco.mj_name2id(m, mujoco.mjtObj.mjOBJ_SITE, "nozzle_end")
    off = np.array([lateral * math.cos(phi), lateral * math.sin(phi), 0.0])

    mujoco.mj_forward(m, d)
    mouth0 = d.site_xpos[s_mouth].copy()
    start = mouth0 + off + np.array([0.0, 0.0, p.approach_above])
    d.mocap_pos[0] = start
    # put the nozzle body on the target as well
    d.qpos[7:10] = start
    mujoco.mj_forward(m, d)

    dt = m.opt.timestep
    # settle tip in rack
    for _ in range(int(0.1 / dt)):
        mujoco.mj_step(m, d)

    force6 = np.zeros(6)

    def nozzle_force() -> float:
        tot = 0.0
        for i in range(d.ncon):
            c = d.contact[i]
            b1, b2 = m.geom_bodyid[c.geom1], m.geom_bodyid[c.geom2]
            if noz in (b1, b2):
                mujoco.mj_contactForce(m, d, i, force6)
                tot += abs(force6[0])
        return tot

    target_z = mouth0[2] - p.press_depth_cmd
    peak = 0.0
    stop_reason = "depth"
    vz = p.press_speed * dt
    while d.mocap_pos[0][2] > target_z:
        d.mocap_pos[0][2] -= vz
        mujoco.mj_step(m, d)
        f = nozzle_force()
        peak = max(peak, f)
        if f > p.force_limit_n:
            stop_reason = "force"
            break
    for _ in range(int(p.hold_s / dt)):
        mujoco.mj_step(m, d)
        peak = max(peak, nozzle_force())

    # depth of nozzle end below mouth, in tip frame, before lift
    R_tip = d.xmat[tip].reshape(3, 3)
    rel = R_tip.T @ (d.site_xpos[s_end] - d.site_xpos[s_mouth])
    depth = float(-rel[2])

    tip_z_before = d.xpos[tip][2]
    lift_to = d.mocap_pos[0][2] + p.lift
    while d.mocap_pos[0][2] < lift_to:
        d.mocap_pos[0][2] += vz
        mujoco.mj_step(m, d)
    rise_after_lift = d.xpos[tip][2] - tip_z_before
    for _ in range(int(p.post_hold_s / dt)):
        mujoco.mj_step(m, d)
    rise_after_hold = d.xpos[tip][2] - tip_z_before
    cos_rel = float(np.clip(abs(np.dot(_axis_z(d, tip), _axis_z(d, noz))), -1, 1))
    rel_tilt = math.degrees(math.acos(cos_rel))

    lifted = rise_after_lift >= 0.030
    coaxial = rel_tilt <= 5.0
    picked = bool(lifted and coaxial)
    retained = bool(picked and rise_after_hold >= 0.030)
    if not np.all(np.isfinite(d.qpos)):
        reason = "unstable"
        picked = retained = False
    elif picked:
        reason = "picked"
    elif lifted and not coaxial:
        reason = "picked_tilted"
    else:
        reason = f"not_lifted({stop_reason})"
    return PressResult(
        lateral_mm=lateral / MM, tilt_deg=tilt_deg, picked=picked,
        retained_after_hold=retained, tip_rise_mm=rise_after_hold / MM,
        depth_mm=depth / MM, rel_tilt_deg=rel_tilt, peak_force_n=peak,
        reason=reason, extra={"stop": stop_reason, "phi": phi},
    )


def geometry_dict(g: TipGeometry | None = None) -> dict[str, Any]:
    return asdict(g or TipGeometry())
