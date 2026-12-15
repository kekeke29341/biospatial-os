"""Simple keep-out checks for pipette nozzle during electric wetlab work.

Not a full StationCell volume set — a lightweight envelope around the
centrifuge lid so pipette transfers stay on the liquid deck.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import numpy as np


@dataclass(frozen=True)
class AxisAlignedBox:
    low: tuple[float, float, float]
    high: tuple[float, float, float]

    def contains(self, p: np.ndarray) -> bool:
        return bool(np.all(p >= np.asarray(self.low)) and np.all(p <= np.asarray(self.high)))

    def center(self) -> np.ndarray:
        return 0.5 * (np.asarray(self.low, dtype=float) + np.asarray(self.high, dtype=float))

    def volume(self) -> float:
        """Axis-aligned box volume (m³); zero if any edge is inverted."""
        d = np.asarray(self.high, dtype=float) - np.asarray(self.low, dtype=float)
        if np.any(d < 0.0):
            return 0.0
        return float(np.prod(d))

    def inflate(self, margin_m: float) -> "AxisAlignedBox":
        """Return a new box expanded (or shrunk if negative) by ``margin_m``."""
        m = float(margin_m)
        low = tuple(float(v) - m for v in self.low)
        high = tuple(float(v) + m for v in self.high)
        return AxisAlignedBox(low=low, high=high)  # type: ignore[arg-type]

    def extent(self) -> np.ndarray:
        """Edge lengths ``(dx, dy, dz)`` in metres (clamped at 0)."""
        d = np.asarray(self.high, dtype=float) - np.asarray(self.low, dtype=float)
        return np.maximum(d, 0.0)

    def surface_area(self) -> float:
        """Axis-aligned box surface area (m²); zero if any edge inverted."""
        raw = np.asarray(self.high, dtype=float) - np.asarray(self.low, dtype=float)
        if np.any(raw < 0.0):
            return 0.0
        dx, dy, dz = (float(raw[0]), float(raw[1]), float(raw[2]))
        return 2.0 * (dx * dy + dy * dz + dz * dx)

    @classmethod
    def from_center_half(cls, center: tuple[float, float, float], half: tuple[float, float, float]) -> "AxisAlignedBox":
        """Build an AABB from center + half-extents."""
        c = np.asarray(center, dtype=float)
        h = np.asarray(half, dtype=float)
        low = tuple(float(v) for v in (c - h))
        high = tuple(float(v) for v in (c + h))
        return cls(low=low, high=high)  # type: ignore[arg-type]

    def half_extent(self) -> np.ndarray:
        """Half of each edge length ``(hx, hy, hz)`` in metres."""
        return 0.5 * self.extent()

    def as_dict(self) -> dict[str, Any]:
        """JSON-friendly AABB snapshot."""
        return {
            "low": list(self.low),
            "high": list(self.high),
            "center": self.center().tolist(),
            "extent": self.extent().tolist(),
            "half_extent": self.half_extent().tolist(),
            "volume_m3": self.volume(),
            "surface_area_m2": self.surface_area(),
        }

    def contains_box(self, other: "AxisAlignedBox") -> bool:
        """True when ``other`` lies entirely inside this AABB (inclusive)."""
        return (
            other.low[0] >= self.low[0]
            and other.low[1] >= self.low[1]
            and other.low[2] >= self.low[2]
            and other.high[0] <= self.high[0]
            and other.high[1] <= self.high[1]
            and other.high[2] <= self.high[2]
        )

    def is_empty(self) -> bool:
        """True when volume is zero (degenerate or inverted edges)."""
        return self.volume() <= 0.0

    def translate(self, dx: float, dy: float, dz: float) -> "AxisAlignedBox":
        """Return a copy shifted by ``(dx, dy, dz)`` metres."""
        return AxisAlignedBox(
            low=(self.low[0] + dx, self.low[1] + dy, self.low[2] + dz),
            high=(self.high[0] + dx, self.high[1] + dy, self.high[2] + dz),
        )

    def scale_from_center(self, factor: float) -> "AxisAlignedBox":
        """Uniformly scale extents about the center (factor>0)."""
        f = float(factor)
        if f <= 0.0:
            return AxisAlignedBox(low=self.center().tolist(), high=self.center().tolist())  # type: ignore[arg-type]
        c = self.center()
        h = self.half_extent() * f
        return AxisAlignedBox.from_center_half(
            (float(c[0]), float(c[1]), float(c[2])),
            (float(h[0]), float(h[1]), float(h[2])),
        )

    def corners(self) -> list[tuple[float, float, float]]:
        """Eight AABB corner points as ``(x, y, z)`` tuples."""
        xs = (self.low[0], self.high[0])
        ys = (self.low[1], self.high[1])
        zs = (self.low[2], self.high[2])
        return [(float(x), float(y), float(z)) for x in xs for y in ys for z in zs]

    def diagonal_m(self) -> float:
        """Space diagonal length of the AABB (metres)."""
        import numpy as np

        return float(np.linalg.norm(self.extent()))

    def aspect_ratios(self) -> tuple[float, float, float]:
        """Edge length ratios ``(dx, dy, dz) / max(extent)`` (zeros if empty)."""
        e = self.extent()
        m = float(max(e)) if float(max(e)) > 0.0 else 0.0
        if m <= 0.0:
            return (0.0, 0.0, 0.0)
        return (float(e[0]) / m, float(e[1]) / m, float(e[2]) / m)

    def expanded_copy(self, margin_m: float) -> "AxisAlignedBox":
        """Alias for ``inflate`` — expand/shrink by ``margin_m``."""
        return self.inflate(margin_m)

    def contains_origin(self) -> bool:
        """True when the world origin ``(0,0,0)`` lies inside this AABB."""
        import numpy as np

        return self.contains(np.zeros(3, dtype=float))

    def footprint_area_m2(self) -> float:
        """XY footprint area ``dx * dy`` (m²); 0 if inverted."""
        e = self.extent()
        return float(e[0] * e[1])

    def height_m(self) -> float:
        """Z extent in metres."""
        return float(self.extent()[2])

    def width_m(self) -> float:
        """X extent in metres."""
        return float(self.extent()[0])

    def depth_m(self) -> float:
        """Y extent in metres."""
        return float(self.extent()[1])

    def dims_m(self) -> tuple[float, float, float]:
        """``(width_m, depth_m, height_m)`` edge lengths."""
        return (self.width_m(), self.depth_m(), self.height_m())

    def is_cube(self, *, tol: float = 1e-9) -> bool:
        """True when all three extents match within ``tol``."""
        w, d, h = self.dims_m()
        return abs(w - d) <= tol and abs(d - h) <= tol and w > 0.0

    def longest_edge_m(self) -> float:
        """Length of the longest AABB edge (metres)."""
        return float(max(self.dims_m()))

    def shortest_edge_m(self) -> float:
        """Length of the shortest AABB edge (metres)."""
        return float(min(self.dims_m()))

    def edge_span_m(self) -> float:
        """``longest_edge_m - shortest_edge_m``."""
        return float(self.longest_edge_m() - self.shortest_edge_m())

    def is_square_footprint(self, *, tol: float = 1e-9) -> bool:
        """True when width and depth match within ``tol``."""
        return abs(self.width_m() - self.depth_m()) <= tol

    def volume_m3(self) -> float:
        """AABB volume in cubic metres (alias for ``volume``)."""
        return float(self.volume())

    def aspect_max(self) -> float:
        """Max / min edge ratio (1.0 for a cube; 0 if degenerate)."""
        short = self.shortest_edge_m()
        if short <= 0.0:
            return 0.0
        return float(self.longest_edge_m() / short)

    def centroid_xyz(self) -> tuple[float, float, float]:
        """Geometric center of the AABB."""
        lo, hi = self.low, self.high
        return (
            0.5 * (float(lo[0]) + float(hi[0])),
            0.5 * (float(lo[1]) + float(hi[1])),
            0.5 * (float(lo[2]) + float(hi[2])),
        )

    def footprint_aspect(self) -> float:
        """width / depth (0 if depth is 0)."""
        d = self.depth_m()
        if d <= 0.0:
            return 0.0
        return float(self.width_m() / d)

    def center_tuple(self) -> tuple[float, float, float]:
        """Center as a float tuple (alias of centroid_xyz)."""
        return self.centroid_xyz()

    def diagonal_xy_m(self) -> float:
        """Footprint diagonal ``sqrt(w^2 + d^2)``."""
        import math
        return float(math.hypot(self.width_m(), self.depth_m()))

    def is_positive_volume(self) -> bool:
        """True when volume_m3 > 0."""
        return self.volume_m3() > 0.0

    def is_degenerate(self) -> bool:
        """True when the AABB has non-positive volume."""
        return not self.is_positive_volume()

    def surface_area_m2(self) -> float:
        """Alias for ``surface_area``."""
        return float(self.surface_area())

    def extent_tuple(self) -> tuple[float, float, float]:
        """Edge lengths as a float tuple."""
        e = self.extent()
        return (float(e[0]), float(e[1]), float(e[2]))


    def edge_ratio(self) -> float:
        """Alias for ``aspect_max``."""
        return float(self.aspect_max())


    def inflate_roundtrip_ok(self, margin_m: float = 0.01) -> bool:
        """True when inflate(margin).inflate(-margin) recovers volume."""
        back = self.inflate(margin_m).inflate(-margin_m)
        return abs(back.volume() - self.volume()) < 1e-12


    def as_dict_ok(self) -> bool:
        """True when as_dict has volume and extent keys."""
        d = self.as_dict()
        return "volume_m3" in d and "extent" in d and "center" in d


    def center_matches_centroid(self) -> bool:
        """True when center() matches centroid_xyz within tol."""
        c = self.center()
        t = self.centroid_xyz()
        return all(abs(float(c[i]) - t[i]) < 1e-12 for i in range(3))

    def dims_match_extent(self) -> bool:
        """True when dims_m matches extent_tuple."""
        return self.dims_m() == self.extent_tuple()


# Rough keep-out: centrifuge body (matches lab_arm centrifuge placement).
CENTRIFUGE_KEEP_OUT = AxisAlignedBox(
    low=(0.34, 0.17, 0.02),
    high=(0.56, 0.39, 0.28),
)

# Preferred work envelope for pipette liquid deck (includes C/D row + waste).
# Y high covers WASTE_ZONE (to 0.28) so waste hover stays ok=True.
PIPETTE_KEEP_IN = AxisAlignedBox(
    low=(0.30, -0.08, 0.02),
    high=(0.70, 0.30, 0.35),
)

# Tip rack footprint (electric wetlab tip_p200_* origins).
# Y high stays below CENTRIFUGE_KEEP_OUT.low.y (0.17) so corners don't
# land on the shared AABB face (contains uses inclusive bounds).
TIP_RACK_ZONE = AxisAlignedBox(
    low=(0.50, 0.07, 0.04),
    high=(0.60, 0.165, 0.16),
)

# Waste hover region (well_waste site ~0.62, 0.22, 0.05).
WASTE_ZONE = AxisAlignedBox(
    low=(0.58, 0.16, 0.02),
    high=(0.68, 0.28, 0.20),
)

# Planned P1000 blue-box rack (TIP_P1000_ORIGINS_PLANNED); south of yellow P200.
# Y high stays below TIP_RACK_ZONE.low.y (0.07) so AABBs do not share a face.
TIP_P1000_PLANNED_ZONE = AxisAlignedBox(
    low=(0.50, -0.01, 0.04),
    high=(0.60, 0.065, 0.14),
)


def boxes_overlap(a: AxisAlignedBox, b: AxisAlignedBox) -> bool:
    """True if inclusive AABBs share any volume (faces count)."""
    return (
        a.low[0] <= b.high[0]
        and a.high[0] >= b.low[0]
        and a.low[1] <= b.high[1]
        and a.high[1] >= b.low[1]
        and a.low[2] <= b.high[2]
        and a.high[2] >= b.low[2]
    )


def boxes_clear(a: AxisAlignedBox, b: AxisAlignedBox) -> bool:
    """True when AABBs do not overlap (complement of ``boxes_overlap``)."""
    return not boxes_overlap(a, b)


def boxes_separation_m(a: AxisAlignedBox, b: AxisAlignedBox) -> float:
    """Euclidean gap between AABBs (0 when overlapping / touching)."""
    if boxes_overlap(a, b):
        return 0.0
    gaps = []
    for i in range(3):
        if a.high[i] < b.low[i]:
            gaps.append(b.low[i] - a.high[i])
        elif b.high[i] < a.low[i]:
            gaps.append(a.low[i] - b.high[i])
        else:
            gaps.append(0.0)
    return float(np.linalg.norm(np.asarray(gaps, dtype=float)))


def boxes_union_volume_m3(a: AxisAlignedBox, b: AxisAlignedBox) -> float:
    """Volume of the AABB that encloses both boxes (not the set-union volume)."""
    return boxes_union(a, b).volume()


def boxes_enclosing_ok(a: AxisAlignedBox, b: AxisAlignedBox) -> bool:
    """True when the enclosing AABB of ``a`` and ``b`` has positive volume."""
    return boxes_union_volume_m3(a, b) > 0.0


def boxes_touch_or_overlap(a: AxisAlignedBox, b: AxisAlignedBox) -> bool:
    """True when AABBs overlap or share a face (``boxes_separation_m`` is 0)."""
    return boxes_separation_m(a, b) <= 0.0


def boxes_iou(a: AxisAlignedBox, b: AxisAlignedBox) -> float:
    """Intersection-over-union of two AABBs in ``[0, 1]`` (0 when no overlap)."""
    inter = boxes_intersection_volume_m3(a, b)
    if inter <= 0.0:
        return 0.0
    union = boxes_union_volume_m3(a, b)
    if union <= 0.0:
        return 0.0
    return float(inter / union)


def boxes_volume_ratio(a: AxisAlignedBox, b: AxisAlignedBox) -> float:
    """``volume(a) / volume(b)``; 0 when ``b`` is empty."""
    vb = b.volume()
    if vb <= 0.0:
        return 0.0
    return float(a.volume() / vb)


def boxes_center_distance_m(a: AxisAlignedBox, b: AxisAlignedBox) -> float:
    """Euclidean distance between AABB centers (metres)."""
    return float(np.linalg.norm(a.center() - b.center()))


def boxes_same(a: AxisAlignedBox, b: AxisAlignedBox, *, tol: float = 1e-12) -> bool:
    """True when low/high corners match within ``tol``."""
    al = np.asarray(a.low, dtype=float)
    ah = np.asarray(a.high, dtype=float)
    bl = np.asarray(b.low, dtype=float)
    bh = np.asarray(b.high, dtype=float)
    return bool(np.all(np.abs(al - bl) <= tol) and np.all(np.abs(ah - bh) <= tol))


def named_zone_box(name: str) -> AxisAlignedBox | None:
    """Lookup a named hygiene zone AABB by ``zone_volumes_m3`` key."""
    mapping = {
        "keep_in": PIPETTE_KEEP_IN,
        "centrifuge_keepout": CENTRIFUGE_KEEP_OUT,
        "tip_rack": TIP_RACK_ZONE,
        "waste": WASTE_ZONE,
        "p1000_planned": TIP_P1000_PLANNED_ZONE,
    }
    return mapping.get(str(name))


def boxes_union(a: AxisAlignedBox, b: AxisAlignedBox) -> AxisAlignedBox:
    """Axis-aligned bounding box of the union of ``a`` and ``b``."""
    low = tuple(min(a.low[i], b.low[i]) for i in range(3))
    high = tuple(max(a.high[i], b.high[i]) for i in range(3))
    return AxisAlignedBox(low=low, high=high)  # type: ignore[arg-type]


def boxes_intersection(a: AxisAlignedBox, b: AxisAlignedBox) -> AxisAlignedBox | None:
    """Intersection AABB, or None when boxes do not overlap."""
    if not boxes_overlap(a, b):
        return None
    low = tuple(max(a.low[i], b.low[i]) for i in range(3))
    high = tuple(min(a.high[i], b.high[i]) for i in range(3))
    return AxisAlignedBox(low=low, high=high)  # type: ignore[arg-type]


def boxes_intersection_volume_m3(a: AxisAlignedBox, b: AxisAlignedBox) -> float:
    """Volume of AABB intersection (0 when disjoint)."""
    inter = boxes_intersection(a, b)
    return 0.0 if inter is None else inter.volume()


def zone_separation_ok() -> dict[str, bool]:
    """Deck zone hygiene: tip-rack/waste/P1000-planned clear of centrifuge."""
    return {
        "tip_rack_clear": boxes_clear(TIP_RACK_ZONE, CENTRIFUGE_KEEP_OUT),
        "waste_clear": boxes_clear(WASTE_ZONE, CENTRIFUGE_KEEP_OUT),
        "tip_rack_in_keep_in": PIPETTE_KEEP_IN.contains(TIP_RACK_ZONE.center()),
        "waste_in_keep_in": PIPETTE_KEEP_IN.contains(WASTE_ZONE.center()),
        "p1000_planned_clear": boxes_clear(TIP_P1000_PLANNED_ZONE, CENTRIFUGE_KEEP_OUT),
        "p1000_planned_in_keep_in": PIPETTE_KEEP_IN.contains(TIP_P1000_PLANNED_ZONE.center()),
        "p1000_planned_clear_of_p200": boxes_clear(TIP_P1000_PLANNED_ZONE, TIP_RACK_ZONE),
    }


def zone_separation_all_ok() -> bool:
    """True when every ``zone_separation_ok`` hygiene flag is True."""
    return all(zone_separation_ok().values())


def zone_separation_failures() -> list[str]:
    """Names of ``zone_separation_ok`` flags that are currently False."""
    return [k for k, v in zone_separation_ok().items() if not v]


def planned_p1000_origins_in_zone() -> dict[str, Any]:
    """Check staged TIP_P1000_ORIGINS_PLANNED centers sit in TIP_P1000_PLANNED_ZONE."""
    from biospatial_os.sim_mujoco.pipette_wetlab_fragment import TIP_P1000_ORIGINS_PLANNED

    results = []
    for i, origin in enumerate(TIP_P1000_ORIGINS_PLANNED):
        p = np.asarray(origin, dtype=float)
        results.append(
            {
                "index": i,
                "pos": p.tolist(),
                "in_zone": TIP_P1000_PLANNED_ZONE.contains(p),
                "ok": evaluate_nozzle_pose(p)["ok"],
            }
        )
    return {
        "n": len(results),
        "all_in_zone": all(r["in_zone"] for r in results) if results else True,
        "all_ok": all(r["ok"] for r in results) if results else True,
        "results": results,
    }


def deck_hygiene_snapshot() -> dict[str, Any]:
    """One-shot overnight hygiene: separation flags + zone volumes + P1000 planned."""
    from biospatial_os.sim_mujoco.pipette_wetlab_fragment import tip_rack_inventory_snapshot

    return {
        "zone_centers_m": zone_centers_m(),
        "n_named_zones": n_named_zones(),
        "zone_separation": zone_separation_ok(),
        "zone_separation_all_ok": zone_separation_all_ok(),
        "zone_volumes_m3": zone_volumes_m3(),
        "zone_surface_areas_m2": zone_surface_areas_m2(),
        "n_named_zones": n_named_zones(),
        "zone_separations_m": {
            "tip_rack_centrifuge": boxes_separation_m(TIP_RACK_ZONE, CENTRIFUGE_KEEP_OUT),
            "waste_centrifuge": boxes_separation_m(WASTE_ZONE, CENTRIFUGE_KEEP_OUT),
            "p1000_centrifuge": boxes_separation_m(TIP_P1000_PLANNED_ZONE, CENTRIFUGE_KEEP_OUT),
            "p1000_p200": boxes_separation_m(TIP_P1000_PLANNED_ZONE, TIP_RACK_ZONE),
        },
        "planned_p1000": planned_p1000_origins_in_zone(),
        "n_p1000_origins_live": _n_p1000_origins_live(),
        "tip_rack_inventory": tip_rack_inventory_snapshot(),
        "named_zone_names": list(named_zone_names()),
        "zone_separation_failures": zone_separation_failures(),
    }


def _n_p1000_origins_live() -> int:
    from biospatial_os.sim_mujoco.pipette_wetlab_fragment import TIP_P1000_ORIGINS

    return len(TIP_P1000_ORIGINS)


def zone_volumes_m3() -> dict[str, float]:
    """Named AABB volumes for overnight / CI hygiene snapshots."""
    return {
        "keep_in": PIPETTE_KEEP_IN.volume(),
        "centrifuge_keepout": CENTRIFUGE_KEEP_OUT.volume(),
        "tip_rack": TIP_RACK_ZONE.volume(),
        "waste": WASTE_ZONE.volume(),
        "p1000_planned": TIP_P1000_PLANNED_ZONE.volume(),
    }


def n_named_zones() -> int:
    """How many named zones appear in ``zone_volumes_m3``."""
    return len(zone_volumes_m3())


def zone_centers_m() -> dict[str, list[float]]:
    """Named AABB centers (metres) for overnight / CI hygiene snapshots."""
    return {
        "keep_in": PIPETTE_KEEP_IN.center().tolist(),
        "centrifuge_keepout": CENTRIFUGE_KEEP_OUT.center().tolist(),
        "tip_rack": TIP_RACK_ZONE.center().tolist(),
        "waste": WASTE_ZONE.center().tolist(),
        "p1000_planned": TIP_P1000_PLANNED_ZONE.center().tolist(),
    }


def named_zone_names() -> tuple[str, ...]:
    """Stable ordered names of zones in ``zone_volumes_m3``."""
    return tuple(zone_volumes_m3().keys())


def zone_surface_areas_m2() -> dict[str, float]:
    """Named AABB surface areas for overnight / CI hygiene snapshots."""
    return {
        "keep_in": PIPETTE_KEEP_IN.surface_area(),
        "centrifuge_keepout": CENTRIFUGE_KEEP_OUT.surface_area(),
        "tip_rack": TIP_RACK_ZONE.surface_area(),
        "waste": WASTE_ZONE.surface_area(),
        "p1000_planned": TIP_P1000_PLANNED_ZONE.surface_area(),
    }


def evaluate_nozzle_pose(pos: np.ndarray) -> dict[str, Any]:
    p = np.asarray(pos, dtype=float).ravel()[:3]
    in_keepout = CENTRIFUGE_KEEP_OUT.contains(p)
    in_work = PIPETTE_KEEP_IN.contains(p)
    in_tip_rack = TIP_RACK_ZONE.contains(p)
    in_waste = WASTE_ZONE.contains(p)
    in_p1000_planned = TIP_P1000_PLANNED_ZONE.contains(p)
    # Tip-rack / waste / planned-P1000 zones are valid even if keep-in drifts.
    in_allowed = in_work or in_tip_rack or in_waste or in_p1000_planned
    return {
        "pos": p.tolist(),
        "centrifuge_keepout": in_keepout,
        "in_pipette_work_envelope": in_work,
        "in_tip_rack_zone": in_tip_rack,
        "in_waste_zone": in_waste,
        "in_p1000_planned_zone": in_p1000_planned,
        "ok": (not in_keepout) and in_allowed,
    }


def evaluate_nozzle_poses(positions: list[np.ndarray] | list[list[float]]) -> dict[str, Any]:
    """Batch nozzle pose checks; returns per-pose results + aggregate ok."""
    results = [evaluate_nozzle_pose(np.asarray(p, dtype=float)) for p in positions]
    n_ok = sum(1 for r in results if r["ok"])
    return {
        "n": len(results),
        "n_ok": n_ok,
        "n_fail": len(results) - n_ok,
        "ok": all(r["ok"] for r in results) if results else True,
        "results": results,
    }


def nozzle_pose_ok(pos: np.ndarray | list[float]) -> bool:
    """True when a single nozzle pose clears keep-out and sits in an allowed zone."""
    return bool(evaluate_nozzle_pose(np.asarray(pos, dtype=float))["ok"])


def nozzle_poses_all_ok(positions: list[np.ndarray] | list[list[float]]) -> bool:
    """True when every pose in ``positions`` passes ``nozzle_pose_ok``."""
    return bool(evaluate_nozzle_poses(positions)["ok"])

def zone_half_extents_m() -> dict[str, list[float]]:
    """Named AABB half-extents (metres) for overnight / CI hygiene snapshots."""
    return {
        "keep_in": PIPETTE_KEEP_IN.half_extent().tolist(),
        "centrifuge_keepout": CENTRIFUGE_KEEP_OUT.half_extent().tolist(),
        "tip_rack": TIP_RACK_ZONE.half_extent().tolist(),
        "waste": WASTE_ZONE.half_extent().tolist(),
        "p1000_planned": TIP_P1000_PLANNED_ZONE.half_extent().tolist(),
    }

def nozzle_fail_count(positions: list) -> int:
    """How many poses in ``positions`` fail ``nozzle_pose_ok``."""
    return int(evaluate_nozzle_poses(positions)["n_fail"])

def hygiene_all_ok() -> bool:
    """True when zone separations pass and planned P1000 origins are in-zone."""
    return bool(zone_separation_all_ok() and planned_p1000_origins_in_zone()["all_ok"])

def named_zone_volume_m3(name: str) -> float | None:
    """Volume of a named hygiene zone, or None if unknown."""
    vols = zone_volumes_m3()
    if str(name) not in vols:
        return None
    return float(vols[str(name)])


def n_zone_separation_flags() -> int:
    """How many flags ``zone_separation_ok`` reports."""
    return len(zone_separation_ok())

def keep_in_contains_tip_rack() -> bool:
    """True when TIP_RACK_ZONE is fully inside PIPETTE_KEEP_IN."""
    return PIPETTE_KEEP_IN.contains_box(TIP_RACK_ZONE)

def keep_in_contains_waste() -> bool:
    """True when WASTE_ZONE is fully inside PIPETTE_KEEP_IN."""
    return PIPETTE_KEEP_IN.contains_box(WASTE_ZONE)

def keep_in_contains_p1000() -> bool:
    """True when TIP_P1000_PLANNED_ZONE is fully inside PIPETTE_KEEP_IN."""
    return PIPETTE_KEEP_IN.contains_box(TIP_P1000_PLANNED_ZONE)

def keep_in_zone_containment() -> dict[str, bool]:
    """Whether key deck zones sit inside PIPETTE_KEEP_IN."""
    return {
        "tip_rack": keep_in_contains_tip_rack(),
        "waste": keep_in_contains_waste(),
        "p1000": keep_in_contains_p1000(),
    }


def hygiene_containment_ok() -> bool:
    """True when tip_rack, waste, and p1000 zones sit inside keep-in."""
    c = keep_in_zone_containment()
    return bool(c.get("tip_rack") and c.get("waste") and c.get("p1000"))


def hygiene_separations_ok() -> bool:
    """Alias for ``zone_separation_all_ok``."""
    return zone_separation_all_ok()


def hygiene_n_flags() -> int:
    """Alias for ``n_zone_separation_flags``."""
    return n_zone_separation_flags()


def hygiene_n_zones() -> int:
    """How many named hygiene zones exist."""
    return len(named_zone_names())


def keepout_zones_nonempty() -> bool:
    """True when named hygiene zones exist."""
    return hygiene_n_zones() > 0

def hygiene_flags_positive() -> bool:
    """True when hygiene flag count is positive."""
    return hygiene_n_flags() > 0


def hygiene_separations_positive() -> bool:
    """True when separations ok and flags positive."""
    return hygiene_separations_ok() and hygiene_flags_positive()
