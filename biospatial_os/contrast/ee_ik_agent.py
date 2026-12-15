"""C1 contrast: generic EE+IK / nearest placement vs BioSpatial lab policy.

Arm-free v0 — same Lab Placement Bench surface as L1, but the *generic* agent
is the Track-C stand-in for "LLM said go to pose, IK did the rest" with no lab
rules. BioSpatial side is ``lab_policy`` (map + mass_balanced_refuse + reseat).

Gate (roadmap C1): on the rule-aware tidy task, BioSpatial completion /
instrument lead ≥ 20 pt.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from biospatial_os.labbench.placement import LabPlacementBench, run_ablation


@dataclass(frozen=True)
class ContrastResult:
    n: int
    generic: dict[str, Any]
    biospatial: dict[str, Any]
    delta_completion: float
    delta_instrument: float
    gate_c1_pass: bool
    threshold: float = 0.20

    def to_dict(self) -> dict[str, Any]:
        return {
            "n": self.n,
            "generic": self.generic,
            "biospatial": self.biospatial,
            "delta_completion": self.delta_completion,
            "delta_instrument": self.delta_instrument,
            "gate_c1_pass": self.gate_c1_pass,
            "threshold": self.threshold,
        }


class EeIkAgent:
    """Label for the generic agent — nearest nest + generic_nearest centrifuge."""

    name = "ee_ik_nearest"


def run_contrast(n: int = 100, seed0: int = 0) -> ContrastResult:
    raw = run_ablation(n=n, seed0=seed0, policies=("nearest", "lab_policy"))
    generic = raw["policies"]["nearest"]
    bio = raw["policies"]["lab_policy"]
    d_comp = bio["completion_rate"] - generic["completion_rate"]
    d_inst = bio["instrument_ok_rate"] - generic["instrument_ok_rate"]
    # C1: either completion or instrument gap ≥ 20 pt on the rule-aware task.
    gate = d_comp >= 0.20 or d_inst >= 0.20
    return ContrastResult(
        n=n,
        generic=generic,
        biospatial=bio,
        delta_completion=d_comp,
        delta_instrument=d_inst,
        gate_c1_pass=gate,
    )
