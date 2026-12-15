"""Tip rack inventory for the electric wetlab cell."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass
class TipInventory:
    """Tracks which tip slots are still available (0..n-1)."""

    n_tips: int = 4
    used: set[int] = field(default_factory=set)
    kind: str = "yellow"

    def next_tip(self) -> int | None:
        for i in range(self.n_tips):
            if i not in self.used:
                return i
        return None

    def peek(self) -> int | None:
        """Alias for ``next_tip`` — inspect without claiming."""
        return self.next_tip()

    def available_indices(self) -> list[int]:
        """Sorted free tip slot indices (not yet claimed)."""
        return [i for i in range(self.n_tips) if i not in self.used]

    def claim_next(self) -> int | None:
        """Claim the next free tip slot; return index or None if exhausted."""
        idx = self.next_tip()
        if idx is None:
            return None
        self.claim(idx)
        return idx

    def claim_many(self, n: int) -> list[int]:
        """Claim up to ``n`` free tips; may return fewer if rack runs out."""
        claimed: list[int] = []
        for _ in range(max(0, int(n))):
            idx = self.claim_next()
            if idx is None:
                break
            claimed.append(idx)
        return claimed

    def claim(self, tip_index: int) -> bool:
        if tip_index in self.used or tip_index < 0 or tip_index >= self.n_tips:
            return False
        self.used.add(int(tip_index))
        return True

    def release(self, tip_index: int) -> bool:
        """Return a claimed tip slot to the rack (e.g. after failed seat)."""
        idx = int(tip_index)
        if idx not in self.used:
            return False
        self.used.discard(idx)
        return True

    def release_many(self, indices: list[int] | tuple[int, ...]) -> int:
        """Release each listed tip slot; return how many were actually freed."""
        freed = 0
        for idx in indices:
            if self.release(int(idx)):
                freed += 1
        return freed

    def reclaim(self, tip_index: int) -> bool:
        """Alias for ``claim`` — mark a free slot as used."""
        return self.claim(tip_index)

    def slots_snapshot(self) -> list[dict[str, object]]:
        """Per-slot availability snapshot for overnight / CI."""
        return [
            {"index": i, "available": self.is_available(i), "used": i in self.used}
            for i in range(self.n_tips)
        ]

    def reset(self) -> None:
        """Clear all claims (fresh rack)."""
        self.used.clear()

    def reset_to(self, n_tips: int | None = None, *, kind: str | None = None) -> None:
        """Clear claims and optionally resize / rekind the rack."""
        if n_tips is not None:
            self.n_tips = max(0, int(n_tips))
        if kind is not None:
            self.kind = str(kind)
        self.used.clear()

    def release_all(self) -> int:
        """Release every claimed slot; return how many were freed."""
        n = len(self.used)
        self.used.clear()
        return n

    def remaining(self) -> int:
        return self.n_tips - len(self.used)

    def __len__(self) -> int:
        """Alias for ``remaining()`` — free tips still on the rack."""
        return self.remaining()

    def __bool__(self) -> bool:
        """True when at least one free tip remains (not exhausted)."""
        return not self.exhausted()

    def exhausted(self) -> bool:
        return self.remaining() <= 0

    def is_available(self, tip_index: int) -> bool:
        """True when ``tip_index`` is a free in-range slot."""
        idx = int(tip_index)
        return 0 <= idx < self.n_tips and idx not in self.used

    def fraction_used(self) -> float:
        """Claimed fraction in ``[0, 1]`` (0 when rack is empty/zero-size)."""
        if self.n_tips <= 0:
            return 0.0
        return len(self.used) / float(self.n_tips)

    def as_dict(self) -> dict[str, Any]:
        return {
            "n_tips": self.n_tips,
            "used": sorted(self.used),
            "available": self.available_indices(),
            "remaining": self.remaining(),
            "kind": self.kind,
            "exhausted": self.exhausted(),
            "fraction_used": self.fraction_used(),
            "used_indices": self.used_indices(),
            "n_used": self.n_used(),
            "fraction_remaining": self.fraction_remaining(),
            "n_available": self.n_available(),
            "is_exhausted": self.is_exhausted(),
            "capacity": self.capacity(),
            "utilization": self.utilization(),
            "has_tips": bool(self),
            "slots": self.slots_snapshot(),
            "is_yellow": self.is_yellow(),
            "is_blue": self.is_blue(),
            "available_frozen": list(self.available_indices_frozen()),
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "TipInventory":
        """Restore inventory bookkeeping from ``as_dict`` snapshot."""
        inv = cls(n_tips=int(data.get("n_tips", 4)), kind=str(data.get("kind", "yellow")))
        for idx in data.get("used", []) or []:
            inv.claim(int(idx))
        return inv

    def copy(self) -> "TipInventory":
        """Independent inventory with the same claims."""
        return TipInventory.from_dict(self.as_dict())

    def merge_claims(self, other: "TipInventory") -> int:
        """Union ``other.used`` into this rack (in-range only); return newly claimed."""
        added = 0
        for idx in other.used:
            if self.claim(int(idx)):
                added += 1
        return added

    @classmethod
    def yellow_rack(cls, n_tips: int = 4) -> "TipInventory":
        """P200 yellow tip rack factory."""
        return cls(n_tips=n_tips, kind="yellow")

    @classmethod
    def blue_rack(cls, n_tips: int = 4) -> "TipInventory":
        """P1000 blue tip rack factory (matches ``TIP_P1000_ORIGINS`` count)."""
        return cls(n_tips=n_tips, kind="blue")

    def claim_or_raise(self) -> int:
        """Claim next tip or raise ``RuntimeError`` when exhausted."""
        idx = self.claim_next()
        if idx is None:
            raise RuntimeError("tips_exhausted")
        return idx

    def used_indices(self) -> list[int]:
        """Sorted claimed tip slot indices."""
        return sorted(self.used)

    def claim_all(self) -> list[int]:
        """Claim every remaining tip; return claimed indices in order."""
        return self.claim_many(self.remaining())

    def n_used(self) -> int:
        """Number of claimed tip slots."""
        return len(self.used)

    def fraction_remaining(self) -> float:
        """Free fraction in ``[0, 1]`` (0 when rack is empty/zero-size)."""
        if self.n_tips <= 0:
            return 0.0
        return self.remaining() / float(self.n_tips)

    def n_available(self) -> int:
        """Alias for ``remaining()`` — free tip slots still on the rack."""
        return self.remaining()

    def is_exhausted(self) -> bool:
        """Alias for ``exhausted()`` — True when no free tips remain."""
        return self.exhausted()

    def capacity(self) -> int:
        """Total tip slots on this rack (``n_tips``)."""
        return int(self.n_tips)

    def utilization(self) -> dict[str, float | int | bool]:
        """Compact rack utilization snapshot for overnight / CI."""
        return {
            "capacity": self.capacity(),
            "n_used": self.n_used(),
            "n_available": self.n_available(),
            "fraction_used": self.fraction_used(),
            "fraction_remaining": self.fraction_remaining(),
            "exhausted": self.is_exhausted(),
            "kind": self.kind,
            "next_tip": self.peek(),
        }

    def same_claims(self, other: "TipInventory") -> bool:
        """True when both racks share the same capacity and claimed indices."""
        return self.n_tips == other.n_tips and self.used == other.used

    def available_indices_frozen(self) -> tuple[int, ...]:
        """Immutable snapshot of free tip slot indices."""
        return tuple(self.available_indices())

    def claim_diff(self, other: "TipInventory") -> dict[str, list[int]]:
        """Indices claimed only here / only in ``other`` / in both."""
        a = set(self.used)
        b = set(other.used)
        return {
            "only_self": sorted(a - b),
            "only_other": sorted(b - a),
            "both": sorted(a & b),
        }

    def fill_from(self, other: "TipInventory") -> int:
        """Replace capacity/kind/claims from ``other``; return prior ``n_used``."""
        prior = self.n_used()
        self.n_tips = int(other.n_tips)
        self.kind = str(other.kind)
        self.used = set(other.used)
        return prior

    def is_yellow(self) -> bool:
        """True when this rack is tagged as a P200 yellow tip rack."""
        return self.kind == "yellow"

    def is_blue(self) -> bool:
        """True when this rack is tagged as a P1000 blue tip rack."""
        return self.kind == "blue"

    def claim_range(self, start: int, stop: int) -> list[int]:
        """Claim every free slot in ``[start, stop)``; return newly claimed."""
        claimed: list[int] = []
        for i in range(int(start), int(stop)):
            if self.claim(i):
                claimed.append(i)
        return claimed

    def release_range(self, start: int, stop: int) -> int:
        """Release claimed slots in ``[start, stop)``; return how many freed."""
        return self.release_many(list(range(int(start), int(stop))))

    def free_fraction_ok(self, min_frac: float = 0.25) -> bool:
        """True when ``fraction_remaining`` is at least ``min_frac``."""
        return self.fraction_remaining() + 1e-12 >= float(min_frac)

    def n_free_needed(self, n: int) -> bool:
        """True when at least ``n`` free tips remain."""
        return self.remaining() >= max(0, int(n))

    def summarize(self) -> dict[str, object]:
        """Compact one-liner inventory summary for CI logs."""
        return {
            "kind": self.kind,
            "capacity": self.capacity(),
            "remaining": self.remaining(),
            "exhausted": self.is_exhausted(),
            "next_tip": self.peek(),
        }

    def claim_until(self, remaining_target: int) -> list[int]:
        """Claim tips until ``remaining()`` equals ``remaining_target`` (or exhausted)."""
        target = max(0, int(remaining_target))
        claimed: list[int] = []
        while self.remaining() > target:
            idx = self.claim_next()
            if idx is None:
                break
            claimed.append(idx)
        return claimed

    def kind_label(self) -> str:
        """Human-readable rack label (``P200 yellow`` / ``P1000 blue`` / kind)."""
        if self.is_yellow():
            return "P200 yellow"
        if self.is_blue():
            return "P1000 blue"
        return str(self.kind)

    def used_fraction_pct(self) -> float:
        """``fraction_used * 100`` (percent claimed)."""
        return float(self.fraction_used() * 100.0)

    def remaining_fraction_pct(self) -> float:
        """``fraction_remaining * 100`` (percent free)."""
        return float(self.fraction_remaining() * 100.0)

    def status_line(self) -> str:
        """One-line human status for logs."""
        return f"{self.kind_label()}: {self.remaining()}/{self.capacity()} free"

    def is_full(self) -> bool:
        """True when no tips have been claimed yet."""
        return self.n_used() == 0 and self.capacity() > 0

    def is_partial(self) -> bool:
        """True when some but not all tips are claimed."""
        return 0 < self.n_used() < self.capacity()

    def fill_state(self) -> str:
        """``full`` / ``partial`` / ``empty`` / ``invalid`` inventory fill state."""
        if self.capacity() <= 0:
            return "invalid"
        if self.is_full():
            return "full"
        if self.is_exhausted():
            return "empty"
        if self.is_partial():
            return "partial"
        return "invalid"

    def n_claimed(self) -> int:
        """Alias for ``n_used`` (claimed tip count)."""
        return self.n_used()

    def n_free(self) -> int:
        """Alias for ``remaining`` (free tip count)."""
        return self.remaining()

    def claim_ratio(self) -> float:
        """``n_claimed / capacity`` (0 when capacity is 0)."""
        cap = self.capacity()
        if cap <= 0:
            return 0.0
        return float(self.n_claimed()) / float(cap)

    def free_ratio(self) -> float:
        """``n_free / capacity`` (0 when capacity is 0)."""
        cap = self.capacity()
        if cap <= 0:
            return 0.0
        return float(self.n_free()) / float(cap)

    def is_half_used(self, *, tol: float = 1e-9) -> bool:
        """True when claim_ratio is approximately 0.5."""
        return abs(self.claim_ratio() - 0.5) <= tol

    def slots_free_ok(self, n: int = 1) -> bool:
        """True when at least ``n`` free slots remain."""
        return self.n_free_needed(n)

    def is_mostly_full(self, *, min_free_frac: float = 0.75) -> bool:
        """True when free_ratio is at least ``min_free_frac``."""
        return self.free_ratio() + 1e-12 >= float(min_free_frac)

    def is_mostly_used(self, *, min_claim_frac: float = 0.75) -> bool:
        """True when claim_ratio is at least ``min_claim_frac``."""
        return self.claim_ratio() + 1e-12 >= float(min_claim_frac)


    def utilization_pct(self) -> float:
        """Alias for ``used_fraction_pct``."""
        return float(self.used_fraction_pct())

    def remaining_pct(self) -> float:
        """Alias for ``remaining_fraction_pct``."""
        return float(self.remaining_fraction_pct())


    def kind_is_known(self) -> bool:
        """True when rack kind is yellow or blue."""
        return self.is_yellow() or self.is_blue()


    def free_ok(self, n: int = 1) -> bool:
        """Alias for ``slots_free_ok``."""
        return self.slots_free_ok(n)


    def claim_release_roundtrip_ok(self) -> bool:
        """Claim next then release; return True if remaining restored."""
        before = self.remaining()
        idx = self.claim_next()
        if idx is None:
            return before == 0
        self.release(idx)
        return self.remaining() == before


    def summarize_ok(self) -> bool:
        """True when summarize has expected keys."""
        s = self.summarize()
        return all(k in s for k in ("kind", "capacity", "remaining", "exhausted", "next_tip"))

    def as_dict_ok(self) -> bool:
        """True when as_dict exposes capacity/remaining."""
        d = self.as_dict()
        return "capacity" in d or "n_tips" in d or "remaining" in d or "kind" in d


    def fill_state_ok(self) -> bool:
        """True when fill_state is a known label."""
        return self.fill_state() in {"full", "partial", "empty", "invalid"}
