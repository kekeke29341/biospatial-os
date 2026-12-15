"""Model-cloud sampling tests (biospatial-labware-mesh proxies)."""

import pytest

pytest.importorskip("pybullet")

import numpy as np

from biospatial_os.config import LABWARE
from biospatial_os.sim.labware import sample_model_points


def test_box_model_points_lie_on_box_surface():
    spec = LABWARE["well_plate"]
    pts = sample_model_points(spec, n=400)
    hx, hy, hz = np.asarray(spec.size) / 2.0
    # every point sits inside the box...
    assert (np.abs(pts[:, 0]) <= hx + 1e-9).all()
    assert (np.abs(pts[:, 1]) <= hy + 1e-9).all()
    assert (np.abs(pts[:, 2]) <= hz + 1e-9).all()
    # ...and on one of its faces
    on_face = (np.isclose(np.abs(pts[:, 0]), hx) |
               np.isclose(np.abs(pts[:, 1]), hy) |
               np.isclose(np.abs(pts[:, 2]), hz))
    assert on_face.all()


def test_cylinder_model_points_lie_on_cylinder_surface():
    spec = LABWARE["centrifuge"]
    pts = sample_model_points(spec, n=400)
    r = spec.size[0] / 2.0
    hz = spec.size[2] / 2.0
    rad = np.linalg.norm(pts[:, :2], axis=1)
    assert (np.abs(pts[:, 2]) <= hz + 1e-9).all()
    assert (rad <= r + 1e-9).all()
    on_surface = np.isclose(rad, r) | np.isclose(np.abs(pts[:, 2]), hz)
    assert on_surface.all()
    # both the side wall and the end caps are represented
    assert np.isclose(rad, r).sum() > 100
    assert np.isclose(np.abs(pts[:, 2]), hz).sum() > 20
