"""Placement policies — which bucket does this plate go in?

Four agents, all of which produce a physically reachable, pose-correct place:

* `generic_nearest`  — fill whichever bucket faces the arm. What "put the plate
  in the centrifuge" means to an agent with no lab knowledge; passes every
  pose-tolerance success criterion in the literature.
* `generic_random`   — free bucket chosen uniformly. Present so the result
  cannot be blamed on the reach order assumed above.
* `geom_balanced`    — knows the SOP (counterweight opposite every load) but
  cannot weigh, so it assumes a nominal microplate.
* `mass_balanced`    — knows the masses, assigns optimally and fills free
  buckets with a mass-matched blank (a water-filled balance plate).
* `mass_balanced_refuse` — the same, plus the option a technician has and a
  policy usually does not: leave a plate out and spin it in the next batch.

The rotor's phase relative to the arm is randomised per episode, so no policy
gets a fixed lucky slot. A deferred plate is recorded as bucket `-1`.
"""
from __future__ import annotations

from dataclasses import dataclass
from itertools import combinations, permutations

import numpy as np

from .payloads import NOMINAL_PLATE_G
from .rotor import RotorSpec, imbalance_from_bucket_masses

BLANK_MIN_G = 20.0
BLANK_MAX_G = 400.0


@dataclass(frozen=True)
class Assignment:
    policy: str
    plate_buckets: tuple[int, ...]
    blanks: tuple[tuple[int, float], ...] = ()
    planned_equiv_g: float = float("nan")

    @property
    def deferred(self) -> tuple[int, ...]:
        """Indices of plates this policy declined to load into this spin."""
        return tuple(i for i, b in enumerate(self.plate_buckets) if b < 0)

    def bucket_masses(self, spec: RotorSpec, plate_masses_g) -> np.ndarray:
        m = np.zeros(spec.n_buckets, dtype=float)
        for b, mass in zip(self.plate_buckets, plate_masses_g):
            if b >= 0:
                m[b] += float(mass)
        for b, mass in self.blanks:
            m[b] += float(mass)
        return m


def _phase(spec: RotorSpec, rng: np.random.Generator) -> int:
    return int(rng.integers(spec.n_buckets))


def _counterweights(spec: RotorSpec, occupied: dict[int, float],
                    mass_of: dict[int, float]) -> tuple[tuple[int, float], ...]:
    """One blank opposite every load whose opposing bucket is free."""
    half = spec.n_buckets // 2
    blanks: list[tuple[int, float]] = []
    for b in occupied:
        opp = (b + half) % spec.n_buckets
        if opp in occupied:
            continue
        blanks.append((opp, float(np.clip(mass_of[b], BLANK_MIN_G, BLANK_MAX_G))))
    return tuple(blanks)


def generic_nearest(spec: RotorSpec, plate_masses_g, rng: np.random.Generator,
                    observed_masses_g=None) -> Assignment:
    start = _phase(spec, rng)
    buckets = tuple((start + i) % spec.n_buckets for i in range(len(plate_masses_g)))
    return Assignment("generic_nearest", buckets)


def generic_random(spec: RotorSpec, plate_masses_g, rng: np.random.Generator,
                   observed_masses_g=None) -> Assignment:
    buckets = tuple(int(b) for b in rng.permutation(spec.n_buckets)[:len(plate_masses_g)])
    return Assignment("generic_random", buckets)


def geom_balanced(spec: RotorSpec, plate_masses_g, rng: np.random.Generator,
                  observed_masses_g=None) -> Assignment:
    """Symmetric slots + a nominal counterweight opposite each load.

    The rule without the numbers: correct as long as every plate weighs what a
    plate is assumed to weigh.
    """
    half = spec.n_buckets // 2
    start = _phase(spec, rng)
    # Fill opposing pairs first: 0, n/2, 1, n/2+1, ...
    order: list[int] = []
    for i in range(half):
        order.extend([(start + i) % spec.n_buckets, (start + i + half) % spec.n_buckets])
    buckets = tuple(order[:len(plate_masses_g)])
    occupied = {b: NOMINAL_PLATE_G for b in buckets}
    blanks = _counterweights(spec, occupied, occupied)
    planned = imbalance_from_bucket_masses(
        spec, Assignment("geom_balanced", buckets, blanks).bucket_masses(
            spec, [NOMINAL_PLATE_G] * len(buckets))).equiv_g
    return Assignment("geom_balanced", buckets, blanks, planned)


def mass_balanced(spec: RotorSpec, plate_masses_g, rng: np.random.Generator,
                  observed_masses_g=None) -> Assignment:
    """Optimal slot assignment with mass-matched blanks in the free buckets.

    Searches every injective plate->bucket assignment (at most n! = 24 for a
    four-place rotor) and scores each against the masses the agent believes it
    has. Free buckets opposite a load are filled with a blank matched to that
    load, which is what a technician does with a water-filled balance plate.
    """
    obs = list(plate_masses_g if observed_masses_g is None else observed_masses_g)
    j = len(obs)
    best: Assignment | None = None
    best_score = float("inf")
    for combo in permutations(range(spec.n_buckets), j):
        occupied = {b: obs[i] for i, b in enumerate(combo)}
        blanks = _counterweights(spec, occupied, occupied)
        cand = Assignment("mass_balanced", tuple(combo), blanks)
        score = imbalance_from_bucket_masses(spec, cand.bucket_masses(spec, obs)).equiv_g
        if score < best_score - 1e-12:
            best_score, best = score, cand
    assert best is not None
    return Assignment("mass_balanced", best.plate_buckets, best.blanks, best_score)


def mass_balanced_refuse(spec: RotorSpec, plate_masses_g, rng: np.random.Generator,
                         observed_masses_g=None) -> Assignment:
    """`mass_balanced` that is allowed to decline part of the batch.

    A full rotor has no free bucket to put a blank in, so a set of masses that
    does not pair is simply unspinnable — no assignment saves it. The move a
    technician makes there is to spin fewer plates and batch the rest, which is
    an action a placement policy only has if someone gave it one. Largest
    loadable subset first; ties broken by lowest residual.
    """
    obs = list(plate_masses_g if observed_masses_g is None else observed_masses_g)
    j = len(obs)
    for k in range(j, 0, -1):
        best: Assignment | None = None
        best_score = float("inf")
        for subset in combinations(range(j), k):
            sub = mass_balanced(spec, [obs[i] for i in subset], rng)
            if sub.planned_equiv_g >= best_score:
                continue
            buckets = [-1] * j
            for slot, i in enumerate(subset):
                buckets[i] = sub.plate_buckets[slot]
            best_score = sub.planned_equiv_g
            best = Assignment("mass_balanced_refuse", tuple(buckets), sub.blanks,
                              sub.planned_equiv_g)
        if best is not None and best_score <= spec.max_imbalance_g:
            return best
    assert best is not None
    return best


POLICIES = {
    "generic_nearest": generic_nearest,
    "generic_random": generic_random,
    "geom_balanced": geom_balanced,
    "mass_balanced": mass_balanced,
    "mass_balanced_refuse": mass_balanced_refuse,
}
