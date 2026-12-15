"""Bridge between the publish/subscribe bus and the in-process TF store.

``PosePublisher`` is the bus analogue of the spatial-perception node's output;
``TFTreeSubscriber`` plays the role of a motion/tf2 listener that updates a
``TFTree`` from ``LabwarePose`` messages.  Both sides only depend on the bus
contract, so the transport can later be swapped for ``rclpy`` + ``tf2_ros``
without touching the payload types.
"""
from __future__ import annotations

from ..interfaces.messages import LabwarePose
from ..interfaces.tf_frames import TFTree
from .bus import Envelope, MessageBus, Publisher, QoSProfile, Subscription

POSES_TOPIC = "/perception/labware_poses"


class PosePublisher:
    """Publish ``LabwarePose`` messages (transient local so late joiners see them)."""

    def __init__(
        self,
        bus: MessageBus,
        *,
        topic: str = POSES_TOPIC,
        publisher_id: str = "spatial_perception_node",
        qos: QoSProfile | None = None,
    ) -> None:
        self.topic = topic
        self.publisher: Publisher = bus.create_publisher(
            topic,
            qos=qos or QoSProfile(durability="transient_local", history=10),
            publisher_id=publisher_id,
        )

    def publish_pose(self, pose: LabwarePose, *, stamp_ns: int | None = None) -> Envelope:
        if not isinstance(pose, LabwarePose):
            raise TypeError("publish_pose expects a LabwarePose")
        return self.publisher.publish(pose, stamp_ns=stamp_ns)

    def publish_poses(self, poses: list[LabwarePose], *, stamp_ns: int | None = None) -> list[Envelope]:
        return [self.publish_pose(pose, stamp_ns=stamp_ns) for pose in poses]

    def close(self) -> None:
        self.publisher.close()


class TFTreeSubscriber:
    """Update a ``TFTree`` from pose messages received over the bus."""

    def __init__(
        self,
        bus: MessageBus,
        tf_tree: TFTree | None = None,
        *,
        topic: str = POSES_TOPIC,
        qos: QoSProfile | None = None,
    ) -> None:
        self.tf = tf_tree or TFTree()
        self.received = 0
        self.subscription: Subscription = bus.subscribe(
            topic,
            self._on_pose,
            qos=qos or QoSProfile(durability="transient_local", history=10),
        )

    def _on_pose(self, envelope: Envelope) -> None:
        pose = envelope.payload
        if not isinstance(pose, LabwarePose):
            raise TypeError(
                f"topic {envelope.topic!r} carries LabwarePose, got {type(pose).__name__}"
            )
        self.tf.publish(pose)
        self.received += 1

    def close(self) -> None:
        self.subscription.unsubscribe()
