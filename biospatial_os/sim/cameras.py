"""RGB-D camera capture in PyBullet (top-down and eye-in-hand).

Returns the RGB image, the raw non-linear depth buffer, the segmentation buffer,
and the view/projection matrices needed by `perception.pointcloud`.
"""
from __future__ import annotations

import numpy as np
import pybullet as p

from ..config import CameraConfig, TOP_DOWN_CAMERA, EYE_IN_HAND_CAMERA, WORKSPACE
from ..interfaces.frame import Frame  # noqa: F401  (re-exported contract)


class Camera:
    """An RGB-D camera with fixed intrinsics; extrinsics supplied per capture."""

    def __init__(self, cfg: CameraConfig, renderer: int | None = None):
        self.cfg = cfg
        # Tiny (CPU) renderer is the reliable default on headless / non-NVIDIA hosts.
        self.renderer = renderer if renderer is not None else p.ER_TINY_RENDERER
        self.proj_matrix = p.computeProjectionMatrixFOV(
            fov=cfg.fov, aspect=cfg.aspect, nearVal=cfg.near, farVal=cfg.far
        )

    def capture(self, eye, target, up=(0.0, 1.0, 0.0)) -> Frame:
        view = p.computeViewMatrix(cameraEyePosition=list(eye),
                                   cameraTargetPosition=list(target),
                                   cameraUpVector=list(up))
        w, h, rgba, depth, seg = p.getCameraImage(
            width=self.cfg.width, height=self.cfg.height,
            viewMatrix=view, projectionMatrix=self.proj_matrix,
            renderer=self.renderer,
        )
        rgba = np.reshape(np.asarray(rgba, dtype=np.uint8), (h, w, 4))
        depth = np.reshape(np.asarray(depth, dtype=np.float32), (h, w))
        seg = np.reshape(np.asarray(seg, dtype=np.int32), (h, w))
        return Frame(rgb=rgba[:, :, :3], depth=depth, seg=seg,
                     view_matrix=view, proj_matrix=self.proj_matrix, width=w, height=h)


class TopDownCamera(Camera):
    """Bench-overview camera looking straight down at the workspace centre."""

    def __init__(self, height_above: float = 0.80, renderer: int | None = None):
        super().__init__(TOP_DOWN_CAMERA, renderer=renderer)
        cx, cy, _ = WORKSPACE.table_center
        self.center = (cx, cy)
        self.height_above = height_above

    def snap(self) -> Frame:
        cx, cy = self.center
        top = WORKSPACE.table_height
        eye = (cx, cy, top + self.height_above)
        target = (cx, cy, top)
        # Looking down -z; use +y as the image "up" reference.
        return self.capture(eye=eye, target=target, up=(0.0, 1.0, 0.0))


class EyeInHandCamera(Camera):
    """Camera rigidly offset from the end-effector, looking along the approach axis."""

    def __init__(self, renderer: int | None = None):
        super().__init__(EYE_IN_HAND_CAMERA, renderer=renderer)

    def snap(self, ee_pos, ee_orn) -> Frame:
        # Offset the camera slightly behind/above the tool and look forward-down.
        rot = np.asarray(p.getMatrixFromQuaternion(ee_orn)).reshape(3, 3)
        ee_pos = np.asarray(ee_pos)
        eye = ee_pos + rot @ np.array([0.0, 0.0, -0.05])
        target = ee_pos + rot @ np.array([0.0, 0.0, 0.15])
        up = rot @ np.array([0.0, -1.0, 0.0])
        return self.capture(eye=tuple(eye), target=tuple(target), up=tuple(up))
