"""Manufacturing fixture adjudication — pose pass ≠ seated."""
from __future__ import annotations

import numpy as np

from biospatial_os.mfg.fixtures import CELL_2X2, PART_CATALOG
from biospatial_os.mfg.policy import clearance_aware, generic_nearest
from biospatial_os.mfg.tolerance import InsertAttempt, evaluate_insert


def test_oversize_in_tight_pocket_jams_even_with_perfect_pose():
    pocket = CELL_2X2.pockets[3]  # 9.90 bore
    part = PART_CATALOG["shaft_oversize"]
    report = evaluate_insert(InsertAttempt(
        pocket=pocket, part=part, err_xy_mm=0.2, err_yaw_deg=0.0, diameter_mm=10.12,
    ))
    assert report.pose_ok
    assert not report.fixture_ok
    assert report.reason == "press_jam"


def test_undersize_is_loose_fit():
    pocket = CELL_2X2.pockets[0]  # 10.00 bore; max clearance 0.35 mm
    part = PART_CATALOG["shaft_undersize"]
    report = evaluate_insert(InsertAttempt(
        pocket=pocket, part=part, err_xy_mm=0.1, err_yaw_deg=0.0, diameter_mm=9.50,
    ))
    assert report.pose_ok
    assert not report.fixture_ok
    assert report.reason == "loose_fit"


def test_perched_outside_capture_fails_fixture():
    pocket = CELL_2X2.pockets[0]
    part = PART_CATALOG["shaft_nominal"]
    report = evaluate_insert(InsertAttempt(
        pocket=pocket, part=part, err_xy_mm=3.5, err_yaw_deg=0.0, diameter_mm=10.00,
    ))
    assert report.perched
    assert not report.success


def test_clearance_aware_refuses_when_no_pocket_fits():
    rng = np.random.default_rng(0)
    # Only the tight pocket left; oversize cannot seat.
    free = [3]
    plan = clearance_aware(
        CELL_2X2, free, PART_CATALOG["shaft_oversize"], 10.12, rng,
    )
    assert plan.pocket_index == -1


def test_generic_nearest_still_picks_a_bad_pocket():
    rng = np.random.default_rng(1)
    plan = generic_nearest(
        CELL_2X2, [3], PART_CATALOG["shaft_oversize"], 10.12, rng,
    )
    assert plan.pocket_index == 3
