"""BioPose-6D (MVP baseline) — 6DoF pose estimation from an object point cloud.

Two stages mirror the spec's coarse/fine registration:

  * PCA on the object cloud gives a full 6DoF pose (R in SO(3), t in R^3) directly
    from principal axes. This is the coarse estimate and is what the MVP demo uses.
  * `icp_point_to_point` is a dependency-free ICP that refines an initial pose
    against a model/CAD sample cloud — the swap point for the Enterprise
    Point-to-Plane / Generalized-ICP + FoundationPose engine.

Poses are returned as `LabwarePose` (quaternion) ready to publish to the /tf store.
"""
from __future__ import annotations

import numpy as np

from ..interfaces.messages import LabwarePose


def _canonical_axes(axes: np.ndarray) -> np.ndarray:
    """Canonicalise PCA axes: 3rd axis up (+z), 1st axis +x, right-handed."""
    axes = axes.copy()
    # minor axis (smallest extent, e.g. plate thickness) should point up
    if axes[2, 2] < 0:
        axes[:, 2] = -axes[:, 2]
    # major axis should point roughly +x for a stable, repeatable frame
    if axes[0, 0] < 0:
        axes[:, 0] = -axes[:, 0]
    # enforce right-handedness by fixing the middle axis
    axes[:, 1] = np.cross(axes[:, 2], axes[:, 0])
    if np.linalg.det(axes) < 0:
        axes[:, 1] = -axes[:, 1]
    return axes


