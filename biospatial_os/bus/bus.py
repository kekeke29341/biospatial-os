"""A small topic-based publish/subscribe bus with ROS 2-style QoS profiles.

Why an in-process bus when the target architecture is ROS 2?  The perception,
motion, recovery and audit layers should talk through topics, not direct calls,
so that swapping the transport for ``rclpy`` / DDS later does not change the
application code.  This module implements the subset of semantics the pipeline
uses:

* named topics, typed-by-convention payloads, monotonically increasing sequence
  numbers and integer-nanosecond timestamps;
* ``QoSProfile`` with ``reliability`` (``reliable`` / ``best_effort``;
  metadata only — this in-process bus does not simulate packet loss, so both
  deliver identically), ``durability`` (``volatile`` / ``transient_local``)
  and ``history`` depth;
* late-joining ``transient_local`` subscribers receive the retained messages;
* pull subscriptions (``take()``) and push callbacks executed by an explicit
  executor (``spin_once`` / ``spin_until_idle``), so callbacks are deterministic
  and testable without threads.

Limitations (deliberate, documented in docs/pubsub-bus.md): messages are
delivered only in-process, there is no back-pressure beyond the bounded history
depth, and DDS discovery / network serialisation are not simulated.
"""
from __future__ import annotations

import time
from collections import deque
from dataclasses import dataclass
from typing import Any, Callable


@dataclass(frozen=True)
class QoSProfile:
    # "reliable" | "best_effort": metadata only in this in-process bus (no
    # packet-loss model; both values have identical delivery behaviour).
    reliability: str = "reliable"
    durability: str = "volatile"  # "volatile" | "transient_local"
    history: int = 10

    def __post_init__(self) -> None:
        if self.reliability not in ("reliable", "best_effort"):
            raise ValueError("reliability must be 'reliable' or 'best_effort'")
        if self.durability not in ("volatile", "transient_local"):
            raise ValueError("durability must be 'volatile' or 'transient_local'")
        if not isinstance(self.history, int) or isinstance(self.history, bool) or self.history < 1:
            raise ValueError("history must be an integer >= 1")


def _validate_topic(topic: str) -> None:
    if not isinstance(topic, str) or not topic or any(ch.isspace() for ch in topic):
        raise ValueError(f"invalid topic name: {topic!r}")


@dataclass(frozen=True)
class Envelope:
    topic: str
    payload: Any
    stamp_ns: int
    sequence: int
    publisher_id: str


class Subscription:
    """A subscription with a bounded pending queue and optional callback."""

    def __init__(
        self,
        bus: "MessageBus",
        topic: str,
        callback: Callable[[Envelope], None] | None,
        qos: QoSProfile,
    ) -> None:
        self.bus = bus
        self.topic = topic
        self.callback = callback
        self.qos = qos
        self.active = True
        self._pending: deque[Envelope] = deque()
        self.delivered = 0
        self.dropped = 0

    def _enqueue(self, envelope: Envelope) -> None:
        if not self.active:
            return
        if len(self._pending) >= self.qos.history:
            self._pending.popleft()
            self.dropped += 1
        self._pending.append(envelope)

    def _next(self) -> Envelope | None:
        return self._pending.popleft() if self._pending else None

    def pending_count(self) -> int:
        return len(self._pending)

    def take(self) -> list[Envelope]:
        """Pull-style consumer: drain and return all pending envelopes."""
        if not self.active:
            return []
        messages = list(self._pending)
        self._pending.clear()
        self.delivered += len(messages)
        return messages

    def unsubscribe(self) -> None:
        if self.active:
            self.active = False
            self.bus._remove_subscription(self)
            self._pending.clear()


class Publisher:
    """Handle used to publish on one topic; retains history for transient_local."""

    def __init__(
        self,
        bus: "MessageBus",
        topic: str,
        qos: QoSProfile,
        publisher_id: str,
    ) -> None:
        self._bus = bus
        self.topic = topic
        self.qos = qos
        self.publisher_id = publisher_id
        self.published = 0
        self._retained: deque[Envelope] = deque(maxlen=qos.history)
        self._closed = False

    def publish(self, payload: Any, *, stamp_ns: int | None = None) -> Envelope:
        if self._closed:
            raise RuntimeError("publisher is closed")
        stamp = self._bus.now_ns() if stamp_ns is None else int(stamp_ns)
        return self._bus._publish(self, payload, stamp)

    def close(self) -> None:
        self._closed = True
        self._bus._remove_publisher(self)


