"""Analytic press model — Isaac PhysX must track these labels (M1.0)."""
from __future__ import annotations

from biospatial_os.mfg.press_analytic import PressCase, outcome_code, predict


def test_jam_when_shaft_larger_than_bore():
    r = predict(PressCase(bore_mm=10.0, shaft_mm=10.15, err_xy_mm=0.2))
    assert outcome_code(r) == "jam"


def test_loose_when_clearance_too_wide():
    r = predict(PressCase(bore_mm=10.0, shaft_mm=9.50, err_xy_mm=0.2))
    assert outcome_code(r) == "loose"


def test_perched_when_offset_outside_capture():
    r = predict(PressCase(bore_mm=10.0, shaft_mm=9.90, err_xy_mm=3.5))
    assert outcome_code(r) == "perched"


def test_seated_nominal():
    r = predict(PressCase(bore_mm=10.0, shaft_mm=9.90, err_xy_mm=0.3))
    assert outcome_code(r) == "seated"
