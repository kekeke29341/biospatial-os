"""P2b: depth bias between clear (translucent) and matte pairs.

Protocol: same pose, same camera; matte depth ≈ geometric GT; clear depth is
corrupted by refraction/specular. Bias = clear − matte on the object mask
(metres). Gate (roadmap): p90 |bias| < 3 mm → BioDepth demote; ≥ 3 mm → P3.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import numpy as np


@dataclass(frozen=True)
class DepthBiasStats:
    n_pixels: int
    mean_mm: float
    median_mm: float
    p90_mm: float
    p95_mm: float
    abs_p90_mm: float
    label: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "label": self.label,
            "n_pixels": self.n_pixels,
            "mean_mm": self.mean_mm,
            "median_mm": self.median_mm,
            "p90_mm": self.p90_mm,
            "p95_mm": self.p95_mm,
            "abs_p90_mm": self.abs_p90_mm,
        }


def depth_bias_stats(
    clear_depth_m: np.ndarray,
    matte_depth_m: np.ndarray,
    mask: np.ndarray,
    label: str = "",
    valid_min_m: float = 0.05,
    valid_max_m: float = 2.5,
) -> DepthBiasStats:
    """Signed bias clear−matte in mm over valid masked pixels."""
    c = np.asarray(clear_depth_m, dtype=np.float64)
    m = np.asarray(matte_depth_m, dtype=np.float64)
    roi = np.asarray(mask, dtype=bool)
    valid = (
        roi
        & np.isfinite(c)
        & np.isfinite(m)
        & (c > valid_min_m)
        & (c < valid_max_m)
        & (m > valid_min_m)
        & (m < valid_max_m)
    )
    if not valid.any():
        return DepthBiasStats(
            n_pixels=0,
            mean_mm=float("nan"),
            median_mm=float("nan"),
            p90_mm=float("nan"),
            p95_mm=float("nan"),
            abs_p90_mm=float("nan"),
            label=label,
        )
    bias_mm = (c[valid] - m[valid]) * 1000.0
    return DepthBiasStats(
        n_pixels=int(valid.sum()),
        mean_mm=float(np.mean(bias_mm)),
        median_mm=float(np.median(bias_mm)),
        p90_mm=float(np.percentile(bias_mm, 90)),
        p95_mm=float(np.percentile(bias_mm, 95)),
        abs_p90_mm=float(np.percentile(np.abs(bias_mm), 90)),
        label=label,
    )


def synthesize_clear_matte_pair(
    h: int = 120,
    w: int = 160,
    bias_m: float = 0.004,
    noise_std_m: float = 0.0005,
    seed: int = 0,
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Synthetic matte/clear depth + disk mask for scaffolding verify."""
    rng = np.random.default_rng(seed)
    yy, xx = np.mgrid[0:h, 0:w]
    cy, cx = h / 2.0, w / 2.0
    mask = ((yy - cy) ** 2 + (xx - cx) ** 2) <= (min(h, w) * 0.28) ** 2
    # Planar slope in metres
    matte = 0.40 + 0.0002 * (xx - cx) + 0.0001 * (yy - cy)
    clear = matte.copy()
    clear[mask] = matte[mask] + bias_m + rng.normal(0.0, noise_std_m, size=int(mask.sum()))
    return clear.astype(np.float64), matte.astype(np.float64), mask