class MessageBus:
    """Topic-based in-process pub/sub bus with an explicit executor."""

    def __init__(self, *, clock_ns: Callable[[], int] | None = None) -> None:
        self._clock_ns = clock_ns or time.monotonic_ns
        self._subs: dict[str, list[Subscription]] = {}
        self._publishers: dict[str, list[Publisher]] = {}
        self._order: list[Subscription] = []
        self._topics: set[str] = set()
        self._seq: dict[str, int] = {}
        self.published = 0
        self.delivered = 0

    # ------------------------------------------------------------------ clock
    def now_ns(self) -> int:
        return int(self._clock_ns())

    # -------------------------------------------------------------- publishers
    def create_publisher(
        self,
        topic: str,
        *,
        qos: QoSProfile | None = None,
        publisher_id: str = "node",
    ) -> Publisher:
        _validate_topic(topic)
        profile = qos or QoSProfile()
        publisher = Publisher(self, topic, profile, publisher_id)
        self._publishers.setdefault(topic, []).append(publisher)
        self._topics.add(topic)
        self._seq.setdefault(topic, 0)
        return publisher

    def _remove_publisher(self, publisher: Publisher) -> None:
        bucket = self._publishers.get(publisher.topic, [])
        if publisher in bucket:
            bucket.remove(publisher)

    def _publish(self, publisher: Publisher, payload: Any, stamp_ns: int) -> Envelope:
        self._seq[publisher.topic] = self._seq.get(publisher.topic, 0) + 1
        envelope = Envelope(
            topic=publisher.topic,
            payload=payload,
            stamp_ns=stamp_ns,
            sequence=self._seq[publisher.topic],
            publisher_id=publisher.publisher_id,
        )
        publisher.published += 1
        self.published += 1
        if publisher.qos.durability == "transient_local":
            publisher._retained.append(envelope)
        for subscription in list(self._subs.get(publisher.topic, [])):
            if subscription.active:
                subscription._enqueue(envelope)
        return envelope

    # ------------------------------------------------------------- subscribers
    def subscribe(
        self,
        topic: str,
        callback: Callable[[Envelope], None] | None = None,
        *,
        qos: QoSProfile | None = None,
    ) -> Subscription:
        _validate_topic(topic)
        profile = qos or QoSProfile()
        subscription = Subscription(self, topic, callback, profile)
        self._subs.setdefault(topic, []).append(subscription)
        self._order.append(subscription)
        self._topics.add(topic)
        if profile.durability == "transient_local":
            retained: list[Envelope] = []
            for publisher in self._publishers.get(topic, []):
                if publisher.qos.durability == "transient_local":
                    retained.extend(publisher._retained)
            retained.sort(key=lambda env: env.sequence)
            for envelope in retained[-profile.history :]:
                subscription._enqueue(envelope)
        return subscription

    def _remove_subscription(self, subscription: Subscription) -> None:
        bucket = self._subs.get(subscription.topic, [])
        if subscription in bucket:
            bucket.remove(subscription)
        if subscription in self._order:
            self._order.remove(subscription)

    def subscriber_count(self, topic: str) -> int:
        return sum(1 for sub in self._subs.get(topic, []) if sub.active)

    def publisher_count(self, topic: str) -> int:
        return sum(1 for pub in self._publishers.get(topic, []) if not pub._closed)

    def topics(self) -> list[str]:
        return sorted(self._topics)

    # --------------------------------------------------------------- executor
    def spin_once(self) -> int:
        """Execute one pending callback in subscription registration order.

        Scans subscriptions in the order they were registered and runs the
        first one with a pending message; earlier subscriptions can starve
        later ones if they keep receiving messages (no round-robin).  Returns
        1 if a callback ran, 0 if the bus is idle.  Callbacks that publish new
        messages are picked up by later spins.  Exceptions from callbacks
        propagate to the caller; the envelope being delivered has already been
        removed from the subscription queue.
        """
        for subscription in list(self._order):
            if not subscription.active or subscription.callback is None:
                continue
            envelope = subscription._next()
            if envelope is None:
                continue
            subscription.delivered += 1
            self.delivered += 1
            subscription.callback(envelope)
            return 1
        return 0

    def spin_until_idle(self, *, max_steps: int = 100_000) -> int:
        """Run callbacks until no subscription has pending messages.

        Callback exceptions propagate immediately.  A callback that publishes
        to itself in an endless loop stops with RuntimeError at max_steps.
        """
        steps = 0
        while self.spin_once():
            steps += 1
            if steps >= max_steps:
                raise RuntimeError("spin_until_idle exceeded max_steps (callback loop?)")
        return steps
