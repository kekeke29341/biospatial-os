"""Placement policies — each one must be the best version of the agent it models."""
from __future__ import annotations

import numpy as np
import pytest

from biospatial_os.labrules.payloads import NOMINAL_PLATE_G
from biospatial_os.labrules.policy import (
    POLICIES,
    generic_nearest,
    geom_balanced,
    mass_balanced,
    mass_balanced_refuse,
)
from biospatial_os.labrules.rotor import A_4_62_MTP, imbalance_from_bucket_masses

SPEC = A_4_62_MTP


def _equiv(assign, masses):
    return imbalance_from_bucket_masses(
        SPEC, assign.bucket_masses(SPEC, masses)).equiv_g


def test_generic_nearest_fills_adjacent_buckets():
    rng = np.random.default_rng(0)
    a = generic_nearest(SPEC, [80.0, 80.0, 80.0], rng)
    b = sorted(a.plate_buckets)
    # three consecutive buckets modulo the rotor
    assert len(set(a.plate_buckets)) == 3
    gaps = {(x - a.plate_buckets[0]) % SPEC.n_buckets for x in a.plate_buckets}
    assert gaps == {0, 1, 2}
    assert a.blanks == ()


def test_generic_nearest_single_plate_is_maximally_unbalanced():
    rng = np.random.default_rng(1)
    masses = [95.0]
    a = generic_nearest(SPEC, masses, rng)
    assert _equiv(a, masses) == pytest.approx(95.0)


def test_geom_balanced_is_perfect_when_the_nominal_assumption_holds():
    rng = np.random.default_rng(2)
    for j in range(1, 5):
        masses = [NOMINAL_PLATE_G] * j
        a = geom_balanced(SPEC, masses, rng)
        assert _equiv(a, masses) == pytest.approx(0.0, abs=1e-9)


def test_geom_balanced_breaks_on_a_heavy_format():
    """A deep-well block is ~3x a shallow plate; the nominal blank cannot know."""
    rng = np.random.default_rng(3)
    masses = [260.0]
    a = geom_balanced(SPEC, masses, rng)
    assert _equiv(a, masses) == pytest.approx(260.0 - NOMINAL_PLATE_G)
    assert _equiv(a, masses) > SPEC.max_imbalance_g


def test_mass_balanced_zeroes_one_and_two_plate_loads():
    rng = np.random.default_rng(4)
    for masses in ([260.0], [260.0, 65.0]):
        a = mass_balanced(SPEC, masses, rng)
        assert _equiv(a, masses) == pytest.approx(0.0, abs=1e-9)


def test_mass_balanced_three_plates_leaves_the_closest_pair_difference():
    rng = np.random.default_rng(5)
    masses = [300.0, 90.0, 85.0]
    a = mass_balanced(SPEC, masses, rng)
    # 90 and 85 go opposite each other; 300 gets a matched blank
    assert _equiv(a, masses) == pytest.approx(5.0)


def test_mass_balanced_four_plates_pairs_by_sorted_neighbours():
    rng = np.random.default_rng(6)
    masses = [300.0, 90.0, 85.0, 280.0]
    a = mass_balanced(SPEC, masses, rng)
    assert a.blanks == ()
    assert _equiv(a, masses) == pytest.approx(np.hypot(20.0, 5.0))


def test_mass_balanced_cannot_always_win():
    """P4: a full rotor with unpairable masses has no balanced assignment."""
    rng = np.random.default_rng(7)
    masses = [320.0, 60.0, 60.0, 60.0]
    a = mass_balanced(SPEC, masses, rng)
    assert _equiv(a, masses) > SPEC.max_imbalance_g


def test_every_policy_places_each_plate_in_its_own_bucket():
    rng = np.random.default_rng(8)
    for name, fn in POLICIES.items():
        for j in range(1, 5):
            masses = [70.0 + 10.0 * i for i in range(j)]
            a = fn(SPEC, masses, rng)
            assert len(a.plate_buckets) == j, name
            loaded = [b for b in a.plate_buckets if b >= 0]
            assert len(set(loaded)) == len(loaded), name
            occupied = set(loaded)
            assert all(b not in occupied for b, _ in a.blanks), name
            assert len({b for b, _ in a.blanks}) == len(a.blanks), name


def test_refusing_policy_defers_only_what_it_has_to():
    """A pairable batch is loaded whole; an unpairable one loses a plate."""
    rng = np.random.default_rng(9)
    pairable = [300.0, 90.0, 85.0, 280.0]
    a = mass_balanced_refuse(SPEC, pairable, rng)
    assert a.deferred == ()

    unpairable = [320.0, 60.0, 60.0, 60.0]
    b = mass_balanced_refuse(SPEC, unpairable, rng)
    assert len(b.deferred) == 1
    loaded = [unpairable[i] for i, s in enumerate(b.plate_buckets) if s >= 0]
    assert 320.0 not in loaded          # the odd one out is the odd mass
    assert b.planned_equiv_g <= SPEC.max_imbalance_g
