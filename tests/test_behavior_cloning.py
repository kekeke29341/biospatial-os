import numpy as np
import pytest

from biospatial_os.learning.behavior_cloning import LinearClone, MLPClone


def test_linear_clone_fits_linear_map_and_roundtrips(tmp_path):
    rng = np.random.default_rng(0)
    x = rng.normal(size=(200, 3))
    y = x @ np.array([[1.0, -2.0], [0.5, 0.0], [-1.0, 3.0]]) + np.array([0.2, -0.4])
    model = LinearClone(l2=1e-8).fit(x, y)
    np.testing.assert_allclose(model.predict(x), y, atol=1e-4)
    path = tmp_path / "linear.json"
    model.save(path)
    loaded = LinearClone.load(path)
    np.testing.assert_allclose(loaded.predict(x), model.predict(x))
    with pytest.raises(ValueError):
        LinearClone.from_dict({"type": "other"})


def test_mlp_clone_learns_nonlinear_function_and_roundtrips(tmp_path):
    rng = np.random.default_rng(0)
    x = rng.uniform(-2.0, 2.0, size=(400, 3))
    y = np.column_stack([np.sin(x[:, 0]) + x[:, 1] * x[:, 2], np.cos(x[:, 0] * x[:, 1])])
    clone = MLPClone(epochs=180, seed=0).fit(x, y)
    pred = clone.predict(x)
    rmse = float(np.sqrt(np.mean((pred - y) ** 2)))
    assert rmse < 0.15
    path = tmp_path / "mlp.json"
    clone.save(path)
    loaded = MLPClone.load(path)
    np.testing.assert_allclose(loaded.predict(x), pred, atol=1e-12)
    with pytest.raises(ValueError):
        MLPClone.from_dict({"type": "linear_clone"})


def test_mlp_clone_is_deterministic_and_validates_input():
    rng = np.random.default_rng(1)
    x = rng.normal(size=(50, 2))
    y = x**2
    a = MLPClone(epochs=10, seed=5).fit(x, y)
    b = MLPClone(epochs=10, seed=5).fit(x, y)
    np.testing.assert_allclose(a.predict(x), b.predict(x))
    with pytest.raises(ValueError):
        MLPClone().fit(x[:1], y[:1])
    with pytest.raises(ValueError):
        MLPClone().fit(x, y[:10])
    with pytest.raises(RuntimeError):
        MLPClone().predict(x)
    with pytest.raises(RuntimeError):
        LinearClone().predict(x)


def test_behavior_cloning_benchmark_mlp_beats_linear():
    from experiments.bench_behavior_cloning import run

    result = run(seed=0, train_episodes=80, test_episodes=40)
    assert result["expert_closed_loop_success"] >= 0.9
    assert result["mlp"]["closed_loop_success"] > result["linear"]["closed_loop_success"] + 0.2
    assert result["mlp"]["action_mse"] < result["linear"]["action_mse"]
