"""Read BioSpatial labware / instrument / scene catalog records."""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from biospatial_os.config import LabwareSpec


def default_catalog_root() -> Path:
    # biospatial_os/labware_dataset/catalog.py -> repo root / datasets/...
    return Path(__file__).resolve().parents[2] / "datasets" / "biospatial-labware"


@dataclass
class Catalog:
    root: Path
    labware: dict[str, dict[str, Any]] = field(default_factory=dict)
    instruments: dict[str, dict[str, Any]] = field(default_factory=dict)
    scenes: dict[str, dict[str, Any]] = field(default_factory=dict)
    manifest: dict[str, Any] = field(default_factory=dict)

    def resolve_asset(self, rel: str) -> Path:
        return (self.root / rel).resolve()

    def labware_ids(self) -> list[str]:
        return sorted(self.labware)

    def scene(self, scene_id: str) -> dict[str, Any]:
        return self.scenes[scene_id]


def _load_dir(path: Path) -> dict[str, dict[str, Any]]:
    out: dict[str, dict[str, Any]] = {}
    if not path.exists():
        return out
    for fp in sorted(path.glob("*.json")):
        data = json.loads(fp.read_text(encoding="utf-8"))
        out[data["id"]] = data
    return out


def load_catalog(root: Path | None = None) -> Catalog:
    root = Path(root) if root else default_catalog_root()
    manifest_path = root / "manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8")) if manifest_path.exists() else {}
    return Catalog(
        root=root,
        labware=_load_dir(root / "catalog" / "labware"),
        instruments=_load_dir(root / "catalog" / "instruments"),
        scenes=_load_dir(root / "catalog" / "scenes"),
        manifest=manifest,
    )


def labware_to_spec(record: dict[str, Any], catalog: Catalog | None = None) -> LabwareSpec:
    """Map a catalog labware record onto the runtime ``LabwareSpec``."""
    cat = catalog or load_catalog()
    size = record["size_mm"]
    rgba = record.get("optics", {}).get("typical_color_rgba", [0.8, 0.8, 0.8, 1.0])
    mesh_rel = record.get("assets", {}).get("proxy_mesh")
    mesh = str(cat.resolve_asset(mesh_rel)) if mesh_rel else None
    shape = "cylinder" if record["category"] in {"tube", "petri"} else "box"
    mass = float(record.get("mass_g", {}).get("empty_min", 50)) / 1000.0
    graspable = bool(record.get("grasp", {}).get("graspable", True))
    return LabwareSpec(
        key=record["id"],
        label=record["name"],
        shape=shape,
        size=(size["x"] / 1000.0, size["y"] / 1000.0, size["z"] / 1000.0),
        color=tuple(float(c) for c in rgba),  # type: ignore[arg-type]
        mass=mass,
        graspable=graspable,
        mesh=mesh,
    )


def specs_for_ids(ids: list[str], catalog: Catalog | None = None) -> dict[str, LabwareSpec]:
    cat = catalog or load_catalog()
    return {i: labware_to_spec(cat.labware[i], cat) for i in ids}
