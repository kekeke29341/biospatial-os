import numpy as np
import pytest

from biospatial_os.interfaces.messages import LabwarePose
from biospatial_os.streams import (
    ApproximateTimeSynchronizer,
    LatestCache,
    SensorSample,
    StreamRecorder,
    read_recording,
    replay_recording,
)

MS = 1_000_000


def test_exact_synchronization_within_slop():
    sync = ApproximateTimeSynchronizer(["cam", "imu"], queue_size=5, slop_ns=2 * MS)
    out = []
    out += sync.push(SensorSample("cam", 100 * MS, "img0", 0))
    out += sync.push(SensorSample("imu", 101 * MS, 0.1, 0))
    assert len(out) == 1
    assert [s.stream for s in out[0]] == ["cam", "imu"]
    assert out[0][0].data == "img0" and out[0][1].data == 0.1
    assert sync.stats.emitted == 1
    assert sync.stats.max_span_ms == pytest.approx(1.0)


def test_lagging_stream_is_dropped_until_within_slop():
    sync = ApproximateTimeSynchronizer(["cam", "imu"], queue_size=10, slop_ns=1 * MS)
    out = []
    for i in range(3):
        out += sync.push(SensorSample("cam", (100 + i * 33) * MS, f"img{i}", i))
    out += sync.push(SensorSample("imu", 166 * MS, "imu_late", 0))  # matches cam 166
    assert len(out) == 1
    assert out[0][0].data == "img2"
    assert out[0][1].data == "imu_late"
    assert sync.stats.dropped_unsync == 2
    assert sync.pending_counts() == {"cam": 0, "imu": 0}


def test_out_of_order_within_window_and_late_drop():
    sync = ApproximateTimeSynchronizer(
        ["a", "b"], queue_size=10, slop_ns=2 * MS, out_of_order_window_ns=10 * MS
    )
    sync.push(SensorSample("a", 100 * MS, "a100"))
    sync.push(SensorSample("a", 110 * MS, "a110"))
    # 105 ms arrives after 110 ms but is within the 10 ms reordering window
    sync.push(SensorSample("a", 105 * MS, "a105"))
    assert sync.pending_counts()["a"] == 3
    # 80 ms is too late: dropped and counted
    sync.push(SensorSample("a", 80 * MS, "a80"))
    assert sync.stats.dropped_late == 1
    out = sync.push(SensorSample("b", 100 * MS, "b100"))
    assert len(out) == 1 and out[0][0].data == "a100"
    out = sync.push(SensorSample("b", 105 * MS, "b105"))
    assert len(out) == 1 and out[0][0].data == "a105"


def test_queue_overflow_drops_oldest():
    sync = ApproximateTimeSynchronizer(["a", "b"], queue_size=2, slop_ns=1 * MS)
    sync.push(SensorSample("a", 1 * MS, "a1"))
    sync.push(SensorSample("a", 2 * MS, "a2"))
    sync.push(SensorSample("a", 3 * MS, "a3"))
    assert sync.stats.dropped_overflow == 1
    assert sync.pending_counts()["a"] == 2
    out = sync.push(SensorSample("b", 2 * MS, "b2"))
    assert len(out) == 1 and out[0][0].data == "a2"
    assert sync.pending_counts() == {"a": 1, "b": 0}


def test_synchronizer_validation():
    with pytest.raises(ValueError):
        ApproximateTimeSynchronizer([])
    with pytest.raises(ValueError):
        ApproximateTimeSynchronizer(["a", "a"])
    with pytest.raises(ValueError):
        ApproximateTimeSynchronizer(["a"], slop_ns=-1)
    with pytest.raises(ValueError):
        ApproximateTimeSynchronizer(["a"], queue_size=0)
    sync = ApproximateTimeSynchronizer(["a"])
    with pytest.raises(KeyError):
        sync.push(SensorSample("b", 0))
    with pytest.raises(TypeError):
        sync.push(SensorSample("a", 1.5))  # type: ignore[arg-type]


def test_latest_cache_returns_complete_fresh_snapshot():
    cache = LatestCache(["cam", "imu"], max_age_ns=50 * MS)
    cache.update(SensorSample("cam", 100 * MS, "img"))
    assert cache.snapshot(110 * MS) is None
    cache.update(SensorSample("imu", 105 * MS, "imu"))
    snap = cache.snapshot(120 * MS)
    assert snap is not None and snap["cam"].data == "img" and snap["imu"].data == "imu"
    # stale camera at 160 ms
    assert cache.snapshot(160 * MS) is None
    assert cache.stale_snapshots >= 1
    # newer camera arrives, older out-of-order sample is ignored
    cache.update(SensorSample("cam", 150 * MS, "new"))
    cache.update(SensorSample("cam", 140 * MS, "old"))
    snap = cache.snapshot(155 * MS)
    assert snap is not None and snap["cam"].stamp_ns == 150 * MS


def test_recording_and_replay_roundtrip(tmp_path):
    path = tmp_path / "session.jsonl"
    frames = [SensorSample("cam", 100 * MS, {"image": np.zeros((2, 3), dtype=np.uint8)}, 0),
              SensorSample("imu", 100 * MS, {"accel": [0.0, 0.0, 9.81]}, 0),
              SensorSample("cam", 133 * MS, {"image": np.ones((2, 3), dtype=np.uint8)}, 1),
              SensorSample("imu", 133 * MS, {"accel": [0.1, 0.0, 9.8]}, 1),
              SensorSample("cam", 166 * MS, LabwarePose(label="plate", translation=(0.1, 0.2, 0.3)), 2),
              SensorSample("imu", 167 * MS, {"accel": [0.0, 0.1, 9.7]}, 2)]
    with StreamRecorder(path) as recorder:
        for sample in frames:
            assert recorder.record(sample)
    assert recorder.count == 6
    assert recorder.per_stream == {"cam": 3, "imu": 3}

    loaded = read_recording(path)
    assert [s.stream for s in loaded] == [s.stream for s in frames]
    assert loaded[0].data["image"].shape == (2, 3)
    assert loaded[0].data["image"].dtype == np.uint8
    assert loaded[4].data["label"] == "plate"

    direct = ApproximateTimeSynchronizer(["cam", "imu"], slop_ns=2 * MS)
    out_direct = []
    for sample in frames:
        out_direct.extend(direct.push(sample))
    replayed = ApproximateTimeSynchronizer(["cam", "imu"], slop_ns=2 * MS)
    out_replay = replay_recording(path, replayed)
    assert len(out_direct) == len(out_replay) == 3
    assert [t[0].stamp_ns for t in out_replay] == [100 * MS, 133 * MS, 166 * MS]
    assert replayed.stats.summary()["mean_span_ms"] == pytest.approx(1.0 / 3.0, abs=1e-4)


def test_recorder_stream_filter(tmp_path):
    path = tmp_path / "cam_only.jsonl"
    with StreamRecorder(path, streams=["cam"]) as recorder:
        assert recorder.record(SensorSample("cam", 1, 1))
        assert not recorder.record(SensorSample("imu", 1, 2))
    assert [s.stream for s in read_recording(path)] == ["cam"]


def test_synchronizer_accepts_numpy_integer_timestamps():
    import numpy as np

    sync = ApproximateTimeSynchronizer(["a", "b"], slop_ns=1_000_000)
    out = sync.push(SensorSample("a", np.int64(0), "a0"))
    out += sync.push(SensorSample("b", np.int64(500_000), "b0"))
    assert len(out) == 1 and out[0][0].data == "a0"
    with pytest.raises(TypeError):
        sync.push(SensorSample("a", 1.5, "bad"))
