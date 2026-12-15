"""Benchmark approximate-time synchronisation on simulated asynchronous streams.

Runs two scenarios (balanced 3 x 30 Hz and multi-rate 30 / 100 / 200 Hz),
records samples with out-of-order arrivals and jitter to JSONL, replays the
recording through a fresh synchronizer to check determinism, and measures how
often a 50 Hz control loop gets a fresh complete snapshot from ``LatestCache``.

    python experiments/bench_stream_sync.py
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

from biospatial_os.streams import (  # noqa: E402
    ApproximateTimeSynchronizer,
    LatestCache,
    SensorSample,
    StreamRecorder,
    replay_recording,
)

MS = 1_000_000


def generate_arrivals(
    rates_hz: dict[str, float],
    *,
    duration_s: float,
    seed: int,
    jitter_ns: float,
    drop_prob: float,
    spike_prob: float,
    latency_ms: dict[str, float],
) -> list[tuple[int, SensorSample]]:
    """Return (arrival_ns, sample) pairs sorted by arrival time."""
    rng = np.random.default_rng(seed)
    events: list[tuple[int, SensorSample]] = []
    for stream_index, (stream, rate) in enumerate(rates_hz.items()):
        period_ns = 1e9 / rate
        n = int(duration_s * rate)
        seq = 0
        for i in range(n):
            if rng.random() < drop_prob:
                continue
            stamp = int(round(i * period_ns + rng.normal(0.0, 0.3 * MS)))
            if stamp < 0:
                continue
            jitter = int(rng.normal(0.0, jitter_ns))
            delay = latency_ms[stream] * MS + jitter
            if rng.random() < spike_prob:
                delay += int(2.5 * period_ns)  # late packet -> arrives out of order
            arrival = stamp + delay
            data = {"stream": stream, "index": seq, "value": round(float(rng.normal()), 3)}
            events.append((arrival, SensorSample(stream, stamp, data, seq)))
            seq += 1
    # arrival order; tie-break by stream index for determinism
    order = {name: i for i, name in enumerate(rates_hz)}
    events.sort(key=lambda item: (item[0], order[item[1].stream], item[1].sequence))
    return events


def run_scenario(name: str, rates_hz: dict[str, float], *, duration_s: float = 20.0) -> dict:
    streams = list(rates_hz)
    latency_ms = {stream: 12.0 if "cam" in stream else (3.0 if "joint" in stream else 1.0) for stream in streams}
    events = generate_arrivals(
        rates_hz, duration_s=duration_s, seed=0,
        jitter_ns=1_000_000, drop_prob=0.01, spike_prob=0.003, latency_ms=latency_ms,
    )
    sync = ApproximateTimeSynchronizer(streams, queue_size=10, slop_ns=5 * MS, out_of_order_window_ns=20 * MS)

    # Record all samples to JSONL (simulating a data-collection session).
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "session.jsonl"
        t0 = time.perf_counter()
        with StreamRecorder(path) as recorder:
            for _arrival, sample in events:
                recorder.record(sample)
        record_s = time.perf_counter() - t0

        t0 = time.perf_counter()
        emitted = []
        for _arrival, sample in events:
            emitted.extend(sync.push(sample))
        push_s = time.perf_counter() - t0

        replayed_sync = ApproximateTimeSynchronizer(
            streams, queue_size=10, slop_ns=5 * MS, out_of_order_window_ns=20 * MS
        )
        t0 = time.perf_counter()
        replayed = replay_recording(path, replayed_sync)
        replay_s = time.perf_counter() - t0
        file_bytes = path.stat().st_size

    # LatestCache at a 50 Hz control-loop rate.
    cache = LatestCache(streams, max_age_ns=60 * MS)
    ticks = np.arange(0, int(duration_s * 1000), 20) * MS
    event_idx = 0
    ok = 0
    for tick in ticks:
        while event_idx < len(events) and events[event_idx][0] <= tick:
            cache.update(events[event_idx][1])
            event_idx += 1
        if cache.snapshot(int(tick)) is not None:
            ok += 1

    stats = sync.stats.summary()
    stats.update(
        {
            "scenario": name,
            "streams": rates_hz,
            "samples": len(events),
            "emitted": len(emitted),
            "replayed_emitted": len(replayed),
            "deterministic_replay": len(emitted) == len(replayed),
            "mean_span_ms": stats["mean_span_ms"],
            "max_span_ms": stats["max_span_ms"],
            "throughput_samples_per_s": round(len(events) / max(push_s, 1e-9)),
            "record_ms": round(record_s * 1000, 2),
            "replay_ms": round(replay_s * 1000, 2),
            "jsonl_kb": round(file_bytes / 1024, 1),
            "latest_cache_complete_rate": round(ok / len(ticks), 3),
            "latest_cache_stale": cache.stale_snapshots,
        }
    )
    return stats


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--json", default=None, help="optional path to write results as JSON")
    args = parser.parse_args(argv)
    scenarios = [
        ("balanced_30hz", {"cam": 30.0, "joint": 30.0, "force": 30.0}),
        ("multi_rate", {"cam": 30.0, "joint": 100.0, "imu": 200.0}),
    ]
    results = [run_scenario(name, rates) for name, rates in scenarios]
    header = f"{'scenario':14s} {'samples':>7s} {'emitted':>7s} {'unsync':>7s} {'late':>5s} {'span_ms':>8s} {'msg/s':>9s} {'cache_ok':>8s}"
    print(header)
    for r in results:
        print(
            f"{r['scenario']:14s} {r['samples']:7d} {r['emitted']:7d} {r['dropped_unsync']:7d} "
            f"{r['dropped_late']:5d} {r['mean_span_ms']:8.3f} {r['throughput_samples_per_s']:9d} "
            f"{r['latest_cache_complete_rate']:8.3f}"
        )
    print(json.dumps(results, indent=2))
    if args.json:
        Path(args.json).write_text(json.dumps(results, indent=2) + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
