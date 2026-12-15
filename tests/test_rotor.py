"""Rotor imbalance physics — the adjudicator has to be right before it judges."""
from __future__ import annotations

import math

import numpy as np
import pytest

from biospatial_os.labrules.rotor import (
    A_4_62_MTP,
    BucketLoad,
    bucket_direction,
    imbalance,
    imbalance_from_bucket_masses,
    seat,
)

SPEC = A_4_62_MTP


def test_bucket_directions_are_unit_and_equispaced():
    dirs = [bucket_direction(SPEC, k) for k in range(SPEC.n_buckets)]
    for d in dirs:
        assert np.linalg.norm(d) == pytest.approx(1.0)
    # opposing buckets are antiparallel
    assert np.allclose(dirs[0], -dirs[2], atol=1e-12)
    assert np.allclose(dirs[1], -dirs[3], atol=1e-12)


def test_opposed_equal_masses_cancel():
    loads = [BucketLoad(0, 90.0), BucketLoad(2, 90.0)]
    rep = imbalance(SPEC, loads)
    assert rep.equiv_g == pytest.approx(0.0, abs=1e-9)
    assert rep.within_limit and rep.valid


def test_single_load_costs_its_own_mass_in_imbalance():
    """The spec's unit is 'mass difference between opposing buckets', so a lone
    80 g plate is exactly 80 g of imbalance — nearly 3x the 30 g limit."""
    rep = imbalance(SPEC, [BucketLoad(0, 80.0)])
    assert rep.equiv_g == pytest.approx(80.0)
    assert not rep.within_limit


def test_adjacent_pair_is_root_two_worse_than_a_single():
    rep = imbalance(SPEC, [BucketLoad(0, 80.0), BucketLoad(1, 80.0)])
    assert rep.equiv_g == pytest.approx(80.0 * math.sqrt(2.0))


def test_seating_offset_converts_millimetres_into_grams():
    """The mm -> g bridge: an offset delta on a mass m costs m*delta/R grams."""
    delta_m = 0.005
    m = 200.0
    a = imbalance(SPEC, [BucketLoad(0, m), BucketLoad(2, m)],
                  apply_seating=False)
    b = imbalance(SPEC, [BucketLoad(0, m, (delta_m, 0.0)), BucketLoad(2, m)],
                  apply_seating=False)
    expected = m * delta_m / SPEC.bucket_radius_m
    assert b.equiv_g - a.equiv_g == pytest.approx(expected, rel=1e-9)
    assert expected == pytest.approx(10.0)  # 5 mm on a deep-well block == 10 g


def test_chamfer_funnels_a_near_miss_down_to_the_clearance():
    inside = 0.5 * (SPEC.seat_clearance_m + SPEC.capture_radius_m)
    landed, residual = seat(SPEC, (inside, 0.0))
    assert landed
    assert math.hypot(*residual) == pytest.approx(SPEC.seat_clearance_m)


def test_a_placement_already_inside_the_clearance_is_left_alone():
    tiny = SPEC.seat_clearance_m * 0.4
    landed, residual = seat(SPEC, (tiny, 0.0))
    assert landed
    assert residual == (tiny, 0.0)


def test_offset_beyond_capture_radius_is_perched_not_merely_offset():
    """A perched plate is invalid on its own, not by unbalancing the sum.

    The 1/3 pair below balances perfectly, so `within_limit` stays true; the
    verdict still flips because a load that never reached the bucket floor is
    a load that leaves the rotor at speed.
    """
    off = SPEC.capture_radius_m * 2.0
    rep = imbalance(SPEC, [BucketLoad(0, 80.0, (off, 0.0)),
                           BucketLoad(1, 90.0), BucketLoad(3, 90.0)])
    assert rep.unseated == (0,)
    assert rep.within_limit
    assert not rep.valid


def test_seating_caps_what_placement_error_can_cost():
    """However badly a captured plate arrives, the bucket only lets through
    `clearance` worth of moment arm."""
    m = 320.0
    sloppy = imbalance(SPEC, [BucketLoad(0, m, (SPEC.capture_radius_m, 0.0))])
    capped = m * SPEC.seat_clearance_m / SPEC.bucket_radius_m
    assert sloppy.equiv_g - m == pytest.approx(capped, rel=1e-9)


def test_force_scales_with_omega_squared():
    rep = imbalance(SPEC, [BucketLoad(0, 30.0)])
    assert rep.equiv_g == pytest.approx(30.0)
    f1 = rep.force_n(1000.0)
    f2 = rep.force_n(2000.0)
    assert f2 / f1 == pytest.approx(4.0)
    # 30 g at the limit, spun at the rotor's rated speed, is a few hundred newtons
    assert 300.0 < rep.force_n(SPEC.rated_rpm) < 800.0


def test_closed_form_matches_bucket_mass_differences():
    masses = np.array([120.0, 70.0, 95.0, 60.0])
    rep = imbalance_from_bucket_masses(SPEC, masses)
    expected = math.hypot(masses[0] - masses[2], masses[1] - masses[3])
    assert rep.equiv_g == pytest.approx(expected)


def test_budget_used_is_relative_to_the_manufacturer_limit():
    rep = imbalance(SPEC, [BucketLoad(0, 15.0)])
    assert rep.budget_used() == pytest.approx(0.5)
