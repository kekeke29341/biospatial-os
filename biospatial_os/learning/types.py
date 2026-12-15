"""Shared contracts for the continuous-learning cycle.

Both the lab vertical and the manufacturing vertical speak this schema so a
single flywheel (collect → tag → train → evaluate → promote) can run on either
domain without forking the registry or the gate runner.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass, field
from enum import Enum
from typing import Any


class Domain(str, Enum):
    LAB = "lab"
    MFG = "mfg"


class FailureTag(str, Enum):
    """Coarse tags shared across domains. Domain-specific detail lives in `detail`."""
    OK = "ok"
    POSE_PASS_PHYSICS_FAIL = "pose_pass_physics_fail"  # IIV / fixture-fail pattern
    RULE_VIOLATION = "rule_violation"
    TOLERANCE_MISS = "tolerance_miss"
    REFUSED = "refused"
    GRASP_FAIL = "grasp_fail"
    PLACE_FAIL = "place_fail"
    PERCEPTION_MISS = "perception_miss"
    RETRY_RECOVERED = "retry_recovered"  # failed mid-run, finished OK
    UNKNOWN = "unknown"


@dataclass
class Transition:
    """One decision step. Observations/actions are JSON-serialisable dicts.

    Mutable so an env can revise the terminal reward after post-hoc effects
    (e.g. policy blanks applied after the last plate decision).
    """
    obs: dict[str, Any]
    action: dict[str, Any]
    reward: float
    done: bool
    info: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class EpisodeRecord:
    domain: Domain
    episode_id: str
    seed: int
    policy: str
    success: bool
    tag: FailureTag
    score: dict[str, float]
    transitions: list[Transition] = field(default_factory=list)
    detail: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "domain": self.domain.value,
            "episode_id": self.episode_id,
            "seed": self.seed,
            "policy": self.policy,
            "success": self.success,
            "tag": self.tag.value,
            "score": self.score,
            "transitions": [t.to_dict() for t in self.transitions],
            "detail": self.detail,
        }


@dataclass(frozen=True)
class GateSpec:
    """A named numeric gate. Evaluation fails closed if the key is missing."""
    name: str
    metric: str
    op: str  # ">=", "<=", ">"
    threshold: float

    def check(self, metrics: dict[str, float]) -> tuple[bool, float | None]:
        if self.metric not in metrics:
            return False, None
        value = float(metrics[self.metric])
        ok = {
            ">=": value >= self.threshold,
            "<=": value <= self.threshold,
            ">": value > self.threshold,
        }.get(self.op)
        if ok is None:
            raise ValueError(f"unsupported gate op: {self.op}")
        return ok, value


@dataclass
class CycleReport:
    domain: Domain
    cycle_id: str
    n_collect: int
    n_train: int
    baseline_metrics: dict[str, float]
    learned_metrics: dict[str, float]
    gates: list[dict[str, Any]]
    promoted: bool
    artifact_uri: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)
