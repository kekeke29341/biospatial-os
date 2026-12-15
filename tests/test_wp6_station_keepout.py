"""Unit checks for WP6 keep-out / keep-in gating (no long benches)."""
from __future__ import annotations

from pathlib import Path

import numpy as np

from biospatial_os.sim_mujoco.station_cell import StationCell, load_station_volumes
from biospatial_os.sim_mujoco.volumes import VolumeSet


def test_catalog_volumes_populated():
    vs = load_station_volumes()
    assert len(vs.keep_out) >= 3
    assert len(vs.keep_in) >= 4
    assert "centrifuge_benchtop_4bucket" in vs.frames
    assert "prep_bench" in vs.frames


def test_invade_body_rejected_bucket_allowed():
    # Geometry-only (no MuJoCo) using catalog frames.
    vs = load_station_volumes()
    cell = StationCell(sim=None, volumes=vs, audit=__import__(
        "biospatial_os.compliance.audit", fromlist=["AuditLog"]
    ).AuditLog(None))

    # Inside centrifuge body keep-out, clear of bucket corridors and deck workspace
    body = vs.frames["centrifuge_benchtop_4bucket"].origin_m
    p_bad = body + np.array([0.09, 0.0, 0.0])  # radial, not in bucket keep-ins
    r = cell.evaluate_request(p_bad, request_id="u_bad", label="unit")
    assert r["decision"] == "reject", r

    # Bucket-0 pocket center → allow via keep-in
    p_ok = vs.frames["centrifuge_swing_bucket_0"].origin_m.copy()
    r2 = cell.evaluate_request(p_ok, request_id="u_ok", label="unit")
    assert r2["decision"] == "allow"


def test_deck_solid_rejected_workspace_allowed():
    vs = load_station_volumes()
    from biospatial_os.compliance.audit import AuditLog

    cell = StationCell(sim=None, volumes=vs, audit=AuditLog(None))
    deck = vs.frames["prep_bench"].origin_m
    r = cell.evaluate_request(deck, request_id="deck", label="unit")
    assert r["decision"] == "reject"
    work = deck + np.array([0.0, 0.0, 0.08])
    r2 = cell.evaluate_request(work, request_id="work", label="unit")
    assert r2["decision"] == "allow"
