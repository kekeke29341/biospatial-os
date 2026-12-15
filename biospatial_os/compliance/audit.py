"""BioCompliance-Guard (MVP) — tamper-evident, append-only audit trail.

Records every parsed protocol, pose estimate, motion, and grasp verdict as a
JSON line. Records are hash-chained: each carries the SHA-256 of the previous
record, so deleting, editing, or reordering any line breaks verification from
that point on (`AuditLog.verify`). The Enterprise version adds encryption at
rest and 21 CFR Part 11 electronic-signature workflows; the append-only,
hash-chained event contract is the same.

Threat model, stated honestly:

* Unkeyed (default): detects accidental edits and naive tampering only. Anyone
  who can write the file can recompute every SHA-256 and forge a consistent
  chain, and cutting whole trailing runs leaves a valid file.
* Keyed: set ``BIOSPATIAL_AUDIT_KEY`` (or pass ``key=``). Each record then
  carries an HMAC-SHA256 instead, which cannot be recomputed without the key,
  and a keyed record never verifies without it.
* Truncation: keep ``AuditLog.last_hash`` somewhere the log writer cannot
  rewrite (a ticket, a second host) and pass it as ``expected_last_hash`` to
  `verify`; a cut tail then fails.
"""
from __future__ import annotations

import hashlib
import hmac
import json
import os
from datetime import datetime, timezone
from typing import Any

# Hash seed for the first record of a chain (one chain per AuditLog lifetime;
# an audit *file* may hold several chains appended across runs).
GENESIS = "0" * 64
KEY_ENV = "BIOSPATIAL_AUDIT_KEY"
# Fields the log itself owns; a caller must not be able to overwrite them.
RESERVED = frozenset({"seq", "ts", "event", "prev", "hash", "mac"})


def _key_bytes(key: str | bytes | None) -> bytes | None:
    if key is None:
        key = os.environ.get(KEY_ENV) or None
    if key is None:
        return None
    return key.encode("utf-8") if isinstance(key, str) else bytes(key)


class AuditLog:
    """Append-only JSONL event log with SHA-256 (or HMAC-SHA256) chaining."""

    def __init__(self, path: str | None = None, key: str | bytes | None = None):
        self.path = path
        self._key = _key_bytes(key)
        self._seq = 0
        self._last_hash = GENESIS
        self.events: list[dict[str, Any]] = []
        if path:
            os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)

    @property
    def last_hash(self) -> str:
        """Head of this run's chain — anchor it externally to detect truncation."""
        return self._last_hash

    @staticmethod
    def _hash(record: dict[str, Any], key: bytes | None = None) -> str:
        """Canonical digest of a record, excluding its own `hash` field."""
        payload = json.dumps({k: v for k, v in record.items() if k != "hash"},
                             sort_keys=True, separators=(",", ":"), default=str)
        data = payload.encode("utf-8")
        if key is not None:
            return hmac.new(key, data, hashlib.sha256).hexdigest()
        return hashlib.sha256(data).hexdigest()

    def log(self, event: str, **fields: Any) -> dict[str, Any]:
        clash = RESERVED.intersection(fields)
        if clash:
            raise ValueError(f"reserved audit field(s): {sorted(clash)}")
        self._seq += 1
        record = {
            "seq": self._seq,
            "ts": datetime.now(timezone.utc).isoformat(),
            "event": event,
            **fields,
            "prev": self._last_hash,
        }
        if self._key is not None:
            record["mac"] = "hmac-sha256"  # inside the digest: cannot be stripped
        record["hash"] = self._hash(record, self._key)
        self._last_hash = record["hash"]
        self.events.append(record)
        if self.path:
            with open(self.path, "a", encoding="utf-8") as fh:
                # default=str matches _hash's canonicalisation, so a record that
                # needed coercion still verifies after a JSON round-trip.
                fh.write(json.dumps(record, default=str) + "\n")
        return record

    @classmethod
    def verify(cls, path: str, key: str | bytes | None = None,
               expected_last_hash: str | None = None) -> tuple[bool, int | None]:
        """Verify the hash chain(s) in an audit file.

        Returns (ok, first_bad_line_number). A record with seq == 1 and
        prev == GENESIS starts a new chain (audit files accumulate one chain
        per run); anything else must extend the running chain exactly.
        Keyed records need the key (argument or ``BIOSPATIAL_AUDIT_KEY``).
        With ``expected_last_hash`` the file must end on that record, so a
        truncated tail is reported (line number = lines read + 1).
        """
        kb = _key_bytes(key)
        prev = GENESIS
        lineno = 0
        with open(path, encoding="utf-8") as fh:
            for lineno, line in enumerate(fh, start=1):
                line = line.strip()
                if not line:
                    continue
                try:
                    rec = json.loads(line)
                except json.JSONDecodeError:
                    return False, lineno
                if not isinstance(rec, dict):
                    return False, lineno
                if rec.get("seq") == 1 and rec.get("prev") == GENESIS:
                    prev = GENESIS  # a new run's chain begins here
                keyed = rec.get("mac") == "hmac-sha256"
                # No key: keyed records cannot be checked. Key given: an unkeyed
                # record is a downgrade (strip "mac", recompute plain SHA-256).
                if keyed != (kb is not None):
                    return False, lineno
                digest = cls._hash(rec, kb if keyed else None)
                if rec.get("prev") != prev or not hmac.compare_digest(
                        digest, str(rec.get("hash"))):
                    return False, lineno
                prev = rec["hash"]
        if expected_last_hash is not None and not hmac.compare_digest(
                prev, expected_last_hash):
            return False, lineno + 1
        return True, None
