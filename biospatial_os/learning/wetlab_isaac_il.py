"""Task-conditioned reach on the Isaac wet-lab cell.

The student sees its own hand position and which of four tasks was asked.
It does not see the registered point. A linear map is enough to memorize
"step toward that task's point." The gates are declared here, before a run.

Free-space carrying stays the existing IK. The hybrid gate is that handoff,
not a second network.
"""
from __future__ import annotations

from typing import Any

import numpy as np

TASKS = ("pipette_p200", "well_plate_0", "well_plate_2", "tip_p200_0")
STEP_M = 0.02
DRIFT_M = 0.02
STUDENT_MEAN_M = 0.05
STUDENT_HIT_M = 0.02
STUDENT_HITS = 2
HYBRID_HITS = 4
LIFT_DZ_M = 0.04
LIFT_SLIP_M = 0.03


def clip_step(delta: np.ndarray, limit: float = STEP_M) -> np.ndarray:
    step = np.asarray(delta, dtype=float)
    length = float(np.linalg.norm(step))
    if length <= limit or length < 1e-9:
        return step
    return step * (limit / length)


def one_hot(task_index: int, n: int = len(TASKS)) -> np.ndarray:
    row = np.zeros(n, dtype=float)
    row[int(task_index)] = 1.0
    return row


def train_delta(states: np.ndarray, actions: np.ndarray, l2: float = 1e-3) -> dict[str, Any]:
    """Ridge map from hand position plus task id onto a cartesian step."""
    raw = np.asarray(states, dtype=float)
    target = np.asarray(actions, dtype=float)
    if raw.ndim != 2 or target.ndim != 2 or len(raw) != len(target) or len(raw) < 4:
        raise ValueError("need at least 4 state/action rows")
    mean = raw.mean(axis=0)
    std = np.maximum(raw.std(axis=0), 1e-6)
    scaled = (raw - mean) / std
    design = np.concatenate([scaled, np.ones((len(scaled), 1))], axis=1)
    gram = design.T @ design + l2 * np.eye(design.shape[1])
    weight = np.linalg.solve(gram, design.T @ target)
    return {"mean": mean, "std": std, "weight": weight}


def act(model: dict[str, Any], hand: np.ndarray, task: np.ndarray,
        limit: float = STEP_M) -> np.ndarray:
    state = np.concatenate([np.asarray(hand, dtype=float), np.asarray(task, dtype=float)])
    scaled = (state - model["mean"]) / model["std"]
    design = np.concatenate([scaled, [1.0]])
    return clip_step(design @ model["weight"], limit)


def rollout(model: dict[str, Any], home: np.ndarray, task_index: int,
            steps: int = 40) -> np.ndarray:
    hand = np.asarray(home, dtype=float).copy()
    task = one_hot(task_index)
    for _ in range(steps):
        hand = hand + act(model, hand, task)
    return hand


def straight_samples(home: np.ndarray, target: np.ndarray, task_index: int,
                     n: int = 16) -> tuple[np.ndarray, np.ndarray]:
    """Expert labels along the segment. The action is a step toward the point."""
    home = np.asarray(home, dtype=float)
    target = np.asarray(target, dtype=float)
    states = []
    actions = []
    task = one_hot(task_index)
    for t in np.linspace(0.0, 1.0, n):
        hand = (1.0 - t) * home + t * target
        states.append(np.concatenate([hand, task]))
        actions.append(target - hand)
    return np.stack(states), np.stack(actions)


def judge_drift(max_drift_m: float) -> bool:
    return float(max_drift_m) <= DRIFT_M


def judge_student(gaps_m: list[float]) -> dict[str, Any]:
    gaps = [float(g) for g in gaps_m]
    mean = float(np.mean(gaps)) if gaps else float("inf")
    hits = sum(g <= STUDENT_HIT_M for g in gaps)
    return {
        "mean_m": mean,
        "hits": hits,
        "n": len(gaps),
        "pass": bool(gaps) and mean <= STUDENT_MEAN_M and hits >= STUDENT_HITS,
    }


def judge_hybrid(gaps_m: list[float]) -> dict[str, Any]:
    gaps = [float(g) for g in gaps_m]
    hits = sum(g <= STUDENT_HIT_M for g in gaps)
    return {
        "hits": hits,
        "n": len(gaps),
        "pass": len(gaps) >= HYBRID_HITS and hits >= HYBRID_HITS,
    }


def judge_lift(dz_m: float, slip_m: float) -> bool:
    return float(dz_m) >= LIFT_DZ_M and float(slip_m) <= LIFT_SLIP_M
