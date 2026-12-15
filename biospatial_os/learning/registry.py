"""Local artifact / dataset registry (MLOps v0).

Filesystem layout under ``root``::

    datasets/<domain>/<dataset_id>/episodes.jsonl
    models/<domain>/<model_id>/policy.json
    runs/<domain>/<cycle_id>/report.json
    manifest.jsonl   # append-only index of every registered artifact

No cloud dependency. The same paths are the promotion contract a later MLflow
or W&B adapter would wrap.
"""
from __future__ import annotations

import json
import os
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable

from .types import Domain, EpisodeRecord


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


@dataclass(frozen=True)
class ArtifactRef:
    kind: str  # "dataset" | "model" | "run"
    domain: Domain
    artifact_id: str
    uri: str


class LocalRegistry:
    def __init__(self, root: str | Path):
        self.root = Path(root)
        self.root.mkdir(parents=True, exist_ok=True)
        self._manifest = self.root / "manifest.jsonl"

    def _dir(self, kind: str, domain: Domain) -> Path:
        path = self.root / kind / domain.value
        path.mkdir(parents=True, exist_ok=True)
        return path

    def _index(self, kind: str, domain: Domain, artifact_id: str, uri: str,
               **meta: Any) -> ArtifactRef:
        record = {
            "ts": _utc_now(),
            "kind": kind,
            "domain": domain.value,
            "artifact_id": artifact_id,
            "uri": uri,
            **meta,
        }
        with self._manifest.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(record, default=str) + "\n")
        return ArtifactRef(kind=kind, domain=domain, artifact_id=artifact_id, uri=uri)

    def save_episodes(self, domain: Domain, episodes: Iterable[EpisodeRecord],
                      dataset_id: str | None = None) -> ArtifactRef:
        dataset_id = dataset_id or f"ds-{uuid.uuid4().hex[:10]}"
        path = self._dir("datasets", domain) / dataset_id
        path.mkdir(parents=True, exist_ok=True)
        out = path / "episodes.jsonl"
        n = 0
        with out.open("w", encoding="utf-8") as fh:
            for ep in episodes:
                fh.write(json.dumps(ep.to_dict(), default=str) + "\n")
                n += 1
        return self._index("dataset", domain, dataset_id, str(out), n_episodes=n)

    def load_episodes(self, uri: str) -> list[dict[str, Any]]:
        rows: list[dict[str, Any]] = []
        with open(uri, encoding="utf-8") as fh:
            for line in fh:
                line = line.strip()
                if line:
                    rows.append(json.loads(line))
        return rows

    def save_model(self, domain: Domain, payload: dict[str, Any],
                   model_id: str | None = None) -> ArtifactRef:
        model_id = model_id or f"mdl-{uuid.uuid4().hex[:10]}"
        path = self._dir("models", domain) / model_id
        path.mkdir(parents=True, exist_ok=True)
        out = path / "policy.json"
        with out.open("w", encoding="utf-8") as fh:
            json.dump(payload, fh, indent=2, default=str)
        return self._index("model", domain, model_id, str(out))

    def load_model(self, uri: str) -> dict[str, Any]:
        with open(uri, encoding="utf-8") as fh:
            return json.load(fh)

    def save_run(self, domain: Domain, report: dict[str, Any],
                 cycle_id: str | None = None) -> ArtifactRef:
        cycle_id = cycle_id or report.get("cycle_id") or f"cyc-{uuid.uuid4().hex[:10]}"
        path = self._dir("runs", domain) / cycle_id
        path.mkdir(parents=True, exist_ok=True)
        out = path / "report.json"
        with out.open("w", encoding="utf-8") as fh:
            json.dump(report, fh, indent=2, default=str)
        return self._index("run", domain, cycle_id, str(out),
                           promoted=bool(report.get("promoted")))

    def latest(self, kind: str, domain: Domain) -> ArtifactRef | None:
        if not self._manifest.exists():
            return None
        last: ArtifactRef | None = None
        with self._manifest.open(encoding="utf-8") as fh:
            for line in fh:
                line = line.strip()
                if not line:
                    continue
                rec = json.loads(line)
                if rec.get("kind") == kind and rec.get("domain") == domain.value:
                    last = ArtifactRef(
                        kind=rec["kind"],
                        domain=Domain(rec["domain"]),
                        artifact_id=rec["artifact_id"],
                        uri=rec["uri"],
                    )
        return last


def default_registry_root() -> Path:
    """Prefer an env override so CI and local overnight runs do not collide."""
    override = os.environ.get("BIOSPATIAL_REGISTRY")
    if override:
        return Path(override)
    return Path("artifacts") / "registry"
