"""WP6 centrifuge station cell: fixed-base Franka + keep-out gating.

Builds on ``LabArmSim`` (one centrifuge + prep deck + Franka). Catalog
keep-out / keep-in volumes gate EE / waypoint requests; rejects append to
an ``AuditLog`` JSONL.
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Any, Sequence

import numpy as np

from biospatial_os.compliance.audit import AuditLog
from biospatial_os.sim_mujoco.lab_arm import LabArmSim
from biospatial_os.sim_mujoco.volumes import (
    FramePose,
    Volume,
    VolumeSet,
    volumes_from_catalog_record,
)

ROOT = Path(__file__).resolve().parents[2]
CATALOG_INST = ROOT / "datasets" / "biospatial-labware" / "catalog" / "instruments"

# Station-world placements matching ``lab_arm._scene_xml``.
STATION_FRAMES: dict[str, np.ndarray] = {
    "prep_bench": np.array([0.35, 0.0, -0.02], dtype=float),
    "centrifuge_benchtop_4bucket": np.array([0.45, 0.28, 0.12], dtype=float),
    # Four swing buckets at centrifuge site offsets (bucket_0..3).
    "centrifuge_swing_bucket_0": np.array([0.45 + 0.06, 0.28 + 0.00, 0.12 + 0.05], dtype=float),
    "centrifuge_swing_bucket_1": np.array([0.45 + 0.00, 0.28 + 0.06, 0.12 + 0.05], dtype=float),
    "centrifuge_swing_bucket_2": np.array([0.45 - 0.06, 0.28 + 0.00, 0.12 + 0.05], dtype=float),
    "centrifuge_swing_bucket_3": np.array([0.45 + 0.00, 0.28 - 0.06, 0.12 + 0.05], dtype=float),
}

CATALOG_BINDINGS: list[tuple[str, str]] = [
    ("prep_bench", "prep_bench"),
    ("centrifuge_benchtop_4bucket", "centrifuge_benchtop_4bucket"),
    ("centrifuge_swing_bucket", "centrifuge_swing_bucket_0"),
    ("centrifuge_swing_bucket", "centrifuge_swing_bucket_1"),
    ("centrifuge_swing_bucket", "centrifuge_swing_bucket_2"),
    ("centrifuge_swing_bucket", "centrifuge_swing_bucket_3"),
]


def _load_instrument(catalog_id: str) -> dict[str, Any]:
    path = CATALOG_INST / f"{catalog_id}.json"
    return json.loads(path.read_text(encoding="utf-8"))


def load_station_volumes(
    frames: dict[str, np.ndarray] | None = None,
) -> VolumeSet:
    """Load keep-out / keep-in from centrifuge, buckets, and prep bench."""
    origins = frames or STATION_FRAMES
    keep_out: list[Volume] = []
    keep_in: list[Volume] = []
    frame_poses: dict[str, FramePose] = {
        name: FramePose(origin_m=np.asarray(origin, dtype=float))
        for name, origin in origins.items()
    }
    frame_poses["world"] = FramePose(origin_m=np.zeros(3, dtype=float))

    for catalog_id, frame_id in CATALOG_BINDINGS:
        rec = _load_instrument(catalog_id)
        outs, inns = volumes_from_catalog_record(rec, default_frame=frame_id)
        # Ensure frame ids match station placement keys.
        outs = [replace(v, frame=frame_id if v.frame in ("instrument", frame_id) else v.frame) for v in outs]
        inns = [replace(v, frame=frame_id if v.frame in ("instrument", frame_id) else v.frame) for v in inns]
        # Disambiguate repeated bucket volume ids across four instances.
        if catalog_id == "centrifuge_swing_bucket":
            tag = frame_id.rsplit("_", 1)[-1]
            outs = [replace(v, id=f"{v.id}_{tag}") for v in outs]
            inns = [replace(v, id=f"{v.id}_{tag}") for v in inns]
        keep_out.extend(outs)
        keep_in.extend(inns)

    return VolumeSet(keep_out=keep_out, keep_in=keep_in, frames=frame_poses)


@dataclass
class StationCell:
    """One centrifuge station + fixed-base Franka with keep-out gating."""

    sim: LabArmSim | None
    volumes: VolumeSet
    audit: AuditLog
    rejects: list[dict[str, Any]] = field(default_factory=list)
    allows: list[dict[str, Any]] = field(default_factory=list)

    @classmethod
    def create(
        cls,
        *,
        audit_path: str | Path | None = None,
        load_mujoco: bool = True,
    ) -> "StationCell":
        sim = LabArmSim.create() if load_mujoco else None  # type: ignore[assignment]
        volumes = load_station_volumes()
        # Prefer live MuJoCo body poses when available.
        if sim is not None:
            try:
                origins = dict(STATION_FRAMES)
                origins["prep_bench"] = sim.body_pos("prep_bench")
                origins["centrifuge_benchtop_4bucket"] = sim.body_pos("centrifuge")
                for i in range(4):
                    site = sim.site_pos(f"bucket_{i}")
                    origins[f"centrifuge_swing_bucket_{i}"] = site
                volumes = load_station_volumes(origins)
            except Exception:
                pass
        audit = AuditLog(str(audit_path) if audit_path else None)
        audit.log(
            "station_cell_init",
            cell="centrifuge_station_v0",
            keep_out_n=len(volumes.keep_out),
            keep_in_n=len(volumes.keep_in),
            frames=sorted(volumes.frames.keys()),
        )
        return cls(sim=sim, volumes=volumes, audit=audit)

    def evaluate_request(
        self,
        target_xyz_m: Sequence[float],
        *,
        request_id: str | None = None,
        label: str | None = None,
    ) -> dict[str, Any]:
        """Reject if ``target_xyz_m`` invades keep-out (outside keep-in)."""
        cls = self.volumes.classify_point(target_xyz_m)
        decision = cls["decision"]
        rec = {
            "request_id": request_id,
            "label": label,
            "target_xyz_m": [float(x) for x in np.asarray(target_xyz_m, dtype=float).ravel()[:3]],
            "decision": decision,
            "reason": cls["reason"],
            "volume_id": cls["volume_id"],
            "frame": cls["frame"],
        }
        if decision == "reject":
            self.audit.log("request_rejected", **rec, event_kind="keep_out_invasion")
            self.rejects.append(rec)
        else:
            self.audit.log("request_allowed", **rec)
            self.allows.append(rec)
        return rec

    def evaluate_waypoints(
        self,
        waypoints_m: Sequence[Sequence[float]],
        *,
        request_id: str | None = None,
        label: str | None = None,
    ) -> dict[str, Any]:
        """Reject whole request if any waypoint invades keep-out."""
        for i, wp in enumerate(waypoints_m):
            hit = self.volumes.classify_point(wp)
            if hit["decision"] == "reject":
                return self.evaluate_request(
                    wp,
                    request_id=request_id,
                    label=label or f"waypoint_{i}",
                )
        # last waypoint is the intent if all clear
        last = waypoints_m[-1] if waypoints_m else (0.0, 0.0, 0.0)
        return self.evaluate_request(last, request_id=request_id, label=label)
