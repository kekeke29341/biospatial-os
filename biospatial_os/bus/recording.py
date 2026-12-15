"""Record bus traffic to JSONL and replay it on another bus."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Iterable

from ..streams.recording import from_jsonable, to_jsonable
from .bus import Envelope, MessageBus, QoSProfile, Subscription


class BusRecorder:
    """Subscribe to topics and append every delivered envelope as one JSON line.

    Because callbacks run through the bus executor, call ``bus.spin_until_idle()``
    (or spin periodically) while publishing so the bounded queue does not
    overflow.
    """

    def __init__(
        self,
        path: str | Path,
        bus: MessageBus,
        topics: Iterable[str],
        *,
        history: int = 100_000,
    ) -> None:
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.bus = bus
        self._fh = self.path.open("w", encoding="utf-8", newline="\n")
        self.count = 0
        self.per_topic: dict[str, int] = {}
        queue = QoSProfile(durability="volatile", history=history)
        self.subscriptions: list[Subscription] = [
            bus.subscribe(topic, self._on_message, qos=queue) for topic in topics
        ]

    def _on_message(self, envelope: Envelope) -> None:
        record = {
            "topic": envelope.topic,
            "stamp_ns": envelope.stamp_ns,
            "sequence": envelope.sequence,
            "publisher_id": envelope.publisher_id,
            "payload": to_jsonable(envelope.payload),
        }
        self._fh.write(json.dumps(record, ensure_ascii=False) + "\n")
        self.count += 1
        self.per_topic[envelope.topic] = self.per_topic.get(envelope.topic, 0) + 1

    def close(self) -> None:
        for subscription in self.subscriptions:
            subscription.unsubscribe()
        if not self._fh.closed:
            self._fh.close()

    def __enter__(self) -> "BusRecorder":
        return self

    def __exit__(self, exc_type, exc, tb) -> None:
        self.close()


def read_recording(path: str | Path) -> list[dict]:
    records = []
    with Path(path).open(encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if not line:
                continue
            row = json.loads(line)
            row["payload"] = from_jsonable(row["payload"])
            records.append(row)
    return records


def replay_recording(
    path: str | Path,
    bus: MessageBus,
    *,
    publisher_id: str = "replay",
    spin: bool = True,
) -> int:
    """Publish recorded messages on ``bus`` with their original timestamps.

    When ``spin`` is true (the default), ``bus.spin_until_idle()`` runs after
    each publish so callback subscribers whose history is smaller than the
    recording do not silently lose messages to queue overflow.  Pull-only
    subscribers (no callback) must either pass ``spin=False`` and drain with
    ``take()`` or request a ``QoSProfile(history=...)`` at least as large as
    the number of replayed messages on the topic.
    """
    records = read_recording(path)
    publishers = {}
    count = 0
    for record in records:
        topic = record["topic"]
        if topic not in publishers:
            publishers[topic] = bus.create_publisher(
                topic,
                qos=QoSProfile(durability="volatile", history=1000),
                publisher_id=publisher_id,
            )
        publishers[topic].publish(record["payload"], stamp_ns=int(record["stamp_ns"]))
        if spin:
            bus.spin_until_idle()
        count += 1
    return count
