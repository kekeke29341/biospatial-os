"""Tip-rack fiducial registration: rack pose from 4 markers, tips from pitch.

Pure numpy. Produces, for each tip, the error between where the robot will put
the nozzle and where the tip mouth really is — expressed in the tip's frame
(lateral, along-axis, relative tilt) so it can drive ``pipette_pressfit``.
"""
from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np

MM = 1e-3


@dataclass(frozen=True)
class RackSpec:
    rows: int = 8
    cols: int = 12
    pitch: float = 9.0 * MM
    fiducial_margin: float = 5.0 * MM

    def tip_points(self) -> np.ndarray:
        """Tip-mouth positions in the rack frame (N×3), rack-top centre = origin."""
        xs = (np.arange(self.cols) - (self.cols - 1) / 2.0) * self.pitch
        ys = (np.arange(self.rows) - (self.rows - 1) / 2.0) * self.pitch
        gx, gy = np.meshgrid(xs, ys)
        return np.stack([gx.ravel(), gy.ravel(), np.zeros(gx.size)], axis=1)

    def fiducial_points(self) -> np.ndarray:
        hx = (self.cols - 1) / 2.0 * self.pitch + self.fiducial_margin
        hy = (self.rows - 1) / 2.0 * self.pitch + self.fiducial_margin
        return np.array([[-hx, -hy, 0.0], [hx, -hy, 0.0], [hx, hy, 0.0], [-hx, hy, 0.0]])


@dataclass(frozen=True)
class ErrorModel:
    sigma_marker: float = 0.5 * MM     # per-fiducial centre, isotropic 3-D
    sigma_seat: float = 0.15 * MM      # tip play in its hole (lateral)
    sigma_robot: float = 0.10 * MM     # position repeatability
    sigma_robot_deg: float = 0.1       # orientation repeatability


def rot(rx: float, ry: float, rz: float) -> np.ndarray:
    cx, sx, cy, sy, cz, sz = (math.cos(rx), math.sin(rx), math.cos(ry),
                              math.sin(ry), math.cos(rz), math.sin(rz))
    Rx = np.array([[1, 0, 0], [0, cx, -sx], [0, sx, cx]])
    Ry = np.array([[cy, 0, sy], [0, 1, 0], [-sy, 0, cy]])
    Rz = np.array([[cz, -sz, 0], [sz, cz, 0], [0, 0, 1]])
    return Rz @ Ry @ Rx


def kabsch(src: np.ndarray, dst: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """R, t minimising ||R src + t − dst||."""
    cs, cd = src.mean(0), dst.mean(0)
    H = (src - cs).T @ (dst - cd)
    U, _, Vt = np.linalg.svd(H)
    d = np.sign(np.linalg.det(Vt.T @ U.T))
    D = np.diag([1.0, 1.0, d])
    R = Vt.T @ D @ U.T
    return R, cd - R @ cs


def sample_true_pose(rng: np.random.Generator) -> tuple[np.ndarray, np.ndarray]:
    R = rot(math.radians(rng.uniform(-1, 1)), math.radians(rng.uniform(-1, 1)),
            math.radians(rng.uniform(-10, 10)))
    t = np.array([rng.uniform(-0.02, 0.02), rng.uniform(-0.02, 0.02), 0.0])
    return R, t


def tip_errors(rng: np.random.Generator, spec: RackSpec | None = None,
               em: ErrorModel | None = None) -> dict[str, np.ndarray]:
    """One rack registration → per-tip (lateral m, along-axis m, tilt deg, phi)."""
    spec = spec or RackSpec()
    em = em or ErrorModel()
    R_t, t_t = sample_true_pose(rng)
    fid = spec.fiducial_points()
    meas = (R_t @ fid.T).T + t_t + rng.normal(0, em.sigma_marker, fid.shape)
    R_e, t_e = kabsch(fid, meas)

    tips = spec.tip_points()
    n = len(tips)
    play = np.zeros_like(tips)
    play[:, :2] = rng.normal(0, em.sigma_seat, (n, 2))
    true_mouth = (R_t @ (tips + play).T).T + t_t
    cmd = (R_e @ tips.T).T + t_e + rng.normal(0, em.sigma_robot, (n, 3))
    err = cmd - true_mouth                       # world frame
    err_tip = (R_t.T @ err.T).T                  # true tip frame (axis = z)
    lateral = np.hypot(err_tip[:, 0], err_tip[:, 1])
    phi = np.arctan2(err_tip[:, 1], err_tip[:, 0])
    along = err_tip[:, 2]                        # + = commanded mouth above true
    # Nozzle axis follows the estimated rack normal (+ robot orientation noise).
    z_true = R_t[:, 2]
    tilts = np.empty(n)
    for i in range(n):
        Rn = R_e @ rot(*np.radians(rng.normal(0, em.sigma_robot_deg, 3)))
        c = float(np.clip(abs(Rn[:, 2] @ z_true), -1, 1))
        tilts[i] = math.degrees(math.acos(c))
    rack_trans_err = float(np.linalg.norm(t_e - t_t))
    rack_rot_err = float(math.degrees(math.acos(np.clip((np.trace(R_e.T @ R_t) - 1) / 2, -1, 1))))
    return {"lateral": lateral, "along": along, "tilt_deg": tilts, "phi": phi,
            "rack_trans_err_m": rack_trans_err, "rack_rot_err_deg": rack_rot_err}
