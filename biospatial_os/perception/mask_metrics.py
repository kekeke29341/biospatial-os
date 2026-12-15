"""Mask IoU and holdout helpers for P1 eval (dependency-light)."""
from __future__ import annotations

from typing import Iterable, Sequence

import numpy as np


def mask_iou(pred: np.ndarray, gt: np.ndarray) -> float:
    """Binary mask Intersection-over-Union. Empty∪empty → 1.0."""
    p = np.asarray(pred, dtype=bool)
    g = np.asarray(gt, dtype=bool)
    inter = np.logical_and(p, g).sum(dtype=np.int64)
    union = np.logical_or(p, g).sum(dtype=np.int64)
    if union == 0:
        return 1.0
    return float(inter) / float(union)


def per_class_iou(
    preds: dict[str, np.ndarray],
    gts: dict[str, np.ndarray],
    classes: Sequence[str] | None = None,
) -> dict[str, float]:
    keys = list(classes) if classes is not None else sorted(set(preds) | set(gts))
    out: dict[str, float] = {}
    for k in keys:
        p = preds.get(k)
        g = gts.get(k)
        if p is None and g is None:
            continue
        if p is None:
            p = np.zeros_like(g, dtype=bool)
        if g is None:
            g = np.zeros_like(p, dtype=bool)
        out[k] = mask_iou(p, g)
    return out


def holdout_split(
    ids: Sequence[str],
    holdout_frac: float = 0.25,
    seed: int = 0,
) -> tuple[list[str], list[str]]:
    """Deterministic train / holdout split (holdout = evaluation set)."""
    if not 0.0 < holdout_frac < 1.0:
        raise ValueError("holdout_frac must be in (0, 1)")
    ids_list = list(ids)
    rng = np.random.default_rng(seed)
    order = rng.permutation(len(ids_list))
    n_hold = max(1, int(round(len(ids_list) * holdout_frac)))
    hold_idx = set(int(i) for i in order[:n_hold])
    holdout = [ids_list[i] for i in range(len(ids_list)) if i in hold_idx]
    train = [ids_list[i] for i in range(len(ids_list)) if i not in hold_idx]
    return train, holdout


def mean_iou(ious: Iterable[float]) -> float:
    vals = list(ious)
    if not vals:
        return float("nan")
    return float(np.mean(vals))
