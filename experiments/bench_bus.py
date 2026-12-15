"""Benchmark the in-process pub/sub bus and its JSONL recorder.

    python experiments/bench_bus.py
"""
from __future__ import annotations

import argparse
import json
import sys
import tempfile
import time
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from biospatial_os.bus import (  # noqa: E402
    BusRecorder,
    MessageBus,
    POSES_TOPIC,
    PosePublisher,
    TFTreeSubscriber,
    read_recording,
    replay_recording,
)
from biospatial_os.bus import QoSProfile  # noqa: E402
from biospatial_os.interfaces.messages import LabwarePose  # noqa: E402


def _pose(i: int) -> LabwarePose:
    return LabwarePose(
        label="well_plate" if i % 2 else "tube_rack",
        translation=(0.4 + 0.0001 * (i % 100), 0.0, 0.31),
        confidence=0.95,
        key="well_plate" if i % 2 else "tube_rack",
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--messages", type=int, default=20_000)
    parser.add_argument("--record-messages", type=int, default=5_000)
    parser.add_argument("--json", default=None, help="optional path to write the summary as JSON")
    args = parser.parse_args(argv)

    # 1. Fan-out: one pose publisher -> TF subscriber + audit counter.
    bus = MessageBus(clock_ns=lambda: 0)
    sub_qos = QoSProfile(reliability="reliable", history=1000)
    tf_sub = TFTreeSubscriber(bus, qos=sub_qos)
    audit = {"count": 0}
    bus.subscribe(POSES_TOPIC, lambda env: audit.__setitem__("count", audit["count"] + 1), qos=sub_qos)
    publisher = PosePublisher(bus)
    poses = [_pose(i) for i in range(1000)]

    t_pub = 0.0
    t_spin = 0.0
    steps = 0
    t0 = time.perf_counter()
    for i in range(args.messages):
        s0 = time.perf_counter()
        publisher.publish_pose(poses[i % len(poses)], stamp_ns=i * 33_000_000)
        t_pub += time.perf_counter() - s0
        if (i + 1) % 100 == 0:
            s1 = time.perf_counter()
            steps += bus.spin_until_idle(max_steps=2000)
            t_spin += time.perf_counter() - s1
    s1 = time.perf_counter()
    steps += bus.spin_until_idle(max_steps=2000)
    t_spin += time.perf_counter() - s1
    total = time.perf_counter() - t0
    assert audit["count"] == args.messages and tf_sub.received == args.messages

    # 2. Recording + replay.
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "bus.jsonl"
        bus2 = MessageBus(clock_ns=lambda: 0)
        pub2 = PosePublisher(bus2)
        recorder = BusRecorder(path, bus2, [POSES_TOPIC])
        t0 = time.perf_counter()
        for i in range(args.record_messages):
            pub2.publish_pose(poses[i % len(poses)], stamp_ns=i * 33_000_000)
            if (i + 1) % 500 == 0:
                bus2.spin_until_idle()
        bus2.spin_until_idle()
        recorder.close()
        t_record = time.perf_counter() - t0
        file_kb = path.stat().st_size / 1024
        records = read_recording(path)

        bus3 = MessageBus()
        holder = {"count": 0}
        bus3.subscribe(
            POSES_TOPIC,
            lambda env: holder.__setitem__("count", holder["count"] + 1),
            qos=QoSProfile(history=10_000),
        )
        t0 = time.perf_counter()
        replayed = replay_recording(path, bus3)
        bus3.spin_until_idle()
        t_replay = time.perf_counter() - t0
        assert holder["count"] == args.record_messages

    summary = {
        "messages_published": args.messages,
        "subscribers": 2,
        "publish_only_ms": round(t_pub * 1000, 1),
        "spin_ms": round(t_spin * 1000, 1),
        "total_ms": round(total * 1000, 1),
        "fanout_messages_per_s": int(2 * args.messages / total),
        "us_per_message_delivery": round(total / (2 * args.messages) * 1e6, 2),
        "spin_steps": steps,
        "recorded_messages": len(records),
        "record_ms": round(t_record * 1000, 1),
        "jsonl_kb": round(file_kb, 1),
        "replay_ms": round(t_replay * 1000, 1),
        "replayed": replayed,
    }
    print(json.dumps(summary, indent=2))
    if args.json:
        out = Path(args.json)
        if not out.is_absolute():
            out = ROOT / out
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
