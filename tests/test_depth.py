"""BioDepth-Core baseline tests: depth linearisation, noise model, hole-fill."""
import numpy as np

from biospatial_os.perception.depth import (
    BaselineDepthCompleter,
    buffer_to_linear,
    inject_transparency_noise,
    linear_to_buffer,
)

NEAR, FAR = 0.05, 3.0


def test_buffer_linear_roundtrip():
    buf = np.linspace(0.0, 1.0, 11)
    lin = buffer_to_linear(buf, NEAR, FAR)
    # linear depth is bounded by the near/far planes and monotonically increasing
    assert lin.min() >= NEAR - 1e-9
    assert np.all(np.diff(lin) > 0)
    back = linear_to_buffer(lin, NEAR, FAR)
    assert np.allclose(back, buf, atol=1e-9)


def test_inject_noise_only_touches_mask():
    rng = np.random.default_rng(0)
    depth = np.full((8, 8), 0.5, dtype=float)
    mask = np.zeros((8, 8), dtype=bool)
    mask[2:5, 2:5] = True

    out = inject_transparency_noise(depth, mask, NEAR, FAR, std=0.01,
                                    dropout=0.0, rng=rng)
    # pixels outside the mask are untouched
    assert np.array_equal(out[~mask], depth[~mask])
    # the input buffer is not mutated in place
    assert np.array_equal(depth, np.full((8, 8), 0.5))
    # masked pixels moved (noise std > 0)
    assert not np.allclose(out[mask], depth[mask])


def test_inject_noise_dropout_sets_far_plane():
    rng = np.random.default_rng(1)
    depth = np.full((6, 6), 0.5, dtype=float)
    mask = np.ones((6, 6), dtype=bool)
    out = inject_transparency_noise(depth, mask, NEAR, FAR, std=0.0,
                                    dropout=1.0, rng=rng)  # drop everything
    assert np.allclose(out, 1.0)


def test_baseline_completer_fills_interior_hole():
    depth = np.full((7, 7), 0.5, dtype=float)
    depth[3, 3] = 1.0  # a single dropout inside the ROI
    roi = np.ones((7, 7), dtype=bool)

    filled = BaselineDepthCompleter().complete(depth, roi)
    # the hole is restored from its valid neighbours (~0.5), not left at far plane
    assert filled[3, 3] < 0.99
    assert np.isclose(filled[3, 3], 0.5, atol=1e-6)


def test_baseline_completer_noop_without_holes():
    depth = np.full((5, 5), 0.4, dtype=float)
    roi = np.ones((5, 5), dtype=bool)
    filled = BaselineDepthCompleter().complete(depth, roi)
    assert np.array_equal(filled, depth)
