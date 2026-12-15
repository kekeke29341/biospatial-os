"""Walking lab staff proxies for PyBullet suite scenes.

Humans are cylinder+sphere proxies that patrol corridor polylines. They have
collision bodies so AMR / arm closest-point checks can see them. Intended for
avoidance experiments (wait / detour), not biomechanics.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field

import numpy as np


@dataclass(frozen=True)
class PedestrianPath:
    """Closed or open polyline the walker loops along (metres, z-up)."""
    waypoints: tuple[tuple[float, float], ...]
    speed_m_s: float = 0.85
    loop: bool = True


# Default: staff on corridor / cross-aisle centre lines (kinematic hazard bench).
DEFAULT_PATHS: tuple[PedestrianPath, ...] = (
    PedestrianPath(
        waypoints=((2.0, 2.9), (12.5, 2.9), (12.5, 2.7), (2.0, 2.7)),
        speed_m_s=0.90,
    ),
    PedestrianPath(
        waypoints=((7.4, 2.0), (7.4, 10.5), (7.6, 10.5), (7.6, 2.0)),
        speed_m_s=0.80,
    ),
    PedestrianPath(
        waypoints=((4.0, 5.5), (7.4, 5.5), (11.0, 5.5), (7.4, 5.5)),
        speed_m_s=0.70,
    ),
)

# Suite demo: STRICT corridor free-space only.
# AMR patrol sits on y≈2.9 / x≈7.4 with ≈0.28 m base radius. Walkers must keep
# ≥0.50 m centre-to-centre (ped r≈0.18 + AMR r + margin) — previous 2.55 / 7.40
# shoulders overlapped the robot (honest-card link0 pens).
# main corridor → south shoulder y≈2.15; cross aisle → east shoulder x≈7.95.
PATROL_DEMO_PATHS: tuple[PedestrianPath, ...] = (
    PedestrianPath(
        waypoints=((1.8, 2.15), (12.2, 2.15), (12.2, 2.20), (1.8, 2.20)),
        speed_m_s=0.80,
    ),
    PedestrianPath(
        waypoints=((7.95, 2.4), (7.95, 10.0), (8.00, 10.0), (8.00, 2.4)),
        speed_m_s=0.70,
    ),
)


@dataclass
class Pedestrian:
    body_ids: list[int]
    path: PedestrianPath
    phase_m: float = 0.0
    radius_m: float = 0.22
    height_m: float = 1.70
    color: tuple[float, float, float, float] = (0.82, 0.62, 0.48, 1.0)
    # Per-walker randomness (set at spawn).
    direction: float = 1.0          # +1 forward along path, -1 reverse
    speed_scale: float = 1.0        # multiplies path.speed_m_s
    lateral_m: float = 0.0          # signed offset perpendicular to path
    speed_jitter: float = 0.0       # Ornstein-ish residual updated each step


@dataclass
class PedestrianCrowd:
    pedestrians: list[Pedestrian] = field(default_factory=list)
    time_s: float = 0.0

    @property
    def body_ids(self) -> list[int]:
        out: list[int] = []
        for ped in self.pedestrians:
            out.extend(ped.body_ids)
        return out

    def positions(self) -> list[np.ndarray]:
        import pybullet as p
        pos = []
        for ped in self.pedestrians:
            if not ped.body_ids:
                continue
            xyz, _ = p.getBasePositionAndOrientation(ped.body_ids[0])
            pos.append(np.asarray(xyz[:2], dtype=float))
        return pos


def _polyline_length(wps: tuple[tuple[float, float], ...]) -> float:
    total = 0.0
    for i in range(len(wps) - 1):
        total += float(np.hypot(wps[i + 1][0] - wps[i][0], wps[i + 1][1] - wps[i][1]))
    if len(wps) >= 2:
        # close the loop for length
        total += float(np.hypot(wps[0][0] - wps[-1][0], wps[0][1] - wps[-1][1]))
    return max(total, 1e-6)


def _point_on_path(wps: tuple[tuple[float, float], ...], s: float) -> tuple[np.ndarray, float]:
    """Return (xy, yaw) at arc-length s along a looped polyline."""
    segs = []
    pts = list(wps) + [wps[0]]
    for i in range(len(pts) - 1):
        a = np.asarray(pts[i], dtype=float)
        b = np.asarray(pts[i + 1], dtype=float)
        segs.append((a, b, float(np.linalg.norm(b - a))))
    total = sum(L for _, _, L in segs)
    s = s % total
    acc = 0.0
    for a, b, L in segs:
        if acc + L >= s - 1e-9:
            t = 0.0 if L < 1e-9 else (s - acc) / L
            xy = a + t * (b - a)
            yaw = float(math.atan2(b[1] - a[1], b[0] - a[0]))
            return xy, yaw
        acc += L
    a, b, _ = segs[-1]
    return b.copy(), float(math.atan2(b[1] - a[1], b[0] - a[0]))


def _spawn_human(xy: np.ndarray, yaw: float, *, radius: float, height: float,
                 rgba: tuple[float, float, float, float]) -> list[int]:
    import pybullet as p

    # Torso cylinder + head sphere (collision + visual).
    torso_h = height * 0.55
    z_torso = torso_h / 2 + 0.05
    col_t = p.createCollisionShape(p.GEOM_CYLINDER, radius=radius, height=torso_h)
    vis_t = p.createVisualShape(
        p.GEOM_CYLINDER, radius=radius, length=torso_h, rgbaColor=list(rgba),
    )
    torso = p.createMultiBody(
        0.0, col_t, vis_t,
        [float(xy[0]), float(xy[1]), z_torso],
        p.getQuaternionFromEuler([0, 0, yaw]),
    )
    head_r = radius * 0.55
    col_h = p.createCollisionShape(p.GEOM_SPHERE, radius=head_r)
    vis_h = p.createVisualShape(
        p.GEOM_SPHERE, radius=head_r, rgbaColor=[0.55, 0.40, 0.32, 1.0],
    )
    head = p.createMultiBody(
        0.0, col_h, vis_h,
        [float(xy[0]), float(xy[1]), torso_h + 0.05 + head_r],
        [0, 0, 0, 1],
    )
    # Lab coat hint (visual only)
    vis_c = p.createVisualShape(
        p.GEOM_BOX, halfExtents=[radius * 0.7, radius * 0.15, torso_h * 0.35],
        rgbaColor=[0.95, 0.95, 0.97, 1.0],
    )
    coat = p.createMultiBody(
        0.0, -1, vis_c,
        [float(xy[0]), float(xy[1]), z_torso + 0.05],
        p.getQuaternionFromEuler([0, 0, yaw]),
    )
    return [torso, head, coat]


def spawn_crowd(
    *,
    paths: tuple[PedestrianPath, ...] | None = None,
    seed: int = 0,
    n: int | None = None,
    randomize: bool = True,
) -> PedestrianCrowd:
    """Spawn up to ``n`` walkers (default: all DEFAULT_PATHS).

    When ``randomize`` is True (default): random start phase, walk direction,
    speed scale, and a small lateral shoulder offset — so each seed looks
    different even on the same polyline skeleton.
    """
    rng = np.random.default_rng(seed)
    paths = paths or DEFAULT_PATHS
    if n is not None:
        paths = paths[: max(0, int(n))]
    peds: list[Pedestrian] = []
    for i, path in enumerate(paths):
        length = _polyline_length(path.waypoints)
        phase = float(rng.uniform(0.0, length))
        direction = float(rng.choice([-1.0, 1.0])) if randomize else 1.0
        speed_scale = float(rng.uniform(0.75, 1.15)) if randomize else 1.0
        # Keep lateral tiny — large offsets pushed walkers into cabinets.
        lateral = float(rng.uniform(-0.04, 0.04)) if randomize else 0.0
        xy, yaw = _point_on_path(path.waypoints, phase)
        lat = np.array([-math.sin(yaw), math.cos(yaw)], dtype=float) * lateral
        xy = xy + lat
        tint = 0.08 * (i % 3)
        rgba = (0.82 - tint, 0.62, 0.48 + tint * 0.5, 1.0)
        bodies = _spawn_human(xy, yaw, radius=0.18, height=1.70, rgba=rgba)
        peds.append(Pedestrian(
            body_ids=bodies, path=path, phase_m=phase, color=rgba,
            radius_m=0.18,
            direction=direction, speed_scale=speed_scale, lateral_m=lateral,
        ))
    crowd = PedestrianCrowd(pedestrians=peds)
    crowd._rng = rng  # type: ignore[attr-defined]
    return crowd


def ensure_clear_of(
    crowd: PedestrianCrowd,
    keepout_xy: np.ndarray | tuple[float, float],
    *,
    keepout_r_m: float = 1.05,
    step_m: float = 0.40,
    max_iters: int = 80,
) -> int:
    """Advance each walker along its path until clear of ``keepout_xy``.

    Returns how many walkers were shifted. Call after ``spawn_crowd`` before
    the first auditor frame so seed luck cannot start inside the AMR footprint.
    """
    import pybullet as p

    keep = np.asarray(keepout_xy, dtype=float)[:2]
    moved = 0
    for ped in crowd.pedestrians:
        need = keepout_r_m + float(ped.radius_m)
        shifted = False
        for _ in range(max_iters):
            xy, yaw = _point_on_path(ped.path.waypoints, ped.phase_m)
            lat = np.array([-math.sin(yaw), math.cos(yaw)], dtype=float)
            xy = xy + lat * ped.lateral_m
            if float(np.linalg.norm(xy - keep)) >= need:
                break
            ped.phase_m += step_m
            shifted = True
        if shifted:
            moved += 1
        xy, yaw = _point_on_path(ped.path.waypoints, ped.phase_m)
        lat = np.array([-math.sin(yaw), math.cos(yaw)], dtype=float)
        xy = xy + lat * ped.lateral_m
        orn = p.getQuaternionFromEuler([0, 0, yaw])
        torso_h = ped.height_m * 0.55
        z_torso = torso_h / 2 + 0.05
        head_r = ped.radius_m * 0.55
        if len(ped.body_ids) >= 1:
            p.resetBasePositionAndOrientation(
                ped.body_ids[0], [float(xy[0]), float(xy[1]), z_torso], orn,
            )
        if len(ped.body_ids) >= 2:
            p.resetBasePositionAndOrientation(
                ped.body_ids[1],
                [float(xy[0]), float(xy[1]), torso_h + 0.05 + head_r],
                [0, 0, 0, 1],
            )
        if len(ped.body_ids) >= 3:
            p.resetBasePositionAndOrientation(
                ped.body_ids[2],
                [float(xy[0]), float(xy[1]), z_torso + 0.05],
                orn,
            )
    return moved


def _ped_hits_obstacles(torso_id: int, obstacle_ids: list[int], margin: float = 0.02) -> bool:
    import pybullet as p
    for oid in obstacle_ids:
        if oid == torso_id:
            continue
        try:
            for c in p.getClosestPoints(torso_id, oid, distance=margin):
                if c[8] < margin:
                    return True
        except Exception:
            continue
    return False


def step_crowd(
    crowd: PedestrianCrowd,
    dt: float,
    *,
    yield_xy: np.ndarray | None = None,
    yield_radius_m: float = 1.15,
    obstacle_ids: list[int] | None = None,
) -> None:
    """Advance walkers along their paths by ``dt`` seconds.

    If ``yield_xy`` is set, a walker whose torso is within ``yield_radius_m``
    of that point freezes for the step (lab staff yielding to an AMR).
    If ``obstacle_ids`` is set, a step that would penetrate equipment is
    rejected and the walker reverses direction (no walking through machines).
    """
    import pybullet as p

    crowd.time_s += float(dt)
    yxy = None if yield_xy is None else np.asarray(yield_xy, dtype=float)[:2]
    rng = getattr(crowd, "_rng", None)
    obstacles = list(obstacle_ids or [])
    for ped in crowd.pedestrians:
        if rng is not None:
            ped.speed_jitter = float(np.clip(
                ped.speed_jitter * 0.85 + float(rng.normal(0.0, 0.05)),
                -0.15, 0.15,
            ))
        speed = ped.path.speed_m_s * ped.speed_scale * (1.0 + ped.speed_jitter)
        xy_now, yaw_now = _point_on_path(ped.path.waypoints, ped.phase_m)
        lat = np.array([-math.sin(yaw_now), math.cos(yaw_now)], dtype=float)
        xy_now = xy_now + lat * ped.lateral_m
        if yxy is not None and float(np.linalg.norm(xy_now - yxy)) < yield_radius_m:
            xy, yaw = xy_now, yaw_now
        else:
            trial_phase = ped.phase_m + float(ped.direction) * float(speed) * float(dt)
            xy_t, yaw_t = _point_on_path(ped.path.waypoints, trial_phase)
            if ped.direction < 0:
                yaw_t = yaw_t + math.pi
            xy_t = xy_t + np.array([-math.sin(yaw_t), math.cos(yaw_t)], dtype=float) * ped.lateral_m
            # Tentatively place torso to test clearance, then commit or revert.
            torso_h = ped.height_m * 0.55
            z_torso = torso_h / 2 + 0.05
            if ped.body_ids:
                p.resetBasePositionAndOrientation(
                    ped.body_ids[0],
                    [float(xy_t[0]), float(xy_t[1]), z_torso],
                    p.getQuaternionFromEuler([0, 0, yaw_t]),
                )
            blocked = bool(obstacles) and _ped_hits_obstacles(ped.body_ids[0], obstacles)
            if blocked:
                ped.direction *= -1.0
                xy, yaw = xy_now, yaw_now
            else:
                ped.phase_m = trial_phase
                xy, yaw = xy_t, yaw_t
        orn = p.getQuaternionFromEuler([0, 0, yaw])
        torso_h = ped.height_m * 0.55
        z_torso = torso_h / 2 + 0.05
        head_r = ped.radius_m * 0.55
        if len(ped.body_ids) >= 1:
            p.resetBasePositionAndOrientation(
                ped.body_ids[0], [float(xy[0]), float(xy[1]), z_torso], orn,
            )
        if len(ped.body_ids) >= 2:
            p.resetBasePositionAndOrientation(
                ped.body_ids[1],
                [float(xy[0]), float(xy[1]), torso_h + 0.05 + head_r],
                [0, 0, 0, 1],
            )
        if len(ped.body_ids) >= 3:
            p.resetBasePositionAndOrientation(
                ped.body_ids[2],
                [float(xy[0]), float(xy[1]), z_torso + 0.05],
                orn,
            )
