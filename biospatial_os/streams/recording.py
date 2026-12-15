"""JSON Lines recording and replay for sensor streams.

Each line is ``{"stream", "stamp_ns", "sequence", "data"}``.  Payloads are
converted with :func:`to_jsonable` (dataclasses, NumPy arrays/scalars, tuples,
dicts).  Replay yields ``SensorSample`` objects with the same timestamps and
sequences in file order, so a recorded session reproduces the synchroniser's
output deterministically.
"""
from __future__ import annotations

import dataclasses
import json
from pathlib import Path
from typing import Any, Iterable

import numpy as np

from .synchronizer import ApproximateTimeSynchronizer, SensorSample


def to_jsonable(obj: Any) -> Any:
    """Convert dataclasses, NumPy values and tuples into JSON-native objects."""
    if obj is None or isinstance(obj, (bool, int, float, str)):
        return obj
    if isinstance(obj, np.generic):
        return obj.item()
    if isinstance(obj, np.ndarray):
        return {"__ndarray__": True, "dtype": str(obj.dtype), "shape": list(obj.shape), "data": obj.ravel().tolist()}
    if dataclasses.is_dataclass(obj) and not isinstance(obj, type):
        return {field.name: to_jsonable(getattr(obj, field.name)) for field in dataclasses.fields(obj)}
    if isinstance(obj, dict):
        return {str(k): to_jsonable(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [to_jsonable(v) for v in obj]
    raise TypeError(f"object of type {type(obj).__name__} is not JSON-serialisable by to_jsonable")


def from_jsonable(obj: Any) -> Any:
    """Inverse of :func:`to_jsonable` for arrays; dataclasses come back as dicts."""
    if isinstance(obj, dict):
        if obj.get("__ndarray__") is True:
            arr = np.asarray(obj["data"], dtype=obj["dtype"])
            return arr.reshape(obj["shape"])
        return {k: from_jsonable(v) for k, v in obj.items()}
    if isinstance(obj, list):
        return [from_jsonable(v) for v in obj]
    return obj


class StreamRecorder:
    """Write samples from selected streams (or all) to a JSONL file."""

    def __init__(self, path: str | Path, streams: Iterable[str] | None = None) -> None:
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._streams = set(streams) if streams is not None else None
        self._fh = self.path.open("w", encoding="utf-8", newline="\n")
        self.count = 0
        self.per_stream: dict[str, int] = {}

    def record(self, sample: SensorSample) -> bool:
        if self._streams is not None and sample.stream not in self._streams:
            return False
        record = {
            "stream": sample.stream,
            "stamp_ns": int(sample.stamp_ns),
            "sequence": int(sample.sequence),
            "data": to_jsonable(sample.data),
        }
        self._fh.write(json.dumps(record, ensure_ascii=False) + "\n")
        self.count += 1
        self.per_stream[sample.stream] = self.per_stream.get(sample.stream, 0) + 1
        return True

    def close(self) -> None:
        if not self._fh.closed:
            self._fh.close()

    def __enter__(self) -> "StreamRecorder":
        return self

    def __exit__(self, exc_type, exc, tb) -> None:
        self.close()


def read_recording(path: str | Path, *, decode: bool = True) -> list[SensorSample]:
    """Read back a recording in file order."""
    samples: list[SensorSample] = []
    with Path(path).open(encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if not line:
                continue
            row = json.loads(line)
            data = from_jsonable(row["data"]) if decode else row["data"]
            samples.append(
                SensorSample(
                    stream=row["stream"],
                    stamp_ns=int(row["stamp_ns"]),
                    sequence=int(row.get("sequence", 0)),
                    data=data,
                )
            )
    return samples


def replay_recording(
    path: str | Path,
    synchronizer: ApproximateTimeSynchronizer,
    *,
    decode: bool = True,
) -> list[tuple[SensorSample, ...]]:
    """Feed a recording through a synchronizer and return the emitted tuples."""
    emitted: list[tuple[SensorSample, ...]] = []
    for sample in read_recording(path, decode=decode):
        emitted.extend(synchronizer.push(sample))
    return emitted
