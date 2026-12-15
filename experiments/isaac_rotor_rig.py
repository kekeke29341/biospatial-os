"""Instrument-in-the-loop: make PhysX spin the rotor and tell us if the load is legal.

The rest of IIV-Bench computes rotor imbalance from a textbook expression. That
expression is only worth trusting if the thing it describes actually behaves that
way, so this rig hands the question to the simulator: build a real rotating
assembly, load it asymmetrically, spin it, and measure how hard the housing
shakes. Nobody scores it -- the imbalance rule *emerges*, which is the whole
reason a centrifuge is the right adjudicator for a lab-correctness benchmark.

    world  --prismatic(X, spring k / damper c)--> housing
           --revolute(Z, velocity drive omega)--> rotor
           --fixed--> bucket loads (real rigid bodies)

A rotating imbalance ``|U| = Σ mᵢrᵢ`` drives the housing at the spin frequency,
so a linear one-degree-of-freedom oscillator predicts a steady-state amplitude

    A = |U|·ω² / sqrt((k − M ω²)² + (c ω)²)

Gate G1 (`docs/iiv-bench.md`): measured amplitude must track analytic |U| with
Pearson r >= 0.95 over >= 6 sweep points, slope within +/-25% of that prediction.

    .venv-isaac\\Scripts\\python.exe experiments/isaac_rotor_rig.py
    .venv-isaac\\Scripts\\python.exe experiments/isaac_rotor_rig.py --gui --rpm 600
"""
from __future__ import annotations

import argparse
import json
import math
import os
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

# --- Rig geometry / mechanics ------------------------------------------------
BENCH_Z = 0.30
HOUSING_SIZE = (0.30, 0.30, 0.20)
HOUSING_MASS = 5.0
ROTOR_RADIUS = 0.14
ROTOR_HEIGHT = 0.02
ROTOR_MASS = 1.5
BUCKET_RADIUS = 0.10          # matches labrules.rotor.A_4_62_MTP
LOAD_SIZE = (0.06, 0.06, 0.02)

# The compliant mount. A real centrifuge sits on feet with finite stiffness --
# that is why an unbalanced one walks across the bench. Tuned so the mount's
# natural frequency sits above the measurement speed (quasi-static regime, where
# amplitude is cleanly proportional to imbalance).
MOUNT_STIFFNESS = 70_000.0    # N/m
MOUNT_DAMPING = 70.0          # N.s/m
MOUNT_TRAVEL = 0.05           # m, joint limit (never reached)
# Angular drive units in USD are per *degree*, so this is N.m.s/deg: enough
# torque to hold speed against the imbalance, not enough to fight the solver.
SPINDLE_DAMPING = 0.01

PHYSICS_HZ = 2000             # 200 solver steps per revolution at 600 rpm
SPINUP_S = 3.0
MEASURE_S = 2.0


def _stage():
    import omni.usd
    return omni.usd.get_context().get_stage()


def _to_local(prim_path: str, world_pos) -> tuple[float, float, float]:
    """World point -> a body's joint-frame coordinates.

    `DynamicCuboid` authors its dimensions as a prim *scale*, and USD joint
    frames live in scaled local space, so anchoring by hand-computed offsets
    silently misplaces every joint (PhysX then warns about "disjointed body
    transforms" and snaps the bodies together). Inverting the body's full
    local-to-world transform is the only version of this that is right for both
    scaled and unscaled prims.
    """
    from pxr import Gf, UsdGeom
    prim = _stage().GetPrimAtPath(prim_path)
    xf = UsdGeom.Xformable(prim).ComputeLocalToWorldTransform(0.0)
    p = xf.GetInverse().Transform(Gf.Vec3d(*world_pos))
    return float(p[0]), float(p[1]), float(p[2])


def _joint_anchor(joint, body0_path: str | None, body1_path: str,
                  world_anchor) -> None:
    """Pin a joint at one world-space point, expressed in each body's frame."""
    from pxr import Gf
    if body0_path is not None:
        joint.CreateBody0Rel().SetTargets([body0_path])
        local0 = _to_local(body0_path, world_anchor)
    else:
        local0 = tuple(float(v) for v in world_anchor)  # body0 empty == world
    joint.CreateBody1Rel().SetTargets([body1_path])
    joint.CreateLocalPos0Attr().Set(Gf.Vec3f(*local0))
    joint.CreateLocalPos1Attr().Set(Gf.Vec3f(*_to_local(body1_path, world_anchor)))
    joint.CreateLocalRot0Attr().Set(Gf.Quatf(1.0))
    joint.CreateLocalRot1Attr().Set(Gf.Quatf(1.0))


def _disable_sleep(prim_path: str) -> None:
    from pxr import PhysxSchema
    prim = _stage().GetPrimAtPath(prim_path)
    api = PhysxSchema.PhysxRigidBodyAPI.Apply(prim)
    api.CreateSleepThresholdAttr(0.0)
    api.CreateStabilizationThresholdAttr(0.0)


