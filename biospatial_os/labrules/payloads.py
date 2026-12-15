"""What actually goes into the buckets, and how much it weighs.

Balance is a mass problem, so the interesting variation is mass. A real bench
spins a mixture of plate formats — a sealed shallow 96-well plate and a filled
2 mL deep-well block differ by a factor of three — which is exactly why a policy
that knows the *geometry* rule but not the *masses* is not yet a lab brain.

Masses are totals (labware + contents + seal), in grams.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np


@dataclass(frozen=True)
class PlateType:
    key: str
    label: str
    mass_min_g: float
    mass_max_g: float
    share: float

    def nominal_g(self) -> float:
        return 0.5 * (self.mass_min_g + self.mass_max_g)


PLATE_TYPES: tuple[PlateType, ...] = (
    PlateType("shallow_96", "96-well plate, sealed", 60.0, 100.0, 0.55),
    PlateType("deep_96", "96-well deep-well block, 2 mL", 150.0, 320.0, 0.30),
    PlateType("pcr_rack", "PCR tube rack", 40.0, 70.0, 0.15),
)

# What a policy that cannot weigh has to assume: "a microplate". The mid-point
# of the commonest format.
NOMINAL_PLATE_G: float = PLATE_TYPES[0].nominal_g()


def sample_batch(rng: np.random.Generator, count: int) -> list[tuple[str, float]]:
    """Draw `count` payloads as (type key, mass in grams)."""
    shares = np.array([t.share for t in PLATE_TYPES], dtype=float)
    shares = shares / shares.sum()
    picks = rng.choice(len(PLATE_TYPES), size=count, p=shares)
    batch: list[tuple[str, float]] = []
    for i in picks:
        t = PLATE_TYPES[int(i)]
        batch.append((t.key, float(rng.uniform(t.mass_min_g, t.mass_max_g))))
    return batch
