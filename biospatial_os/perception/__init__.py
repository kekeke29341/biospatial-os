"""Perception: RGB-D -> 2D detection -> depth completion -> point cloud -> 6DoF pose.

Swap points: `detect.Detector` (Grounding DINO + SAM 2), `depth.DepthCompleter`
(BioDepth-Core), `pose.PoseEstimator` (FoundationPose path).
"""
