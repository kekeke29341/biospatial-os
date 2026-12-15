import numpy as np
import pytest

from biospatial_os.bus import (
    BusRecorder,
    MessageBus,
    POSES_TOPIC,
    PosePublisher,
    QoSProfile,
    TFTreeSubscriber,
    read_recording,
    replay_recording,
)
from biospatial_os.interfaces.messages import LabwarePose
from biospatial_os.interfaces.tf_frames import TFTree


def _pose(label="plate", x=0.4):
    return LabwarePose.from_matrix(label=label, R=np.eye(3), t=np.array([x, 0.0, 0.3]))


def test_publish_subscribe_and_callback_ordering():
    bus = MessageBus(clock_ns=lambda: 0)
    received = []
    sub = bus.subscribe("/topic", lambda env: received.append((env.sequence, env.payload, env.stamp_ns)))
    pub = bus.create_publisher("/topic", publisher_id="tester")
    e1 = pub.publish("a", stamp_ns=100)
    e2 = pub.publish("b", stamp_ns=200)
    assert (e1.sequence, e2.sequence) == (1, 2)
    assert bus.published == 2 and bus.delivered == 0  # not delivered until spin
    assert bus.spin_once() == 1
    assert bus.spin_once() == 1
    assert bus.spin_once() == 0
    assert received == [(1, "a", 100), (2, "b", 200)]
    assert sub.delivered == 2
    sub.unsubscribe()
    pub.publish("c")
    assert bus.spin_until_idle() == 0
    assert bus.subscriber_count("/topic") == 0


def test_multiple_subscribers_and_pull_consumer():
    bus = MessageBus()
    seen = []
    bus.subscribe("t", lambda env: seen.append(env.payload))
    pull = bus.subscribe("t")
    pub = bus.create_publisher("t")
    for i in range(3):
        pub.publish(i)
    assert bus.spin_until_idle() == 3
    assert seen == [0, 1, 2]
    assert [env.payload for env in pull.take()] == [0, 1, 2]
    assert pull.take() == []


def test_transient_local_replays_to_late_joiner():
    bus = MessageBus(clock_ns=lambda: 123)
    pub = bus.create_publisher("poses", qos=QoSProfile(durability="transient_local", history=2))
    for i in range(3):
        pub.publish({"i": i}, stamp_ns=i)
    late = []
    bus.subscribe("poses", lambda env: late.append(env.payload["i"]),
                  qos=QoSProfile(durability="transient_local", history=2))
    bus.spin_until_idle()
    assert late == [1, 2]  # only the last `history` retained messages
    volatile = []
    bus.subscribe("poses", lambda env: volatile.append(env.payload["i"]), qos=QoSProfile())
    bus.spin_until_idle()
    assert volatile == []


def test_history_overflow_counts_dropped_messages():
    bus = MessageBus()
    sub = bus.subscribe("t", qos=QoSProfile(history=2))
    pub = bus.create_publisher("t")
    for i in range(5):
        pub.publish(i)
    assert sub.pending_count() == 2
    assert sub.dropped == 3
    assert [env.payload for env in sub.take()] == [3, 4]


def test_callback_can_publish_and_spin_until_idle():
    bus = MessageBus()
    results = []

    def on_raw(env):
        bus.publish_bridge.publish(env.payload * 2)

    bus.subscribe("raw", on_raw)
    bus.subscribe("doubled", lambda env: results.append(env.payload))
    bus.publish_bridge = bus.create_publisher("doubled", publisher_id="bridge")
    pub = bus.create_publisher("raw")
    for i in range(3):
        pub.publish(i)
    steps = bus.spin_until_idle()
    assert steps == 6
    assert results == [0, 2, 4]


def test_qos_and_topic_validation():
    with pytest.raises(ValueError):
        QoSProfile(reliability="sometimes")
    with pytest.raises(ValueError):
        QoSProfile(durability="forever")
    with pytest.raises(ValueError):
        QoSProfile(history=0)
    bus = MessageBus()
    with pytest.raises(ValueError):
        bus.create_publisher("")
    with pytest.raises(ValueError):
        bus.subscribe("bad topic")
    pub = bus.create_publisher("t")
    pub.close()
    with pytest.raises(RuntimeError):
        pub.publish(1)


def test_pose_bridge_updates_tf_tree_and_supports_late_join():
    bus = MessageBus()
    tf = TFTree()
    subscriber = TFTreeSubscriber(bus, tf)
    publisher = PosePublisher(bus, publisher_id="perception")
    poses = [_pose("plate", 0.4), _pose("rack", 0.5)]
    publisher.publish_poses(poses, stamp_ns=10)
    assert bus.spin_until_idle() == 2
    assert subscriber.received == 2
    assert tf.lookup("plate").translation == pytest.approx((0.4, 0.0, 0.3))
    assert tf.lookup("rack").translation[0] == pytest.approx(0.5)

    # A listener that joins later still receives retained transient-local poses.
    late = TFTreeSubscriber(bus)
    bus.spin_until_idle()
    assert late.tf.lookup("rack") is not None
    assert late.received == 2
    with pytest.raises(TypeError):
        publisher.publish_pose({"not": "a pose"})  # type: ignore[arg-type]


def test_bus_recorder_and_replay_roundtrip(tmp_path):
    path = tmp_path / "bus.jsonl"
    bus = MessageBus(clock_ns=lambda: 500)
    publisher = PosePublisher(bus)
    recorder = BusRecorder(path, bus, [POSES_TOPIC])
    publisher.publish_pose(_pose("plate", 0.4), stamp_ns=100)
    publisher.publish_pose(_pose("rack", 0.5), stamp_ns=200)
    bus.spin_until_idle()
    recorder.close()
    assert recorder.count == 2 and recorder.per_topic == {POSES_TOPIC: 2}

    records = read_recording(path)
    assert [r["stamp_ns"] for r in records] == [100, 200]
    assert records[0]["payload"]["label"] == "plate"

    # Replay onto a fresh bus and receive with a plain topic subscription.
    bus2 = MessageBus()
    got = []
    bus2.subscribe(POSES_TOPIC, lambda env: got.append((env.payload["label"], env.stamp_ns)))
    assert replay_recording(path, bus2) == 2
    bus2.spin_until_idle()
    assert got == [("plate", 100), ("rack", 200)]


def test_replay_recording_delivers_all_messages_with_default_callback_qos(tmp_path):
    from biospatial_os.interfaces.messages import LabwarePose

    path = tmp_path / "many.jsonl"
    bus = MessageBus()
    pub = bus.create_publisher("t")
    with BusRecorder(path, bus, ["t"]) as recorder:
        for i in range(50):
            pub.publish({"i": i}, stamp_ns=i)
            if (i + 1) % 10 == 0:
                bus.spin_until_idle()
    assert recorder.count == 50
    bus2 = MessageBus()
    got = []
    bus2.subscribe("t", lambda env: got.append(env.payload["i"]))
    assert replay_recording(path, bus2) == 50
    assert got == list(range(50))
