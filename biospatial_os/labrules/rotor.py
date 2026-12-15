"""Centrifuge rotor balance — the one lab rule that adjudicates itself.

Most lab rules are convention (an SOP someone wrote down), so scoring them means
scoring against a hand-written rubric. Rotor balance is different: load a
swing-bucket rotor asymmetrically and the rotating assembly shakes, whether or
not anyone is grading. The manufacturer publishes the limit as a number in
grams, and the physics that produces it puts *millimetres and grams in the same
expression* — which is what lets a placement-precision figure be priced in the
instrument's own currency.

Reference values are the Eppendorf 5810 / 5810 R swing-bucket family
(A-4-44 / A-4-62 / A-2-DWP / A-2-MTP), whose published maximum **load imbalance
is 30 g**.

Model
-----
Bucket *k* sits at angle ``θ_k = 2πk/n`` on a circle of radius ``R`` (the
radius of a seated load's centroid). A load of mass ``m`` seated with an
in-bucket offset ``δ`` (the residue of an imperfect place) has moment arm
``r = R·û(θ_k) + δ``. The rotor's residual imbalance is the vector sum

    U = Σ mᵢ rᵢ                       [g·mm]

The manufacturer's limit is quoted as a *mass difference between opposing
buckets*, which is exactly ``|U|`` referred back to the bucket radius:

    Δm_eq = |U| / R                   [g]

and the force the imbalance throws into the housing once per revolution is

    F = |U| · ω²                      [N]   (|U| in kg·m)

Nothing here is BioSpatial-specific: it is the standard rigid-rotor imbalance
model (cf. ISO 1940-1) specialised to a bucket layout.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field

import numpy as np

G_MM_TO_KG_M = 1.0e-6  # 1 g*mm = 1e-3 kg * 1e-3 m


@dataclass(frozen=True)
class RotorSpec:
    """A swing-bucket rotor.

    Seating is two numbers, not one, because a bucket built for robotic loading
    has a lead-in chamfer:

    * `capture_radius_m` — arrive within this of centre and the chamfer funnels
      the plate down as it is lowered. Arrive outside it and the plate perches
      on the rim: a state that passes a centimetre-scale pose tolerance and
      fails the instrument.
    * `seat_clearance_m` — the mechanical play left once the plate is on the
      bucket floor. This, not the placement error, is what survives into the
      imbalance sum.
    """
    key: str
    label: str
    n_buckets: int
    bucket_radius_m: float
    max_imbalance_g: float
    rated_rpm: float
    seat_clearance_m: float = 0.003
    capture_radius_m: float = 0.008
    housing_mass_kg: float = 5.0

    @property
    def bucket_radius_mm(self) -> float:
        return self.bucket_radius_m * 1000.0

    def rated_omega(self) -> float:
        return self.rated_rpm * 2.0 * math.pi / 60.0


# Eppendorf 5810 / 5810 R with the A-4-62-MTP four-place microplate rotor.
A_4_62_MTP = RotorSpec(
    key="a_4_62_mtp",
    label="4 x MTP swing-bucket rotor",
    n_buckets=4,
    bucket_radius_m=0.100,
    max_imbalance_g=30.0,
    rated_rpm=4000.0,
    seat_clearance_m=0.003,
    capture_radius_m=0.008,
    housing_mass_kg=5.0,
)


@dataclass(frozen=True)
class BucketLoad:
    """One thing sitting in one bucket.

    `offset_m` is the seating offset in the rotor frame — the placement error
    that survived into the instrument.
    """
    bucket: int
    mass_g: float
    offset_m: tuple[float, float] = (0.0, 0.0)
    label: str = ""

    def offset_norm_m(self) -> float:
        return float(math.hypot(*self.offset_m))


@dataclass(frozen=True)
class ImbalanceReport:
    u_vec_g_mm: tuple[float, float]
    u_g_mm: float
    equiv_g: float
    limit_g: float
    within_limit: bool
    unseated: tuple[int, ...] = field(default=())

    @property
    def valid(self) -> bool:
        """The instrument's verdict: balanced *and* everything actually seated."""
        return self.within_limit and not self.unseated

    def force_n(self, rpm: float) -> float:
        omega = rpm * 2.0 * math.pi / 60.0
        return self.u_g_mm * G_MM_TO_KG_M * omega * omega

    def budget_used(self) -> float:
        return self.equiv_g / self.limit_g


def bucket_direction(spec: RotorSpec, k: int) -> np.ndarray:
    """Unit vector from the spin axis toward bucket `k`, in the rotor frame."""
    theta = 2.0 * math.pi * (k % spec.n_buckets) / spec.n_buckets
    return np.array([math.cos(theta), math.sin(theta)], dtype=float)


def seat(spec: RotorSpec, offset_m: tuple[float, float]) -> tuple[bool, tuple[float, float]]:
    """Lower a placed load into its bucket; report whether it landed and where.

    Inside the capture radius the chamfer funnels the plate onto the bucket
    floor, so only the mechanical clearance survives as a moment arm — this is
    why a bucket forgives millimetres that a flat nest would not. Outside it the
    plate perches on the rim.
    """
    r = float(math.hypot(*offset_m))
    if r > spec.capture_radius_m:
        return False, offset_m
    if r <= spec.seat_clearance_m or r == 0.0:
        return True, offset_m
    s = spec.seat_clearance_m / r
    return True, (offset_m[0] * s, offset_m[1] * s)


def imbalance(spec: RotorSpec, loads: list[BucketLoad],
              apply_seating: bool = True) -> ImbalanceReport:
    """Residual imbalance of a loaded rotor.

    With `apply_seating` the offsets are treated as *placement* errors and each
    load is funnelled (or rejected) by its bucket first. Without it the offsets
    are taken as already-seated residuals — the mode the placement policies plan
    in, and the mode that isolates the balance channel from the seating channel.
    """
    u = np.zeros(2, dtype=float)
    unseated: list[int] = []
    for load in loads:
        offset = load.offset_m
        if apply_seating:
            landed, offset = seat(spec, offset)
            if not landed:
                unseated.append(load.bucket)
                continue
        arm_mm = spec.bucket_radius_mm * bucket_direction(spec, load.bucket) \
            + np.asarray(offset, dtype=float) * 1000.0
        u += load.mass_g * arm_mm

    u_norm = float(np.linalg.norm(u))
    equiv_g = u_norm / spec.bucket_radius_mm
    return ImbalanceReport(
        u_vec_g_mm=(float(u[0]), float(u[1])),
        u_g_mm=u_norm,
        equiv_g=equiv_g,
        limit_g=spec.max_imbalance_g,
        within_limit=equiv_g <= spec.max_imbalance_g,
        unseated=tuple(unseated),
    )


def imbalance_from_bucket_masses(spec: RotorSpec,
                                 masses_g: np.ndarray) -> ImbalanceReport:
    """Imbalance of perfectly-seated loads given one mass per bucket.

    The closed form the placement policies plan against: with everything on the
    bucket circle, `Δm_eq` collapses to the norm of the opposing-bucket mass
    differences (for n=4: `sqrt((m0-m2)² + (m1-m3)²)`).
    """
    loads = [BucketLoad(bucket=k, mass_g=float(m))
             for k, m in enumerate(np.asarray(masses_g, dtype=float)) if m > 0.0]
    return imbalance(spec, loads, apply_seating=False)
