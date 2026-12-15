"""ChArUco board pose GT (optional OpenCV contrib).

Install for real images:
  pip install opencv-contrib-python

Synthetic path uses a numpy PnP (DLT + Gauss-Newton) so scaffolding works
without OpenCV. Real capture should use `estimate_charuco_pose_cv2`.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import numpy as np


INSTALL_OPENCV = (
    "ChArUco real-image path needs OpenCV contrib:\n"
    "  pip install opencv-contrib-python\n"
)


@dataclass(frozen=True)
class CharucoBoardSpec:
    squares_x: int = 5
    squares_y: int = 7
    square_length_m: float = 0.04
    marker_length_m: float = 0.03
    dictionary: str = "DICT_4X4_50"


@dataclass(frozen=True)
class PoseGT:
    R: np.ndarray  # 3x3
    t: np.ndarray  # 3,
    n_corners: int
    reproj_rmse_px: float
    backend: str


def board_object_points(spec: CharucoBoardSpec) -> np.ndarray:
    """Chessboard inner corner coordinates in board frame (metres), row-major."""
    nx = spec.squares_x - 1
    ny = spec.squares_y - 1
    pts = []
    for j in range(ny):
        for i in range(nx):
            pts.append(
                [
                    (i + 1) * spec.square_length_m,
                    (j + 1) * spec.square_length_m,
                    0.0,
                ]
            )
    return np.asarray(pts, dtype=np.float64)


def project_points(X: np.ndarray, R: np.ndarray, t: np.ndarray, K: np.ndarray) -> np.ndarray:
    """Perspective project Nx3 world points → Nx2 pixels."""
    Xc = (R @ X.T).T + t.reshape(1, 3)
    z = np.clip(Xc[:, 2], 1e-9, None)
    u = K[0, 0] * (Xc[:, 0] / z) + K[0, 2]
    v = K[1, 1] * (Xc[:, 1] / z) + K[1, 2]
    return np.stack([u, v], axis=1)


def solve_pnp_numpy(
    object_pts: np.ndarray,
    image_pts: np.ndarray,
    K: np.ndarray,
    n_iter: int = 20,
) -> tuple[np.ndarray, np.ndarray, float]:
    """Minimal PnP for planar/non-planar points (DLT init + LM-ish refine)."""
    obj = np.asarray(object_pts, dtype=np.float64)
    img = np.asarray(image_pts, dtype=np.float64)
    if obj.shape[0] < 4:
        raise ValueError("need ≥4 correspondences")
    Kinv = np.linalg.inv(K)
    # Normalized image coords
    ones = np.ones((img.shape[0], 1))
    xy = (Kinv @ np.hstack([img, ones]).T).T[:, :2]

    # DLT for homography if planar (z≈0)
    if np.allclose(obj[:, 2], 0.0, atol=1e-9):
        A = []
        for (X, Y, _), (x, y) in zip(obj, xy):
            A.append([X, Y, 1, 0, 0, 0, -x * X, -x * Y, -x])
            A.append([0, 0, 0, X, Y, 1, -y * X, -y * Y, -y])
        A = np.asarray(A, dtype=np.float64)
        _, _, Vt = np.linalg.svd(A)
        H = Vt[-1].reshape(3, 3)
        # H = [r1 r2 t] up to scale (normalized coords → K=I)
        lam = 1.0 / max(np.linalg.norm(H[:, 0]), 1e-12)
        r1 = lam * H[:, 0]
        r2 = lam * H[:, 1]
        t = lam * H[:, 2]
        r3 = np.cross(r1, r2)
        R = np.stack([r1, r2, r3], axis=1)
        U, _, Vt = np.linalg.svd(R)
        R = U @ Vt
        if np.linalg.det(R) < 0:
            R = U @ np.diag([1.0, 1.0, -1.0]) @ Vt
        if t[2] < 0:
            R[:, 0] *= -1
            R[:, 1] *= -1
            t = -t
    else:
        R = np.eye(3)
        t = np.array([0.0, 0.0, 1.0])

    def _rmse(R_, t_) -> float:
        proj = project_points(obj, R_, t_, K)
        return float(np.sqrt(np.mean(np.sum((proj - img) ** 2, axis=1))))

    best_R, best_t, best_rmse = R, t.astype(np.float64), _rmse(R, t)

    # Gauss-Newton with step rejection (noise can flip the planar DLT)
    for _ in range(n_iter):
        Xc = (best_R @ obj.T).T + best_t.reshape(1, 3)
        z = np.clip(Xc[:, 2], 1e-9, None)
        pred = np.stack([Xc[:, 0] / z, Xc[:, 1] / z], axis=1)
        err = (pred - xy).reshape(-1)
        eps = 1e-6
        J = np.zeros((err.size, 6), dtype=np.float64)
        for k, delta in enumerate(np.eye(6) * eps):
            R2, t2 = _perturb_pose(best_R, best_t, delta)
            Xc2 = (R2 @ obj.T).T + t2.reshape(1, 3)
            z2 = np.clip(Xc2[:, 2], 1e-9, None)
            pred2 = np.stack([Xc2[:, 0] / z2, Xc2[:, 1] / z2], axis=1)
            J[:, k] = (pred2 - pred).reshape(-1) / eps
        try:
            step, *_ = np.linalg.lstsq(J, -err, rcond=None)
        except np.linalg.LinAlgError:
            break
        R_try, t_try = _perturb_pose(best_R, best_t, step)
        if t_try[2] < 0:
            continue
        rmse_try = _rmse(R_try, t_try)
        if rmse_try < best_rmse:
            best_R, best_t, best_rmse = R_try, t_try, rmse_try
        if np.linalg.norm(step) < 1e-9:
            break

    return best_R, best_t.astype(np.float64), best_rmse


def _perturb_pose(R: np.ndarray, t: np.ndarray, delta: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    wx, wy, wz, tx, ty, tz = delta
    w = np.array([wx, wy, wz], dtype=np.float64)
    theta = np.linalg.norm(w)
    if theta < 1e-12:
        dR = np.eye(3)
    else:
        k = w / theta
        K = np.array(
            [[0, -k[2], k[1]], [k[2], 0, -k[0]], [-k[1], k[0], 0]],
            dtype=np.float64,
        )
        dR = np.eye(3) + np.sin(theta) * K + (1 - np.cos(theta)) * (K @ K)
    return dR @ R, t + np.array([tx, ty, tz], dtype=np.float64)


def synthetic_charuco_verify(
    spec: CharucoBoardSpec | None = None,
    noise_px: float = 0.25,
    seed: int = 0,
) -> PoseGT:
    """Project a known board pose, corrupt pixels, recover pose — scaffolding check."""
    spec = spec or CharucoBoardSpec()
    rng = np.random.default_rng(seed)
    obj = board_object_points(spec)
    K = np.array([[600.0, 0.0, 320.0], [0.0, 600.0, 240.0], [0.0, 0.0, 1.0]])
    # Look-at pose: board ~0.5m in front, slight tilt
    yaw = np.deg2rad(12.0)
    pitch = np.deg2rad(-8.0)
    cy, sy = np.cos(yaw), np.sin(yaw)
    cp, sp = np.cos(pitch), np.sin(pitch)
    Rz = np.array([[cy, -sy, 0], [sy, cy, 0], [0, 0, 1]])
    Rx = np.array([[1, 0, 0], [0, cp, -sp], [0, sp, cp]])
    R_gt = Rz @ Rx
    t_gt = np.array([0.02, -0.01, 0.55])
    img = project_points(obj, R_gt, t_gt, K)
    img = img + rng.normal(0.0, noise_px, size=img.shape)
    R, t, rmse = solve_pnp_numpy(obj, img, K)
    # If planar DLT chose the reflected ambiguity, flip once and keep the better.
    if rmse > max(2.0, 5.0 * noise_px):
        R_alt = R.copy()
        R_alt[:, 0] *= -1
        R_alt[:, 1] *= -1
        t_alt = -t
        proj = project_points(obj, R_alt, t_alt, K)
        rmse_alt = float(np.sqrt(np.mean(np.sum((proj - img) ** 2, axis=1))))
        if rmse_alt < rmse:
            R, t, rmse = R_alt, t_alt, rmse_alt
    return PoseGT(R=R, t=t, n_corners=obj.shape[0], reproj_rmse_px=rmse, backend="numpy_synthetic")


def estimate_charuco_pose_cv2(
    gray: np.ndarray,
    K: np.ndarray,
    dist: np.ndarray | None = None,
    spec: CharucoBoardSpec | None = None,
) -> PoseGT:
    """Detect ChArUco corners with OpenCV and estimate pose."""
    try:
        import cv2
    except ImportError as exc:
        raise ImportError(INSTALL_OPENCV) from exc
    if not hasattr(cv2, "aruco"):
        raise ImportError(INSTALL_OPENCV + "(cv2.aruco missing — need opencv-contrib-python)")

    spec = spec or CharucoBoardSpec()
    dist = np.zeros(5) if dist is None else np.asarray(dist, dtype=np.float64)
    dictionary = cv2.aruco.getPredefinedDictionary(getattr(cv2.aruco, spec.dictionary))
    board = cv2.aruco.CharucoBoard(
        (spec.squares_x, spec.squares_y),
        spec.square_length_m,
        spec.marker_length_m,
        dictionary,
    )
    params = cv2.aruco.DetectorParameters()
    detector = cv2.aruco.ArucoDetector(dictionary, params)
    corners, ids, _ = detector.detectMarkers(gray)
    if ids is None or len(ids) == 0:
        raise RuntimeError("no ArUco markers detected")
    _, charuco_corners, charuco_ids = cv2.aruco.interpolateCornersCharuco(
        corners, ids, gray, board
    )
    if charuco_ids is None or len(charuco_ids) < 4:
        raise RuntimeError("insufficient ChArUco corners")
    ok, rvec, tvec = cv2.aruco.estimatePoseCharucoBoard(
        charuco_corners, charuco_ids, board, K, dist, None, None
    )
    if not ok:
        raise RuntimeError("estimatePoseCharucoBoard failed")
    R, _ = cv2.Rodrigues(rvec)
    obj = board.getChessboardCorners()
    # map detected ids
    obj_pts = obj[charuco_ids.flatten()]
    img_pts = charuco_corners.reshape(-1, 2)
    proj, _ = cv2.projectPoints(obj_pts, rvec, tvec, K, dist)
    proj = proj.reshape(-1, 2)
    rmse = float(np.sqrt(np.mean(np.sum((proj - img_pts) ** 2, axis=1))))
    return PoseGT(
        R=np.asarray(R, dtype=np.float64),
        t=np.asarray(tvec, dtype=np.float64).reshape(3),
        n_corners=int(len(charuco_ids)),
        reproj_rmse_px=rmse,
        backend="opencv_charuco",
    )


def pose_to_dict(pose: PoseGT) -> dict[str, Any]:
    return {
        "R": pose.R.tolist(),
        "t": pose.t.tolist(),
        "n_corners": pose.n_corners,
        "reproj_rmse_px": pose.reproj_rmse_px,
        "backend": pose.backend,
    }
