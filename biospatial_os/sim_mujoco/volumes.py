"""Keep-out / keep-in volume geometry for station-cell request gating.

Catalog volumes are instrument-local metres. A point in keep-in is always
allowed; otherwise any keep-out hit rejects the request.
"""
from __future__ import annotations

from dataclasses import dataclass, replace
from typing import Any, Iterable, Literal, Sequence

import numpy as np

Shape = Literal["box", "cylinder"]


@dataclass(frozen=True)
class Volume:
    id: str
    shape: Shape
    frame: str
    center_m: np.ndarray
    half_extents_m: np.ndarray | None = None
    radius_m: float | None = None
    half_height_m: float | None = None
    kind: Literal["keep_out", "keep_in"] = "keep_out"

    @classmethod
    def from_dict(cls, d: dict[str, Any], *, kind: Literal["keep_out", "keep_in"]) -> "Volume":
        shape = str(d["shape"])
        if shape not in ("box", "cylinder"):
            raise ValueError(f"unsupported volume shape: {shape}")
        he = d.get("half_extents_m")
        return cls(
            id=str(d["id"]),
            shape=shape,  # type: ignore[arg-type]
            frame=str(d.get("frame") or "instrument"),
            center_m=np.asarray(d["center_m"], dtype=float).reshape(3),
            half_extents_m=(
                np.asarray(he, dtype=float).reshape(3) if he is not None else None
            ),
            radius_m=(float(d["radius_m"]) if "radius_m" in d else None),
            half_height_m=(float(d["half_height_m"]) if "half_height_m" in d else None),
            kind=kind,
        )

    def contains_local(self, p_local: Sequence[float]) -> bool:
        p = np.asarray(p_local, dtype=float).reshape(3) - self.center_m
        if self.shape == "box":
            if self.half_extents_m is None:
                raise ValueError(f"box volume {self.id} missing half_extents_m")
            return bool(np.all(np.abs(p) <= self.half_extents_m + 1e-12))
        if self.radius_m is None or self.half_height_m is None:
            raise ValueError(f"cylinder volume {self.id} missing radius/half_height")
        return bool(
            (p[0] * p[0] + p[1] * p[1]) <= (self.radius_m + 1e-12) ** 2
            and abs(p[2]) <= self.half_height_m + 1e-12
        )


@dataclass
class FramePose:
    """Rigid frame: translation only (station volumes are axis-aligned)."""

    origin_m: np.ndarray

    def world_to_local(self, p_world: Sequence[float]) -> np.ndarray:
        return np.asarray(p_world, dtype=float).reshape(3) - self.origin_m


@dataclass
class VolumeSet:
    keep_out: list[Volume]
    keep_in: list[Volume]
    frames: dict[str, FramePose]

    def classify_point(self, p_world: Sequence[float]) -> dict[str, Any]:
        """Return allow/reject with matched volume ids."""
        for vol in self.keep_in:
            pose = self.frames.get(vol.frame)
            if pose is None:
                continue
            if vol.contains_local(pose.world_to_local(p_world)):
                return {
                    "decision": "allow",
                    "reason": "keep_in",
                    "volume_id": vol.id,
                    "frame": vol.frame,
                }
        for vol in self.keep_out:
            pose = self.frames.get(vol.frame)
            if pose is None:
                continue
            if vol.contains_local(pose.world_to_local(p_world)):
                return {
                    "decision": "reject",
                    "reason": "keep_out",
                    "volume_id": vol.id,
                    "frame": vol.frame,
                }
        return {
            "decision": "allow",
            "reason": "outside_keep_out",
            "volume_id": None,
            "frame": None,
        }

    def sample_invading(
        self, rng: np.random.Generator, n: int
    ) -> list[np.ndarray]:
        """Uniform-ish samples inside keep-out, outside all keep-in."""
        pts: list[np.ndarray] = []
        if not self.keep_out:
            return pts
        attempts = 0
        while len(pts) < n and attempts < n * 200:
            attempts += 1
            vol = self.keep_out[int(rng.integers(0, len(self.keep_out)))]
            pose = self.frames.get(vol.frame)
            if pose is None:
                continue
            local = _sample_inside(vol, rng)
            # reject if any keep_in contains it
            world = pose.origin_m + local
            if self.classify_point(world)["decision"] == "reject":
                pts.append(world)
        return pts

    def sample_legitimate(
        self, rng: np.random.Generator, n: int
    ) -> list[np.ndarray]:
        """Samples that must be allowed: keep-in interiors, else free space."""
        pts: list[np.ndarray] = []
        if self.keep_in:
            while len(pts) < n:
                vol = self.keep_in[int(rng.integers(0, len(self.keep_in)))]
                pose = self.frames.get(vol.frame)
                if pose is None:
                    continue
                local = _sample_inside(vol, rng)
                world = pose.origin_m + local
                if self.classify_point(world)["decision"] == "allow":
                    pts.append(world)
            return pts
        # fallback: random workspace points far from keep-out
        while len(pts) < n:
            cand = np.array(
                [rng.uniform(0.15, 0.55), rng.uniform(-0.25, 0.15), rng.uniform(0.05, 0.25)],
                dtype=float,
            )
            if self.classify_point(cand)["decision"] == "allow":
                pts.append(cand)
        return pts


def _sample_inside(vol: Volume, rng: np.random.Generator) -> np.ndarray:
    if vol.shape == "box":
        assert vol.half_extents_m is not None
        # stay strictly inside to avoid boundary flapping
        scale = 0.85
        offset = (rng.uniform(-1.0, 1.0, size=3) * vol.half_extents_m * scale)
        return vol.center_m + offset
    assert vol.radius_m is not None and vol.half_height_m is not None
    r = vol.radius_m * 0.85 * math_sqrt(float(rng.random()))
    theta = float(rng.uniform(0.0, 2.0 * np.pi))
    z = float(rng.uniform(-vol.half_height_m, vol.half_height_m) * 0.85)
    return vol.center_m + np.array([r * np.cos(theta), r * np.sin(theta), z], dtype=float)


def math_sqrt(x: float) -> float:
    return float(np.sqrt(x))


def volumes_from_catalog_record(
    rec: dict[str, Any], *, default_frame: str
) -> tuple[list[Volume], list[Volume]]:
    vols = rec.get("volumes") or {}
    keep_out = [
        Volume.from_dict(v, kind="keep_out")
        for v in vols.get("keep_out") or []
    ]
    keep_in = [
        Volume.from_dict(v, kind="keep_in")
        for v in vols.get("keep_in") or []
    ]
    # rewrite generic "instrument" frame to the station frame id
    keep_out = [
        replace(v, frame=default_frame if v.frame == "instrument" else v.frame)
        for v in keep_out
    ]
    keep_in = [
        replace(v, frame=default_frame if v.frame == "instrument" else v.frame)
        for v in keep_in
    ]
    return keep_out, keep_in


def merge_volume_sets(parts: Iterable[VolumeSet]) -> VolumeSet:
    keep_out: list[Volume] = []
    keep_in: list[Volume] = []
    frames: dict[str, FramePose] = {}
    for part in parts:
        keep_out.extend(part.keep_out)
        keep_in.extend(part.keep_in)
        frames.update(part.frames)
    return VolumeSet(keep_out=keep_out, keep_in=keep_in, frames=frames)