def estimate_pose_pca(points: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Return (R, t, extents) from an object point cloud via PCA.

    `R` columns are the object's major/middle/minor axes in world coordinates,
    `t` is the centroid, `extents` are the full sizes along each axis (metres).
    """
    pts = np.asarray(points, dtype=float)
    c = pts.mean(axis=0)
    X = pts - c
    cov = (X.T @ X) / max(1, pts.shape[0] - 1)
    w, V = np.linalg.eigh(cov)             # ascending eigenvalues
    order = np.argsort(w)[::-1]            # major -> minor
    axes = V[:, order]
    R = _canonical_axes(axes)
    # extents along each axis: full range of the projection
    proj = X @ R
    extents = proj.max(axis=0) - proj.min(axis=0)
    return R, c, extents


def _nearest_indices(src: np.ndarray, target: np.ndarray, chunk: int = 512) -> np.ndarray:
    """Index of the nearest target point for each source point (brute force)."""
    n = src.shape[0]
    out = np.empty(n, dtype=np.int64)
    for start in range(0, n, chunk):
        end = min(start + chunk, n)
        diff = src[start:end, None, :] - target[None, :, :]
        d2 = np.einsum("mnc,mnc->mn", diff, diff)
        out[start:end] = np.argmin(d2, axis=1)
    return out


def icp_point_to_point(source: np.ndarray, target: np.ndarray,
                       init_R: np.ndarray | None = None,
                       init_t: np.ndarray | None = None,
                       max_iter: int = 30, tol: float = 1e-8,
                       trim: float = 1.0):
    """Rigid ICP aligning `source` onto `target`. Returns (R, t, rmse).

    `trim` in (0, 1] keeps only that fraction of best (closest) correspondences
    per iteration — a trimmed-ICP variant that tolerates partial overlap and
    outliers. 1.0 reproduces classic point-to-point ICP.
    """
    R = np.eye(3) if init_R is None else init_R.copy()
    t = np.zeros(3) if init_t is None else init_t.copy()
    src = (R @ source.T).T + t
    prev = np.inf
    rmse = np.inf
    for _ in range(max_iter):
        idx = _nearest_indices(src, target)
        corr = target[idx]
        s_pts, c_pts = src, corr
        if trim < 1.0:
            d2 = np.sum((src - corr) ** 2, axis=1)
            keep = max(3, int(np.ceil(trim * src.shape[0])))
            best = np.argpartition(d2, keep - 1)[:keep]
            s_pts, c_pts = src[best], corr[best]
        mu_s = s_pts.mean(axis=0)
        mu_c = c_pts.mean(axis=0)
        H = (s_pts - mu_s).T @ (c_pts - mu_c)
        U, S, Vt = np.linalg.svd(H)
        d = np.sign(np.linalg.det(Vt.T @ U.T))
        D = np.diag([1.0, 1.0, d])
        Rr = Vt.T @ D @ U.T
        tt = mu_c - Rr @ mu_s
        src = (Rr @ src.T).T + tt
        R = Rr @ R
        t = Rr @ t + tt
        rmse = float(np.sqrt(np.mean(np.sum((s_pts - c_pts) ** 2, axis=1))))
        if abs(prev - rmse) < tol:
            break
        prev = rmse
    return R, t, rmse


def _rot_z(angle: float) -> np.ndarray:
    c, s = np.cos(angle), np.sin(angle)
    return np.array([[c, -s, 0.0], [s, c, 0.0], [0.0, 0.0, 1.0]])


def refine_pose_with_model(points: np.ndarray, model_points: np.ndarray,
                           R0: np.ndarray, t0: np.ndarray,
                           yaw_starts: tuple[float, ...] = (0.0, np.pi / 2, np.pi, 3 * np.pi / 2),
                           trim: float = 0.85, max_points: int = 300,
                           coarse_iter: int = 12) -> tuple[np.ndarray, np.ndarray, float]:
    """Refine a coarse object pose against a CAD/model cloud. Returns (R, t, rmse).

    Registers the *observed* (partial) cloud onto the *full* model — the correct
    direction for partial views: every observed point has a true counterpart on
    the model, whereas model->scene ICP drags unseen faces (e.g. the bottom of a
    plate seen top-down) toward the visible surface and biases the fit.

    Because PCA yaw is unreliable on occluded/truncated views, ICP is restarted
    from several yaw hypotheses about the object's z axis and the lowest-RMSE
    fit wins. For real-time budgets the observed cloud is strided down to
    `max_points` (registration accuracy saturates well below full density) and
    the hypothesis race runs only `coarse_iter` iterations each — the winner
    alone is polished to convergence. The returned (R, t) is the object->world
    pose, with t at the model origin (the true object centre — not the
    visible-surface centroid).
    """
    if points.shape[0] > max_points:
        idx = np.linspace(0, points.shape[0] - 1, max_points).astype(np.int64)
        points = points[idx]

    best: tuple[np.ndarray, np.ndarray, float] | None = None
    for dyaw in yaw_starts:
        R_h = R0 @ _rot_z(dyaw)               # object->world hypothesis
        Rw2o, tw2o = R_h.T, -R_h.T @ t0       # world->object init for scene->model ICP
        R, t, rmse = icp_point_to_point(points, model_points,
                                        init_R=Rw2o, init_t=tw2o, trim=trim,
                                        max_iter=coarse_iter)
        if best is None or rmse < best[2]:
            best = (R, t, rmse)
    R, t, rmse = icp_point_to_point(points, model_points,
                                    init_R=best[0], init_t=best[1], trim=trim)
    R_obj = R.T                                # invert: object->world
    t_obj = -R.T @ t
    return R_obj, t_obj, rmse


class PoseEstimator:
    """BioPose-6D baseline: PCA coarse pose, optional model-based ICP refinement.

    With `refine_with_icp` and a model cloud, the coarse PCA pose is refined by
    registering the observed partial cloud onto the model (multi-start trimmed
    ICP, see `refine_pose_with_model`), which recovers the true object centre
    rather than the visible-surface centroid. Swap point for the Enterprise
    FoundationPose + G-ICP engine that guarantees sub-millimetre accuracy on
    384-well targets.
    """

    def __init__(self, refine_with_icp: bool = False):
        self.refine_with_icp = refine_with_icp

    def estimate(self, points: np.ndarray, label: str, key: str | None = None,
                 frame_id: str = "world", model_points: np.ndarray | None = None,
                 yaw_starts: tuple[float, ...] | None = None) -> LabwarePose:
        R, t, extents = estimate_pose_pca(points)
        confidence = float(np.clip(points.shape[0] / 2000.0, 0.1, 1.0))
        if self.refine_with_icp and model_points is not None and points.shape[0] >= 4:
            kw = {} if yaw_starts is None else {"yaw_starts": yaw_starts}
            R, t, rmse = refine_pose_with_model(points, model_points, R0=R, t0=t, **kw)
            confidence *= float(np.exp(-rmse / 0.01))  # shrink confidence with residual
        return LabwarePose.from_matrix(
            label=label, R=R, t=t, frame_id=frame_id,
            confidence=float(np.clip(confidence, 0.05, 1.0)), key=key,
        )
