"""RGB-D capture on Isaac Sim producing the same `Frame` contract as PyBullet.

The camera prim is posed from (eye, target, up), its USD focal/aperture set to
the configured vertical FOV and aspect, and the returned Frame carries
OpenGL-convention view/projection matrices built by `glmath` — so
`perception.pointcloud.deproject` works unchanged. Linear depth from the
distance_to_image_plane annotator is converted to the non-linear buffer with
`perception.depth.linear_to_buffer`; instance-id segmentation is remapped to
the world's small integer ids so `SimMaskDetector` works verbatim.
"""
from __future__ import annotations

import numpy as np

from ..config import CameraConfig, TOP_DOWN_CAMERA, WORKSPACE
from ..perception.depth import linear_to_buffer
from ..interfaces.frame import Frame
from .glmath import camera_basis, compute_projection_matrix_fov, compute_view_matrix
from .world import IsaacWorld


def _matrix_to_quat_wxyz(R: np.ndarray) -> np.ndarray:
    from ..interfaces.messages import matrix_to_quaternion
    x, y, z, w = matrix_to_quaternion(R)
    return np.array([w, x, y, z])


class IsaacCamera:
    def __init__(self, world: IsaacWorld, cfg: CameraConfig,
                 prim_path: str = "/World/percep_cam"):
        from isaacsim.sensors.camera import Camera

        self.world = world
        self.cfg = cfg
        self.proj_matrix = compute_projection_matrix_fov(
            cfg.fov, cfg.aspect, cfg.near, cfg.far)
        self.camera = Camera(prim_path=prim_path,
                             resolution=(cfg.width, cfg.height))
        self.camera.initialize()
        self.camera.add_distance_to_image_plane_to_frame()
        self.camera.add_instance_id_segmentation_to_frame()
        self._set_optics()

    def _set_optics(self) -> None:
        """Write FOV/aspect/clipping straight onto the USD camera.

        Only the aperture/focal *ratios* matter for projection, so a nominal
        focal length keeps the units question out of it entirely.
        """
        import omni.usd
        from pxr import Gf, UsdGeom
        stage = omni.usd.get_context().get_stage()
        cam = UsdGeom.Camera(stage.GetPrimAtPath(self.camera.prim_path))
        focal = 10.0
        v_ap = 2.0 * focal * np.tan(np.radians(self.cfg.fov) / 2.0)
        cam.GetFocalLengthAttr().Set(focal)
        cam.GetVerticalApertureAttr().Set(float(v_ap))
        cam.GetHorizontalApertureAttr().Set(float(v_ap * self.cfg.aspect))
        cam.GetClippingRangeAttr().Set(Gf.Vec2f(self.cfg.near, self.cfg.far))

    def _remap_segmentation(self, seg_data: np.ndarray, id_to_labels: dict) -> np.ndarray:
        """Annotator instance ids -> the world's internal labware ids."""
        out = np.zeros(seg_data.shape, dtype=np.int32)
        for raw_id, label in (id_to_labels or {}).items():
            path = label.get("instance_id", label) if isinstance(label, dict) else label
            for key, prim_path in self.world.prim_paths.items():
                if str(path).startswith(prim_path):
                    out[seg_data == int(raw_id)] = self.world.bodies[key]
        return out

    def capture_fast_rgb(self) -> np.ndarray | None:
        """One render, current RGB, no freshness gate — for video recording,
        where a one-frame lag is invisible and the perceive-grade drain (5-10
        renders) would dominate the runtime."""
        from .app import update
        update(1)
        data = self.camera.get_current_frame() or {}
        rgb = data.get("rgba", data.get("rgb"))
        if rgb is None:
            return None
        rgb = np.asarray(rgb, dtype=np.uint8)
        return rgb[:, :, :3].copy() if rgb.ndim == 3 else None

    def capture(self, eye, target, up=(0.0, 1.0, 0.0)) -> Frame:
        from .app import update

        R = camera_basis(eye, target, up)
        self.camera.set_world_pose(position=np.asarray(eye, dtype=float),
                                   orientation=_matrix_to_quat_wxyz(R),
                                   camera_axes="usd")

        # Annotators return the last COMPLETED frame, which can lag the capture
        # by several renders — a verification snap that sees the pre-drop scene
        # declares a good grasp/place failed. Drain the annotator pipeline
        # first, then require rendering_time to advance past the drained
        # baseline (and the segmentation buffer, which lags rgb/depth, to
        # carry pixels): the accepted frame was rendered after this capture
        # began, whatever the pipeline depth.
        update(4)
        t0 = float((self.camera.get_current_frame() or {}).get("rendering_time") or 0.0)
        data, seg_data, id_to_labels = {}, None, {}
        for _ in range(40):
            update(1)
            data = self.camera.get_current_frame()
            t = float(data.get("rendering_time") or 0.0)
            seg = data.get("instance_id_segmentation") or {}
            id_to_labels = (seg.get("info") or {}).get("idToLabels", {})
            raw = seg.get("data")
            fresh = t > t0 + 1.5 * float(self.world.sim_world.get_rendering_dt())
            if fresh and raw is not None and np.asarray(raw).any():
                seg_data = np.asarray(raw, dtype=np.int64)
                break
        if seg_data is None:
            seg_data = np.zeros((self.cfg.height, self.cfg.width), dtype=np.int64)

        rgba = np.asarray(data.get("rgba", data.get("rgb")), dtype=np.uint8)
        depth_lin = np.asarray(data["distance_to_image_plane"], dtype=np.float64)

        # No-return / out-of-range pixels -> far plane.
        bad = ~np.isfinite(depth_lin) | (depth_lin <= 0.0)
        depth_lin = np.clip(depth_lin, self.cfg.near, self.cfg.far)
        depth = linear_to_buffer(depth_lin, self.cfg.near, self.cfg.far)
        depth[bad] = 1.0

        view = compute_view_matrix(eye, target, up)
        return Frame(rgb=rgba[:, :, :3].copy(),
                     depth=depth.astype(np.float32),
                     seg=self._remap_segmentation(seg_data, id_to_labels),
                     view_matrix=view, proj_matrix=self.proj_matrix,
                     width=self.cfg.width, height=self.cfg.height)


class TopDownCamera(IsaacCamera):
    """Bench-overview camera looking straight down at the workspace centre."""

    def __init__(self, world: IsaacWorld, height_above: float = 0.80):
        super().__init__(world, TOP_DOWN_CAMERA)
        cx, cy, _ = WORKSPACE.table_center
        self.center = (cx, cy)
        self.height_above = height_above

    def snap(self) -> Frame:
        cx, cy = self.center
        top = WORKSPACE.table_height
        return self.capture(eye=(cx, cy, top + self.height_above),
                            target=(cx, cy, top), up=(0.0, 1.0, 0.0))
