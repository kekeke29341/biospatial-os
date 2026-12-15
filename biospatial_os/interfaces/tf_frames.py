"""In-process world-frame pose store — the MVP analogue of the ROS 2 `/tf` tree.

The spatial perception layer publishes `LabwarePose` messages here; the motion
layer looks them up by label. In the target system this is a real `/tf`
broadcaster/listener at 15-30 Hz; here it is a simple dict with timestamps so the
rest of the pipeline is written against the same "look up a frame" contract.
"""
from __future__ import annotations

from dataclasses import dataclass, field

from .messages import LabwarePose


@dataclass
class TFTree:
    """A minimal transform store keyed by labware label."""
    _frames: dict[str, LabwarePose] = field(default_factory=dict)
    _seq: int = 0

    def publish(self, pose: LabwarePose) -> None:
        """Publish/overwrite the pose for a labware frame (like a /tf broadcast)."""
        self._frames[pose.label] = pose
        self._seq += 1

    def publish_all(self, poses: list[LabwarePose]) -> None:
        for p in poses:
            self.publish(p)

    def lookup(self, label: str) -> LabwarePose | None:
        """Look up the latest pose for a frame, or None if not seen (like a /tf lookup)."""
        return self._frames.get(label)

    def labels(self) -> list[str]:
        return list(self._frames.keys())

    def clear(self) -> None:
        self._frames.clear()
