"""BioDepth-Core (MVP baseline) — transparent-labware depth handling.

The spec's core moat is recovering the depth of transparent / translucent bio
labware, whose active-stereo/ToF returns are corrupted by refraction and specular
highlights. We cannot run the neural depth-completion network on this Mac, so the
MVP does two honest things:

  1. `inject_transparency_noise` — a *sensor model* that corrupts the depth buffer
     over translucent regions (gaussian jitter + random dropouts), so the rest of
     the pipeline actually has to cope with realistic artifacts.
  2. `BaselineDepthCompleter` — a cheap, dependency-free hole-filler that restores
     dropped pixels from valid neighbours.

`DepthCompleter` is the swap point for the Enterprise `BioDepth-Core` network.
"""
from __future__ import annotations

from abc import ABC, abstractmethod

import numpy as np


# --- depth-buffer <-> linear (eye) depth ------------------------------------
def buffer_to_linear(buf: np.ndarray, near: float, far: float) -> np.ndarray:
    """OpenGL non-linear depth buffer [0,1] -> linear eye depth in metres."""
    buf = np.asarray(buf, dtype=float)
    return far * near / (far - (far - near) * buf)


def linear_to_buffer(z: np.ndarray, near: float, far: float) -> np.ndarray:
    """Inverse of `buffer_to_linear`."""
    z = np.asarray(z, dtype=float)
    return (far - far * near / z) / (far - near)


def inject_transparency_noise(
    depth_buffer: np.ndarray,
    mask: np.ndarray,
    near: float,
    far: float,
    std: float,
    dropout: float,
    rng: np.random.Generator,
) -> np.ndarray:
    """Corrupt depth over `mask` to mimic refraction/specular artifacts.

    Adds gaussian noise (std in metres) in linear depth space and randomly drops
    pixels (set to far plane / "no return"). Returns a new depth buffer.
    """
    depth = np.asarray(depth_buffer, dtype=float).copy()
    m = np.asarray(mask, dtype=bool)
    if not m.any():
        return depth

    lin = buffer_to_linear(depth[m], near, far)
    # Optional systematic bias (C2 occlusion/refraction condition).
    try:
        from ..config import SIM
        bias = float(getattr(SIM, "depth_bias_m", 0.0) or 0.0)
    except Exception:  # noqa: BLE001
        bias = 0.0
    if bias:
        lin = lin + bias
    if std > 0.0:
        lin = lin + rng.normal(0.0, std, size=lin.shape)
    lin = np.clip(lin, near, far)
    depth[m] = linear_to_buffer(lin, near, far)

    if dropout > 0.0:
        drop = rng.random(depth.shape) < dropout
        depth[m & drop] = 1.0  # far plane == no return
    return depth


class DepthCompleter(ABC):
    """Fills invalid depth (dropouts) — swap point for the neural BioDepth-Core."""

    @abstractmethod
    def complete(self, depth_buffer: np.ndarray, mask: np.ndarray) -> np.ndarray:
        ...


class BaselineDepthCompleter(DepthCompleter):
    """Iterative neighbour-fill of holes inside a region of interest.

    Dependency-free stand-in for a learned completion network. Holes (buffer at
    the far plane) inside `mask` are filled by averaging valid 4-neighbours,
    iterated until filled or `max_iter` is reached.
    """

    def __init__(self, max_iter: int = 64):
        self.max_iter = max_iter

    def complete(self, depth_buffer: np.ndarray, mask: np.ndarray) -> np.ndarray:
        depth = np.asarray(depth_buffer, dtype=float).copy()
        roi = np.asarray(mask, dtype=bool)
        far_plane = depth >= (1.0 - 1e-6)
        holes = roi & far_plane
        if not holes.any():
            return depth

        # Mark holes as NaN, iteratively replace with mean of valid neighbours.
        work = depth.copy()
        work[holes] = np.nan
        for _ in range(self.max_iter):
            nan_mask = np.isnan(work)
            if not (nan_mask & roi).any():
                break
            neigh_sum = np.zeros_like(work)
            neigh_cnt = np.zeros_like(work)
            for shift, axis in ((1, 0), (-1, 0), (1, 1), (-1, 1)):
                rolled = np.roll(work, shift, axis=axis)
                valid = ~np.isnan(rolled)
                neigh_sum[valid] += rolled[valid]
                neigh_cnt[valid] += 1.0
            fillable = nan_mask & roi & (neigh_cnt > 0)
            work[fillable] = neigh_sum[fillable] / neigh_cnt[fillable]

        # Any pixel still NaN could not be reached; leave it at far plane.
        still = np.isnan(work)
        work[still] = 1.0
        return work
