"""biospatial-labware catalog loader + asset presence."""
from __future__ import annotations

from pathlib import Path

from biospatial_os.labware_dataset import labware_to_spec, load_catalog


def test_catalog_loads_and_has_v0_counts():
    cat = load_catalog()
    # Version is bumped by scripts/sync_equipment_registry.py; only require one.
    assert isinstance(cat.manifest.get("version"), str) and cat.manifest["version"]
    assert len(cat.labware) >= 10
    assert len(cat.instruments) >= 2
    assert len(cat.scenes) >= 1
    assert "univ_wetlab_centrifuge_loop_v0" in cat.scenes


def test_proxy_meshes_exist():
    cat = load_catalog()
    missing = []
    for rec in cat.labware.values():
        path = cat.resolve_asset(rec["assets"]["proxy_mesh"])
        if not path.exists():
            missing.append(str(path))
    assert not missing, missing


def test_labware_to_spec_sbs_plate():
    cat = load_catalog()
    spec = labware_to_spec(cat.labware["ansi_sbs_96_shallow"], cat)
    assert abs(spec.size[0] - 0.12776) < 1e-6
    assert abs(spec.size[1] - 0.08548) < 1e-6
    assert spec.mesh and Path(spec.mesh).exists()
    assert spec.graspable


def test_centrifuge_instrument_has_iiv_hook():
    cat = load_catalog()
    inst = cat.instruments["centrifuge_benchtop_4bucket"]
    assert inst["adjudication"]["mode"] == "rotor_imbalance"
    assert inst["load_interfaces"][0]["max_imbalance_g"] == 30.0