def build_rig(load_masses_g: list[float], rpm: float):
    """One rotor, loaded as asked, spinning at `rpm`. Returns handles + totals."""
    import omni.usd
    from isaacsim.core.api import World
    from isaacsim.core.api.objects import DynamicCuboid, DynamicCylinder
    from isaacsim.core.api.objects.ground_plane import GroundPlane
    from pxr import PhysxSchema, UsdPhysics

    try:
        World.clear_instance()
    except Exception:
        pass
    omni.usd.get_context().new_stage()

    dt = 1.0 / PHYSICS_HZ
    world = World(physics_dt=dt, rendering_dt=dt, stage_units_in_meters=1.0)
    world.scene.add(GroundPlane(prim_path="/World/ground", size=10.0))

    stage = _stage()
    scene_prim = stage.GetPrimAtPath("/physicsScene")
    if scene_prim.IsValid():
        px = PhysxSchema.PhysxSceneAPI.Apply(scene_prim)
        px.CreateSolverTypeAttr("TGS")
        px.CreateMinPositionIterationCountAttr(16)
        px.CreateMinVelocityIterationCountAttr(4)

    housing_z = BENCH_Z + HOUSING_SIZE[2] / 2.0
    housing = world.scene.add(DynamicCuboid(
        prim_path="/World/rig/housing", name="housing",
        position=np.array([0.0, 0.0, housing_z]),
        scale=np.array(HOUSING_SIZE), mass=HOUSING_MASS,
        color=np.array([0.35, 0.35, 0.38])))

    rotor_z = housing_z + HOUSING_SIZE[2] / 2.0 + 0.03
    rotor = world.scene.add(DynamicCylinder(
        prim_path="/World/rig/rotor", name="rotor",
        position=np.array([0.0, 0.0, rotor_z]),
        radius=ROTOR_RADIUS, height=ROTOR_HEIGHT, mass=ROTOR_MASS,
        color=np.array([0.75, 0.76, 0.80])))

    # Bucket loads: real rigid bodies bolted to the disc, so the composite
    # centre of mass is PhysX's business, not ours.
    load_z = rotor_z + ROTOR_HEIGHT / 2.0 + LOAD_SIZE[2] / 2.0 + 0.001
    n = len(load_masses_g)
    for i, mass_g in enumerate(load_masses_g):
        if mass_g <= 0.0:
            continue
        theta = 2.0 * math.pi * i / n
        pos = np.array([BUCKET_RADIUS * math.cos(theta),
                        BUCKET_RADIUS * math.sin(theta), load_z])
        path = f"/World/rig/load_{i}"
        world.scene.add(DynamicCuboid(
            prim_path=path, name=f"load_{i}", position=pos,
            scale=np.array(LOAD_SIZE), mass=mass_g / 1000.0,
            color=np.array([0.85, 0.55, 0.20])))
        joint = UsdPhysics.FixedJoint.Define(stage, f"/World/rig/j_load_{i}")
        _joint_anchor(joint, "/World/rig/rotor", path, pos)

    # The mount: one horizontal degree of freedom on a spring/damper.
    slide = UsdPhysics.PrismaticJoint.Define(stage, "/World/rig/j_mount")
    slide.CreateAxisAttr("X")
    slide.CreateLowerLimitAttr(-MOUNT_TRAVEL)
    slide.CreateUpperLimitAttr(MOUNT_TRAVEL)
    _joint_anchor(slide, None, "/World/rig/housing", (0.0, 0.0, housing_z))
    drive = UsdPhysics.DriveAPI.Apply(slide.GetPrim(), "linear")
    drive.CreateTypeAttr("force")
    drive.CreateStiffnessAttr(MOUNT_STIFFNESS)
    drive.CreateDampingAttr(MOUNT_DAMPING)
    drive.CreateTargetPositionAttr(0.0)

    # The spindle: a velocity servo, so the rotor holds speed while the housing
    # is free to react to whatever imbalance the load produced.
    # Authoring no limit attributes at all is how USD spells "spins freely";
    # an inverted lower/upper pair is rejected by PhysX, not read as unlimited.
    spin = UsdPhysics.RevoluteJoint.Define(stage, "/World/rig/j_spindle")
    spin.CreateAxisAttr("Z")
    _joint_anchor(spin, "/World/rig/housing", "/World/rig/rotor",
                  (0.0, 0.0, rotor_z))
    spindle = UsdPhysics.DriveAPI.Apply(spin.GetPrim(), "angular")
    spindle.CreateTypeAttr("force")
    spindle.CreateStiffnessAttr(0.0)
    spindle.CreateDampingAttr(SPINDLE_DAMPING)
    spindle.CreateTargetVelocityAttr(rpm * 360.0 / 60.0)  # USD: degrees/second

    world.reset()
    for p in ("/World/rig/housing", "/World/rig/rotor"):
        _disable_sleep(p)
    for i, mass_g in enumerate(load_masses_g):
        if mass_g > 0.0:
            _disable_sleep(f"/World/rig/load_{i}")

    total_mass = HOUSING_MASS + ROTOR_MASS + sum(load_masses_g) / 1000.0
    return world, housing, rotor, total_mass


