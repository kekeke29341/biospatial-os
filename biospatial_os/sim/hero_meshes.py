"""WP10: hero-only visual mesh swaps (collision shapes unchanged).

Eight named assets get OBJ visuals as *visual-only* overlays. Existing
collision geometry is left intact so WP3 penetration gates stay comparable.
"""
from __future__ import annotations

from pathlib import Path
from typing import Any

import pybullet as p

from ..config import LABWARE_VISUAL, _proxy

# Eight slots from the S1/S2 brief (visual only).
HERO_SLOTS: dict[str, str | None] = {
    "well_plate": _proxy("microplate_96_shallow.obj"),
    "tube_rack": _proxy("tube_rack_15ml_24.obj"),
    "tip_rack": _proxy("tip_rack_96.obj"),
    "centrifuge": _proxy("centrifuge_benchtop_4bucket.obj") or _proxy("centrifuge_benchtop.obj"),
    "bucket": _proxy("swing_bucket_rotor_rack.obj") or _proxy("ice_bucket_cart.obj"),
    "gripper": _proxy("gripper_tool_changer.obj"),
    "bench": _proxy("laminar_flow_bench.obj") or _proxy("sample_receipt_bench.obj"),
    "bsc_front": _proxy("biosafety_cabinet_6ft.obj") or _proxy("biosafety_cabinet_4ft.obj"),
}

# Body-name aliases inside LabRoom / patrol worlds.
_BODY_ALIASES: dict[str, tuple[str, ...]] = {
    "well_plate": ("well_plate", "ansi_sbs_96_shallow"),
    "tube_rack": ("tube_rack",),
    "tip_rack": ("tip_rack", "tip_rack_96"),
    "centrifuge": ("centrifuge", "centrifuge_benchtop_4bucket"),
    "bucket": ("bucket", "centrifuge_swing_bucket", "swing_bucket"),
    "gripper": ("gripper", "gripper_visual"),
    "bench": ("prep_bench", "table", "bench"),
    "bsc_front": ("biosafety_cabinet_6ft", "bsc_glass_a", "bsc_pad"),
}


def hero_mesh_inventory() -> dict[str, dict[str, Any]]:
    """Report which of the 8 slots resolve to an on-disk OBJ."""
    out: dict[str, dict[str, Any]] = {}
    for slot, path in HERO_SLOTS.items():
        ok = bool(path) and Path(path).is_file()
        out[slot] = {
            "path": path,
            "exists": ok,
            "bytes": Path(path).stat().st_size if ok else 0,
            "labware_visual_fallback": LABWARE_VISUAL.get(slot),
        }
    return out


def _mesh_scale_for(slot: str) -> list[float]:
    # Proxies are authored near metres; slight shrink for overlays that sit on
    # larger collision boxes (BSC / bench) so they read as front panels.
    if slot in {"bench", "bsc_front"}:
        return [0.55, 0.55, 0.55]
    if slot == "gripper":
        return [0.35, 0.35, 0.35]
    if slot == "bucket":
        return [0.45, 0.45, 0.45]
    return [1.0, 1.0, 1.0]


def attach_visual_only_mesh(
    *,
    mesh_path: str,
    position,
    orientation,
    rgba=(0.92, 0.93, 0.94, 1.0),
    scale: list[float] | None = None,
) -> int:
    """Create a massless, collision-less mesh body (visual overlay)."""
    sc = scale or [1.0, 1.0, 1.0]
    vis = p.createVisualShape(
        p.GEOM_MESH,
        fileName=mesh_path,
        meshScale=sc,
        rgbaColor=list(rgba),
    )
    return p.createMultiBody(
        baseMass=0.0,
        baseCollisionShapeIndex=-1,
        baseVisualShapeIndex=vis,
        basePosition=list(position),
        baseOrientation=orientation,
    )


def apply_hero_overlays(
    bodies: dict[str, int],
    *,
    gripper_pose: tuple | None = None,
) -> dict[str, Any]:
    """Hide host visuals and attach OBJ overlays. Collision bodies untouched.

    ``gripper_pose`` is optional ``(position, orientation)`` for the EE overlay
    when no body named gripper exists.
    """
    applied: dict[str, Any] = {"overlays": {}, "skipped": {}, "collision_bodies_unchanged": True}
    inv = hero_mesh_inventory()

    for slot, aliases in _BODY_ALIASES.items():
        mesh = HERO_SLOTS.get(slot)
        if not mesh or not inv[slot]["exists"]:
            applied["skipped"][slot] = "missing_mesh"
            continue

        host_id = None
        host_key = None
        for alias in aliases:
            if alias in bodies:
                host_id = bodies[alias]
                host_key = alias
                break

        if host_id is None and slot == "gripper" and gripper_pose is not None:
            pos, orn = gripper_pose
            oid = attach_visual_only_mesh(
                mesh_path=mesh, position=pos, orientation=orn,
                scale=_mesh_scale_for(slot),
            )
            applied["overlays"][slot] = {
                "overlay_id": oid, "host": None, "mesh": mesh,
            }
            continue

        # Patrol worlds often omit a free bucket body; park overlay on centrifuge.
        if host_id is None and slot == "bucket":
            cen = bodies.get("centrifuge") or bodies.get("centrifuge_benchtop_4bucket")
            if cen is not None:
                cpos, corn = p.getBasePositionAndOrientation(cen)
                pos = (cpos[0] + 0.18, cpos[1], cpos[2] + 0.05)
                oid = attach_visual_only_mesh(
                    mesh_path=mesh, position=pos, orientation=corn,
                    scale=_mesh_scale_for(slot),
                )
                applied["overlays"][slot] = {
                    "overlay_id": oid, "host": None, "mesh": mesh,
                    "parked_at": "centrifuge",
                }
                continue

        if host_id is None:
            applied["skipped"][slot] = f"no_body_among_{aliases}"
            continue

        # Transparent-out the host visual so the mesh reads as the surface.
        try:
            p.changeVisualShape(host_id, -1, rgbaColor=[0.9, 0.9, 0.9, 0.0])
        except Exception:
            pass
        pos, orn = p.getBasePositionAndOrientation(host_id)
        # BSC glass: nudge overlay to the sash face.
        if slot == "bsc_front":
            pos = (pos[0], pos[1] - 0.05, pos[2] + 0.15)
        oid = attach_visual_only_mesh(
            mesh_path=mesh, position=pos, orientation=orn,
            scale=_mesh_scale_for(slot),
        )
        applied["overlays"][slot] = {
            "overlay_id": oid,
            "host": host_key,
            "host_id": host_id,
            "mesh": mesh,
        }
    return applied
