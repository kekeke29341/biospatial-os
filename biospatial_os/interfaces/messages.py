"""Message dataclasses shared across the pipeline (OSS layer).

These mirror the ROS 2 custom messages named in the spec (e.g. `LabwarePose.msg`).
Poses are 6DoF: a translation in metres plus a rotation. We store rotation as a
unit quaternion (x, y, z, w) and provide matrix/Euler conversions so downstream
motion code can consume whichever form it needs.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field, asdict
from typing import Any

import numpy as np


# --- Rotation helpers -------------------------------------------------------
def matrix_to_quaternion(R: np.ndarray) -> tuple[float, float, float, float]:
    """Convert a 3x3 rotation matrix to a quaternion (x, y, z, w)."""
    R = np.asarray(R, dtype=float)
    t = np.trace(R)
    if t > 0.0:
        s = math.sqrt(t + 1.0) * 2.0
        w = 0.25 * s
        x = (R[2, 1] - R[1, 2]) / s
        y = (R[0, 2] - R[2, 0]) / s
        z = (R[1, 0] - R[0, 1]) / s
    else:
        i = int(np.argmax([R[0, 0], R[1, 1], R[2, 2]]))
        if i == 0:
            s = math.sqrt(1.0 + R[0, 0] - R[1, 1] - R[2, 2]) * 2.0
            w = (R[2, 1] - R[1, 2]) / s
            x = 0.25 * s
            y = (R[0, 1] + R[1, 0]) / s
            z = (R[0, 2] + R[2, 0]) / s
        elif i == 1:
            s = math.sqrt(1.0 + R[1, 1] - R[0, 0] - R[2, 2]) * 2.0
            w = (R[0, 2] - R[2, 0]) / s
            x = (R[0, 1] + R[1, 0]) / s
            y = 0.25 * s
            z = (R[1, 2] + R[2, 1]) / s
        else:
            s = math.sqrt(1.0 + R[2, 2] - R[0, 0] - R[1, 1]) * 2.0
            w = (R[1, 0] - R[0, 1]) / s
            x = (R[0, 2] + R[2, 0]) / s
            y = (R[1, 2] + R[2, 1]) / s
            z = 0.25 * s
    q = np.array([x, y, z, w], dtype=float)
    q /= np.linalg.norm(q)
    return float(q[0]), float(q[1]), float(q[2]), float(q[3])


def quaternion_to_matrix(q: tuple[float, float, float, float]) -> np.ndarray:
    """Convert a quaternion (x, y, z, w) to a 3x3 rotation matrix."""
    x, y, z, w = q
    n = math.sqrt(x * x + y * y + z * z + w * w)
    if n == 0.0:
        return np.eye(3)
    x, y, z, w = x / n, y / n, z / n, w / n
    return np.array([
        [1 - 2 * (y * y + z * z), 2 * (x * y - z * w),     2 * (x * z + y * w)],
        [2 * (x * y + z * w),     1 - 2 * (x * x + z * z), 2 * (y * z - x * w)],
        [2 * (x * z - y * w),     2 * (y * z + x * w),     1 - 2 * (x * x + y * y)],
    ], dtype=float)


def quaternion_to_euler(q: tuple[float, float, float, float]) -> tuple[float, float, float]:
    """Return (roll, pitch, yaw) in radians from quaternion (x, y, z, w)."""
    x, y, z, w = q
    # roll (x-axis)
    sinr_cosp = 2 * (w * x + y * z)
    cosr_cosp = 1 - 2 * (x * x + y * y)
    roll = math.atan2(sinr_cosp, cosr_cosp)
    # pitch (y-axis)
    sinp = 2 * (w * y - z * x)
    pitch = math.copysign(math.pi / 2, sinp) if abs(sinp) >= 1 else math.asin(sinp)
    # yaw (z-axis)
    siny_cosp = 2 * (w * z + x * y)
    cosy_cosp = 1 - 2 * (y * y + z * z)
    yaw = math.atan2(siny_cosp, cosy_cosp)
    return roll, pitch, yaw


# --- Messages ---------------------------------------------------------------
@dataclass
class LabwarePose:
    """6DoF pose of a detected piece of labware in a named frame.

    Analogous to `LabwarePose.msg`. `translation` is (x, y, z) metres and
    `rotation` is a quaternion (x, y, z, w). `confidence` in [0, 1].
    """
    label: str
    frame_id: str = "world"
    translation: tuple[float, float, float] = (0.0, 0.0, 0.0)
    rotation: tuple[float, float, float, float] = (0.0, 0.0, 0.0, 1.0)
    confidence: float = 1.0
    key: str | None = None  # labware registry key, if known

    @property
    def position(self) -> np.ndarray:
        return np.asarray(self.translation, dtype=float)

    @property
    def rotation_matrix(self) -> np.ndarray:
        return quaternion_to_matrix(self.rotation)

    @property
    def euler(self) -> tuple[float, float, float]:
        """(roll, pitch, yaw) in radians."""
        return quaternion_to_euler(self.rotation)

    @classmethod
    def from_matrix(cls, label: str, R: np.ndarray, t: np.ndarray, **kw: Any) -> "LabwarePose":
        return cls(
            label=label,
            translation=(float(t[0]), float(t[1]), float(t[2])),
            rotation=matrix_to_quaternion(R),
            **kw,
        )

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class DetectedObject:
    """A 2D detection: label plus a boolean instance mask (H x W)."""
    label: str
    mask: np.ndarray
    key: str | None = None
    score: float = 1.0


@dataclass
class MotionPrimitive:
    """A low-level action the motion layer knows how to execute."""
    kind: str  # "pick" | "place" | "move" | "home" | "navigate"
    target_label: str | None = None
    destination_label: str | None = None
    params: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "kind": self.kind,
            "target_label": self.target_label,
            "destination_label": self.destination_label,
            "params": self.params,
        }


@dataclass
class TaskStep:
    """One node of the task graph: an intent plus its motion primitives."""
    intent: str
    primitives: list[MotionPrimitive] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {"intent": self.intent, "primitives": [p.to_dict() for p in self.primitives]}


@dataclass
class TaskGraph:
    """Structured protocol produced by the VLM protocol parser."""
    instruction: str
    steps: list[TaskStep] = field(default_factory=list)
    source: str = "fallback"  # "claude" | "fallback"

    def to_dict(self) -> dict[str, Any]:
        return {
            "instruction": self.instruction,
            "source": self.source,
            "steps": [s.to_dict() for s in self.steps],
        }