def measure_amplitude(world, housing, rotor, rpm: float, render: bool) -> dict:
    """Spin up, then read the housing's response at the spin frequency."""
    dt = 1.0 / PHYSICS_HZ
    omega = rpm * 2.0 * math.pi / 60.0

    for _ in range(int(SPINUP_S * PHYSICS_HZ)):
        world.step(render=render)

    n = int(MEASURE_S * PHYSICS_HZ)
    xs = np.empty(n, dtype=float)
    spin_rate = np.empty(n, dtype=float)
    for i in range(n):
        world.step(render=render)
        xs[i] = float(housing.get_world_pose()[0][0])
        spin_rate[i] = float(rotor.get_angular_velocity()[2])

    t = np.arange(n) * dt
    xs_ac = xs - xs.mean()
    # Amplitude of the component at the drive frequency (rejects drift and the
    # solver's broadband chatter, which peak-to-peak would not).
    phasor = np.dot(xs_ac, np.exp(-1j * omega * t))
    return {
        "amp_dft_mm": float(2.0 * abs(phasor) / n * 1000.0),
        "amp_p2p_mm": float((xs.max() - xs.min()) * 1000.0),
        "mean_x_mm": float(xs.mean() * 1000.0),
        "measured_rpm": float(np.mean(spin_rate) * 60.0 / (2.0 * math.pi)),
    }


def theory_amplitude_mm(u_kg_m: float, total_mass: float, omega: float) -> float:
    num = u_kg_m * omega * omega
    den = math.hypot(MOUNT_STIFFNESS - total_mass * omega * omega,
                     MOUNT_DAMPING * omega)
    return 1000.0 * num / den


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--rpm", type=float, default=600.0,
                    help="measurement speed; imbalance force scales as rpm^2")
    ap.add_argument("--deltas-g", default="0,10,20,30,45,60,90,120",
                    help="imbalance sweep: mass added to one of two opposed buckets")
    ap.add_argument("--base-mass-g", type=float, default=100.0)
    ap.add_argument("--gui", action="store_true")
    ap.add_argument("--out", default="experiments/results/isaac_rotor_rig.json")
    args = ap.parse_args()

    from biospatial_os.sim_isaac.app import boot
    boot(headless=not args.gui)

    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    omega = args.rpm * 2.0 * math.pi / 60.0
    deltas = [float(d) for d in args.deltas_g.split(",") if d]

    rows = []
    for delta in deltas:
        masses = [args.base_mass_g + delta, 0.0, args.base_mass_g, 0.0]
        world, housing, rotor, total_mass = build_rig(masses, args.rpm)
        meas = measure_amplitude(world, housing, rotor, args.rpm, render=args.gui)

        u_g_mm = delta * BUCKET_RADIUS * 1000.0
        u_kg_m = u_g_mm * 1.0e-6
        row = {
            "delta_g": delta,
            "equiv_g": delta,
            "u_g_mm": u_g_mm,
            "total_mass_kg": round(total_mass, 4),
            "theory_amp_mm": round(theory_amplitude_mm(u_kg_m, total_mass, omega), 6),
            **{k: round(v, 6) for k, v in meas.items()},
        }
        rows.append(row)
        print(f"delta {delta:6.1f} g  ->  |U| {u_g_mm:8.1f} g.mm   "
              f"measured {row['amp_dft_mm']:.4f} mm   "
              f"theory {row['theory_amp_mm']:.4f} mm   "
              f"spin {row['measured_rpm']:.1f} rpm")

    x = np.array([r["u_g_mm"] for r in rows])
    y = np.array([r["amp_dft_mm"] for r in rows])
    th = np.array([r["theory_amp_mm"] for r in rows])
    pearson = float(np.corrcoef(x, y)[0, 1])
    slope = float(np.polyfit(x, y, 1)[0])
    slope_theory = float(np.polyfit(x, th, 1)[0])

    result = {
        "rpm": args.rpm,
        "omega_rad_s": omega,
        "mount_stiffness_n_m": MOUNT_STIFFNESS,
        "mount_damping_ns_m": MOUNT_DAMPING,
        "physics_hz": PHYSICS_HZ,
        "points": rows,
        "pearson_r": pearson,
        "slope_mm_per_g_mm": slope,
        "slope_theory_mm_per_g_mm": slope_theory,
        "slope_ratio": slope / slope_theory if slope_theory else float("nan"),
        "gate_g1_pass": bool(pearson >= 0.95 and len(rows) >= 6
                             and slope_theory
                             and abs(slope / slope_theory - 1.0) <= 0.25),
    }
    out_path = os.path.join(root, args.out)
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    with open(out_path, "w", encoding="utf-8") as fh:
        json.dump(result, fh, indent=2)

    print(f"\nPearson r = {pearson:.4f}   slope = {slope:.3e} mm per g.mm   "
          f"theory {slope_theory:.3e} (ratio {result['slope_ratio']:.3f})")
    print(f"G1 {'PASS' if result['gate_g1_pass'] else 'FAIL'}  ->  {out_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
