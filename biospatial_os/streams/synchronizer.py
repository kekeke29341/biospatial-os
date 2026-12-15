"""Time synchronisation of asynchronous sensor streams.

Devices in a lab cell sample on their own clocks (a 30 Hz camera, a 200 Hz
IMU, joint states at 100 Hz).  This module provides two building blocks that
need no ROS 2 runtime:

* ``ApproximateTimeSynchronizer`` — collects samples from N streams and emits
  tuples whose timestamps lie within ``slop_ns`` of each other.  The policy is
  a greedy head-scan: while every stream has a queued sample, if the spread of
  the oldest samples exceeds the slop, drop the lagging stream's oldest sample
  and count it; otherwise emit the tuple.  This is a simplified greedy
  algorithm, not the minimal-span look-ahead search of
  ``message_filters.ApproximateTimeSynchronizer``: for example it emits as
  soon as the current heads are within slop instead of checking whether a
  later combination has a smaller span.  Behaviour on constant-rate streams
  with bounded jitter is tested deterministically, but equality with ROS 2's
  policy is not claimed.
* ``LatestCache`` — for control loops that want "the freshest complete
  snapshot" rather than every tuple: returns the latest sample of each stream
  only when all are present and no older than ``max_age_ns``.

Every emitted tuple is in the stream order given at construction.  Timestamps
are integer nanoseconds (monotonic clock or sim time), so comparisons are
exact and deterministic.
"""
from __future__ import annotations

import numbers
from collections import deque
from dataclasses import dataclass, field
from typing import Any, Sequence


@dataclass(frozen=True)
class SensorSample:
    """One reading from one device.

    ``stamp_ns`` is the acquisition timestamp in nanoseconds.  ``sequence`` is
    a per-stream counter and is informational.  ``data`` can be any object when
    used in memory; it must be JSON-serialisable (or handled by a custom
    encoder) to be recorded with :class:`StreamRecorder`.
    """

    stream: str
    stamp_ns: int
    data: Any = None
    sequence: int = 0


@dataclass
class SyncStats:
    emitted: int = 0
    dropped_unsync: int = 0
    dropped_late: int = 0
    dropped_overflow: int = 0
    spans_ns: list[int] = field(default_factory=list)

    @property
    def mean_span_ms(self) -> float:
        return (sum(self.spans_ns) / len(self.spans_ns) / 1e6) if self.spans_ns else 0.0

    @property
    def max_span_ms(self) -> float:
        return (max(self.spans_ns) / 1e6) if self.spans_ns else 0.0

    def summary(self) -> dict[str, Any]:
        return {
            "emitted": self.emitted,
            "dropped_unsync": self.dropped_unsync,
            "dropped_late": self.dropped_late,
            "dropped_overflow": self.dropped_overflow,
            "mean_span_ms": round(self.mean_span_ms, 4),
            "max_span_ms": round(self.max_span_ms, 4),
        }


