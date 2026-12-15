"""Scene layout sampling shared by every simulator backend (numpy-only)."""
from __future__ import annotations

import numpy as np


def sample_positions(specs, region, rng: np.random.Generator,
                     min_sep: float = 0.14, tries: int = 200) -> dict[str, tuple[float, float]]:
    """Rejection-sample non-overlapping (x, y) positions for each labware key."""
    xmin, xmax, ymin, ymax = region
    placed: dict[str, tuple[float, float]] = {}
    for key in specs:
        for _ in range(tries):
            x = rng.uniform(xmin, xmax)
            y = rng.uniform(ymin, ymax)
            if all((x - px) ** 2 + (y - py) ** 2 >= min_sep ** 2
                   for px, py in placed.values()):
                placed[key] = (x, y)
                break
        else:
            placed[key] = (rng.uniform(xmin, xmax), rng.uniform(ymin, ymax))
    return placed
