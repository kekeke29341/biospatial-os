"""The RGB-D capture contract consumed by perception (simulator-free).

Any backend (PyBullet, Isaac Sim, a real camera driver) fills this in; see
docs/isaac-integration.md for the exact field semantics.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np


@dataclass
class Frame:
    """A single RGB-D capture plus the matrices used to produce it."""
    rgb: np.ndarray          # (H, W, 3) uint8
    depth: np.ndarray        # (H, W) float, non-linear depth buffer in [0, 1]
    seg: np.ndarray          # (H, W) int32 segmentation buffer
    view_matrix: tuple       # flat length-16 (column-major, OpenGL convention)
    proj_matrix: tuple       # flat length-16 (column-major, OpenGL convention)
    width: int
    height: int