class ApproximateTimeSynchronizer:
    """Greedy approximate-time synchroniser over a fixed set of streams."""

    def __init__(
        self,
        streams: Sequence[str],
        *,
        queue_size: int = 10,
        slop_ns: int = 0,
        out_of_order_window_ns: int = 0,
    ) -> None:
        streams = list(streams)
        if not streams or len(set(streams)) != len(streams):
            raise ValueError("streams must be a non-empty sequence of unique names")
        if queue_size < 1:
            raise ValueError("queue_size must be >= 1")
        if slop_ns < 0 or out_of_order_window_ns < 0:
            raise ValueError("slop_ns and out_of_order_window_ns must be non-negative")
        self.streams = streams
        self.queue_size = int(queue_size)
        self.slop_ns = int(slop_ns)
        self.out_of_order_window_ns = int(out_of_order_window_ns)
        self._queues: dict[str, deque[SensorSample]] = {name: deque() for name in streams}
        self._latest_stamp: dict[str, int | None] = {name: None for name in streams}
        self.stats = SyncStats()

    def _enqueue(self, sample: SensorSample) -> bool:
        buf = self._queues[sample.stream]
        latest = self._latest_stamp[sample.stream]
        if latest is not None and sample.stamp_ns < latest:
            # Out-of-order arrival: accept only within the reordering window.
            if latest - sample.stamp_ns > self.out_of_order_window_ns:
                self.stats.dropped_late += 1
                return False
            # Insert in stamp order (bisect on the right to keep ties FIFO).
            index = len(buf)
            while index > 0 and buf[index - 1].stamp_ns > sample.stamp_ns:
                index -= 1
            buf.insert(index, sample)
        else:
            buf.append(sample)
            self._latest_stamp[sample.stream] = sample.stamp_ns
        while len(buf) > self.queue_size:
            buf.popleft()
            self.stats.dropped_overflow += 1
        return True

    def push(self, sample: SensorSample) -> list[tuple[SensorSample, ...]]:
        """Add one sample; return zero or more synchronized tuples."""
        if sample.stream not in self._queues:
            raise KeyError(f"unknown stream {sample.stream!r}")
        if isinstance(sample.stamp_ns, bool) or not isinstance(sample.stamp_ns, numbers.Integral):
            raise TypeError("stamp_ns must be an integer number of nanoseconds")
        if not self._enqueue(sample):
            return []
        return self._drain()

    def _drain(self) -> list[tuple[SensorSample, ...]]:
        emitted: list[tuple[SensorSample, ...]] = []
        while all(self._queues[name] for name in self.streams):
            heads = [self._queues[name][0] for name in self.streams]
            stamps = [head.stamp_ns for head in heads]
            span = max(stamps) - min(stamps)
            if span <= self.slop_ns:
                for name in self.streams:
                    self._queues[name].popleft()
                emitted.append(tuple(heads))
                self.stats.emitted += 1
                self.stats.spans_ns.append(int(span))
            else:
                lag = min(range(len(heads)), key=lambda i: (stamps[i], i))
                self._queues[self.streams[lag]].popleft()
                self.stats.dropped_unsync += 1
        return emitted

    def pending_counts(self) -> dict[str, int]:
        return {name: len(self._queues[name]) for name in self.streams}

    def reset(self) -> None:
        for buf in self._queues.values():
            buf.clear()
        self._latest_stamp = {name: None for name in self.streams}
        self.stats = SyncStats()


class LatestCache:
    """Latest sample per stream, with an age limit for control-loop snapshots."""

    def __init__(self, streams: Sequence[str], *, max_age_ns: int) -> None:
        streams = list(streams)
        if not streams or len(set(streams)) != len(streams):
            raise ValueError("streams must be a non-empty sequence of unique names")
        if max_age_ns < 0:
            raise ValueError("max_age_ns must be non-negative")
        self.streams = streams
        self.max_age_ns = int(max_age_ns)
        self._latest: dict[str, SensorSample] = {}
        self.updates = 0
        self.stale_snapshots = 0
        self.incomplete_snapshots = 0

    def update(self, sample: SensorSample) -> None:
        if sample.stream not in self.streams:
            raise KeyError(f"unknown stream {sample.stream!r}")
        current = self._latest.get(sample.stream)
        if current is not None and sample.stamp_ns < current.stamp_ns:
            return  # ignore an out-of-order sample that is older than what we hold
        self._latest[sample.stream] = sample
        self.updates += 1

    def snapshot(self, now_ns: int) -> dict[str, SensorSample] | None:
        """Return the latest samples if all streams exist and are fresh enough."""
        if len(self._latest) != len(self.streams):
            self.incomplete_snapshots += 1
            return None
        for stream in self.streams:
            sample = self._latest[stream]
            if now_ns - sample.stamp_ns > self.max_age_ns or sample.stamp_ns > now_ns:
                self.stale_snapshots += 1
                return None
        return dict(self._latest)
