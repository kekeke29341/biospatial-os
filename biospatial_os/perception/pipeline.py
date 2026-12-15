"""spatial_perception_node (MVP) — RGB-D frame -> 6DoF LabwarePoses on /tf.

Chains detection -> (transparency noise) -> depth completion -> point cloud ->
statistical outlier removal -> 6DoF pose, then publishes to the TF store. This is
the single-process analogue of the C++/CUDA SAM2 + FoundationPose node in the spec.
"""
from __future__ import annotations

from dataclasses import replace

import numpy as np

from ..config import CameraConfig, LABWARE, SIM, TRANSLUCENT_LABWARE
from ..interfaces.messages import LabwarePose
from ..interfaces.tf_frames import TFTree
from .models import sample_model_points
from .depth import BaselineDepthCompleter, DepthCompleter, inject_transparency_noise
from .detect import Detector
from .filters import statistical_outlier_removal, voxel_downsample
from .pointcloud import deproject
from .pose import PoseEstimator


class SpatialPerception:
    def __init__(self, detector: Detector, cam_cfg: CameraConfig,
                 tf_tree: TFTree | None = None,
                 depth_completer: DepthCompleter | None = None,
                 pose_estimator: PoseEstimator | None = None,
                 rng: np.random.Generator | None = None,
                 simulate_noise: bool = SIM.simulate_transparency_noise,
                 upright_prior: bool = True):
        self.detector = detector
        self.cam_cfg = cam_cfg
        self.tf = tf_tree or TFTree()
        self.depth_completer = depth_completer or BaselineDepthCompleter()
        # Model-based refinement is the default: registering the partial view
        # onto the labware model recovers the true centre under occlusion/noise.
        self.pose_estimator = pose_estimator or PoseEstimator(refine_with_icp=True)
        self.rng = rng or np.random.default_rng(SIM.seed)
        self.simulate_noise = simulate_noise
        self.upright_prior = upright_prior
        self._model_clouds: dict[str, np.ndarray] = {}

    def _model_cloud(self, key: str | None) -> np.ndarray | None:
        """Model (CAD-proxy) surface cloud for a labware key, from the registry."""
        if key is None or key not in LABWARE:
            return None
        if key not in self._model_clouds:
            self._model_clouds[key] = sample_model_points(LABWARE[key], n=400)
        return self._model_clouds[key]

    def observed_height(self, frame, label: str) -> float | None:
        """Median world-z of the visible points of one labware item (no model fit).

        Used by grasp verification: while an object hangs in the gripper it is
        heavily occluded by the arm, and fitting a full 6DoF model pose to the
        remaining sliver is ill-posed — but "how high is the visible surface" is
        answered robustly by the median z of whatever points *are* seen.
        """
        for det in self.detector.detect(frame.rgb, seg=frame.seg):
            if det.label == label or det.key == label:
                points = deproject(frame.depth, frame.view_matrix,
                                   frame.proj_matrix, mask=det.mask)
                if points.shape[0] == 0:
                    return None
                return float(np.median(points[:, 2]))
        return None

    @staticmethod
    def _apply_upright_prior(pose: LabwarePose, points: np.ndarray) -> LabwarePose:
        """Snap the pose to the bench prior: upright, symmetry-folded, z-anchored.

        Bench labware stands upright, so roll/pitch are measurement artifacts —
        they are projected out. A box is 180-degree symmetric about z (and a
        cylinder fully symmetric), so yaw is folded into (-90, 90] degrees
        (resp. zeroed): registration may legally return the flipped twin, and
        an unfolded 180-degree yaw sends the motion layer chasing unreachable
        wrist targets. Height is re-anchored on the observed top surface
        (`median(z) - height/2`): partial views of symmetric shapes let ICP
        slide along the symmetry axis (a +45 mm z bias on the centrifuge's top
        disc). XY comes from the model fit unchanged.
        """
        if pose.key not in LABWARE:
            return pose
        spec = LABWARE[pose.key]
        yaw = pose.euler[2]
        yaw = 0.0 if spec.shape == "cylinder" \
            else ((yaw + np.pi / 2) % np.pi) - np.pi / 2
        c, s = np.cos(yaw), np.sin(yaw)
        R = np.array([[c, -s, 0.0], [s, c, 0.0], [0.0, 0.0, 1.0]])
        z_top = float(np.median(points[:, 2]))
        z_c = z_top - spec.size[2] / 2.0
        x, y, _ = pose.translation
        return LabwarePose.from_matrix(
            label=pose.label, R=R, t=np.array([x, y, z_c]),
            frame_id=pose.frame_id, confidence=pose.confidence, key=pose.key)

    def perceive(self, frame) -> list[LabwarePose]:
        """Detect labware in `frame` and return their 6DoF poses (also published to /tf)."""
        detections = self.detector.detect(frame.rgb, seg=frame.seg)
        poses: list[LabwarePose] = []
        for det in detections:
            depth = frame.depth
            if self.simulate_noise and det.key in TRANSLUCENT_LABWARE:
                depth = inject_transparency_noise(
                    depth, det.mask, self.cam_cfg.near, self.cam_cfg.far,
                    SIM.transparency_noise_std, SIM.transparency_dropout, self.rng)
                depth = self.depth_completer.complete(depth, det.mask)

            points = deproject(depth, frame.view_matrix, frame.proj_matrix, mask=det.mask)
            if points.shape[0] < 8:
                continue
            points = voxel_downsample(points, voxel=0.003)
            points = statistical_outlier_removal(points, k=12, std_ratio=2.0)
            if points.shape[0] < 8:
                continue
            # Rotationally symmetric shapes need no yaw-hypothesis race.
            symmetric = (det.key in LABWARE and LABWARE[det.key].shape == "cylinder")
            pose = self.pose_estimator.estimate(
                points, label=det.label, key=det.key,
                model_points=self._model_cloud(det.key),
                yaw_starts=(0.0,) if symmetric else None)
            if self.upright_prior:
                pose = self._apply_upright_prior(pose, points)
            poses.append(pose)
        self.tf.publish_all(poses)
        return poses
