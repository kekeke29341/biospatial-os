#!/usr/bin/env python3
"""Validate catalog records against JSON Schema + asset presence."""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _load_schema(name: str) -> dict:
    return json.loads((ROOT / "schema" / name).read_text(encoding="utf-8"))


def _check_required(obj: dict, required: list[str], where: str, errors: list[str]) -> None:
    for key in required:
        if key not in obj:
            errors.append(f"{where}: missing required field '{key}'")


def validate() -> list[str]:
    errors: list[str] = []
    schemas = {
        "labware": _load_schema("labware.schema.json"),
        "instruments": _load_schema("instrument.schema.json"),
        "scenes": _load_schema("scene.schema.json"),
    }
    for kind, schema in schemas.items():
        folder = ROOT / "catalog" / ("labware" if kind == "labware" else kind)
        # map instruments/scenes folder names
        if kind == "instruments":
            folder = ROOT / "catalog" / "instruments"
        elif kind == "scenes":
            folder = ROOT / "catalog" / "scenes"
        required = schema.get("required", [])
        for fp in sorted(folder.glob("*.json")):
            data = json.loads(fp.read_text(encoding="utf-8"))
            _check_required(data, required, str(fp.relative_to(ROOT)), errors)
            # enum checks for known fields
            props = schema.get("properties", {})
            for field, meta in props.items():
                if field in data and "enum" in meta and data[field] not in meta["enum"]:
                    errors.append(f"{fp.name}: {field}={data[field]!r} not in {meta['enum']}")
            # assets exist
            assets = data.get("assets", {})
            for key, rel in assets.items():
                if not isinstance(rel, str) or rel.startswith("http"):
                    continue
                # mujoco xml may live outside dataset (repo assets/)
                path = ROOT / rel
                alt = ROOT.parents[1] / rel  # repo root relative
                if not path.exists() and not alt.exists():
                    # allow missing optional non-proxy
                    if key == "proxy_mesh":
                        errors.append(f"{fp.name}: missing proxy mesh {rel}")
    # manifest consistency
    man_path = ROOT / "manifest.json"
    if not man_path.exists():
        errors.append("manifest.json missing - run build_catalog.py")
    else:
        man = json.loads(man_path.read_text(encoding="utf-8"))
        for section, folder in (
            ("labware_ids", ROOT / "catalog" / "labware"),
            ("instrument_ids", ROOT / "catalog" / "instruments"),
            ("scene_ids", ROOT / "catalog" / "scenes"),
        ):
            ids = {p.stem for p in folder.glob("*.json")}
            listed = set(man.get(section, []))
            if ids != listed:
                errors.append(f"manifest {section} mismatch: {sorted(ids ^ listed)}")
    return errors


def main() -> int:
    errs = validate()
    if errs:
        print("INVALID")
        for e in errs:
            print(" -", e)
        return 1
    print("OK - catalog validates")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
