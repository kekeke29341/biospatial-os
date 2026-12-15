"""Behavior cloning: linear and MLP policies trained by supervised regression.

The imitation-learning scripts in this package use either a fixed Jacobian
expert or a linear student.  This module adds a small, dependency-free
``MLPClone`` (two tanh hidden layers, Adam, L2) alongside a closed-form ridge
``LinearClone`` so the benefit of a nonlinear policy can be measured on the
same expert demonstrations.  Parameters are plain arrays serialised to JSON.
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np


class _Standardizer:
    def __init__(self) -> None:
        self.mean: np.ndarray | None = None
        self.std: np.ndarray | None = None

    def fit(self, x: np.ndarray) -> None:
        self.mean = x.mean(axis=0)
        std = x.std(axis=0)
        self.std = np.where(std < 1e-8, 1.0, std)

    def transform(self, x: np.ndarray) -> np.ndarray:
        return (x - self.mean) / self.std

    def inverse(self, z: np.ndarray) -> np.ndarray:
        return z * self.std + self.mean


@dataclass
class LinearClone:
    """Ridge regression from states to actions (closed form)."""

    l2: float = 1e-3
    weights: np.ndarray | None = None  # (d_in, d_out)
    bias: np.ndarray | None = None
    input_mean: np.ndarray | None = None
    input_std: np.ndarray | None = None

    def fit(self, states: np.ndarray, actions: np.ndarray) -> "LinearClone":
        x = np.asarray(states, dtype=np.float64)
        y = np.asarray(actions, dtype=np.float64)
        if x.ndim != 2 or y.ndim != 2 or x.shape[0] != y.shape[0]:
            raise ValueError("states must be (n, dx) and actions (n, dy)")
        self.input_mean = x.mean(axis=0)
        std = x.std(axis=0)
        self.input_std = np.where(std < 1e-8, 1.0, std)
        xs = (x - self.input_mean) / self.input_std
        xb = np.hstack([xs, np.ones((xs.shape[0], 1))])
        reg = self.l2 * np.eye(xb.shape[1])
        reg[-1, -1] = 0.0  # do not regularise the bias
        theta = np.linalg.solve(xb.T @ xb + reg, xb.T @ y)
        self.weights = theta[:-1]
        self.bias = theta[-1]
        return self

    def predict(self, states: np.ndarray) -> np.ndarray:
        if self.weights is None or self.input_mean is None or self.input_std is None:
            raise RuntimeError("fit() must be called before predict()")
        x = (np.asarray(states, dtype=np.float64) - self.input_mean) / self.input_std
        return x @ self.weights + self.bias

    def to_dict(self) -> dict:
        return {
            "type": "linear_clone",
            "input_mean": self.input_mean.tolist(),
            "input_std": self.input_std.tolist(),
            "weights": self.weights.tolist(),
            "bias": self.bias.tolist(),
        }

    @classmethod
    def from_dict(cls, data: dict) -> "LinearClone":
        if data.get("type") != "linear_clone":
            raise ValueError("not a linear_clone payload")
        obj = cls()
        obj.input_mean = np.asarray(data["input_mean"], dtype=np.float64)
        obj.input_std = np.asarray(data["input_std"], dtype=np.float64)
        obj.weights = np.asarray(data["weights"], dtype=np.float64)
        obj.bias = np.asarray(data["bias"], dtype=np.float64)
        return obj

    def save(self, path: str | Path) -> None:
        Path(path).write_text(json.dumps(self.to_dict(), indent=2) + "\n", encoding="utf-8")

    @classmethod
    def load(cls, path: str | Path) -> "LinearClone":
        return cls.from_dict(json.loads(Path(path).read_text(encoding="utf-8")))


@dataclass
class MLPClone:
    """Two-hidden-layer tanh MLP trained with Adam on mean squared error."""

    hidden: tuple[int, int] = (64, 64)
    epochs: int = 120
    batch_size: int = 64
    learning_rate: float = 5e-3
    weight_decay: float = 1e-4
    seed: int = 0
    _in: _Standardizer = field(default_factory=_Standardizer, repr=False)
    _out: _Standardizer = field(default_factory=_Standardizer, repr=False)
    params_: dict[str, np.ndarray] = field(default_factory=dict, repr=False)

    def _init_params(self, d_in: int, d_out: int, rng: np.random.Generator) -> dict[str, np.ndarray]:
        h1, h2 = self.hidden
        def glorot(fan_in: int, fan_out: int) -> np.ndarray:
            limit = np.sqrt(6.0 / (fan_in + fan_out))
            return rng.uniform(-limit, limit, size=(fan_in, fan_out))
        return {
            "W1": glorot(d_in, h1), "b1": np.zeros(h1),
            "W2": glorot(h1, h2), "b2": np.zeros(h2),
            "W3": glorot(h2, d_out), "b3": np.zeros(d_out),
        }

    @staticmethod
    def _forward(x: np.ndarray, p: dict[str, np.ndarray]):
        a1 = np.tanh(x @ p["W1"] + p["b1"])
        a2 = np.tanh(a1 @ p["W2"] + p["b2"])
        out = a2 @ p["W3"] + p["b3"]
        return out, (a1, a2)

    def fit(self, states: np.ndarray, actions: np.ndarray) -> "MLPClone":
        x = np.asarray(states, dtype=np.float64)
        y = np.asarray(actions, dtype=np.float64)
        if x.ndim != 2 or y.ndim != 2 or x.shape[0] != y.shape[0]:
            raise ValueError("states must be (n, dx) and actions (n, dy)")
        if x.shape[0] < 2:
            raise ValueError("at least two demonstrations are required")
        self._in.fit(x)
        self._out.fit(y)
        xs = self._in.transform(x)
        ys = self._out.transform(y)
        n = xs.shape[0]
        rng = np.random.default_rng(self.seed)
        p = self._init_params(x.shape[1], y.shape[1], rng)
        m = {k: np.zeros_like(v) for k, v in p.items()}
        v = {k: np.zeros_like(v) for k, v in p.items()}
        beta1, beta2, eps = 0.9, 0.999, 1e-8
        step = 0
        for _ in range(self.epochs):
            order = rng.permutation(n)
            for start in range(0, n, self.batch_size):
                idx = order[start : start + self.batch_size]
                xb, yb = xs[idx], ys[idx]
                out, (a1, a2) = self._forward(xb, p)
                err = out - yb
                grads = {}
                d_out = 2.0 * err / max(xb.shape[0] * yb.shape[1], 1)
                grads["W3"] = a2.T @ d_out + self.weight_decay * p["W3"]
                grads["b3"] = d_out.sum(axis=0)
                d_a2 = d_out @ p["W3"].T
                d_z2 = d_a2 * (1.0 - a2**2)
                grads["W2"] = a1.T @ d_z2 + self.weight_decay * p["W2"]
                grads["b2"] = d_z2.sum(axis=0)
                d_a1 = d_z2 @ p["W2"].T
                d_z1 = d_a1 * (1.0 - a1**2)
                grads["W1"] = xb.T @ d_z1 + self.weight_decay * p["W1"]
                grads["b1"] = d_z1.sum(axis=0)
                step += 1
                for key in p:
                    m[key] = beta1 * m[key] + (1.0 - beta1) * grads[key]
                    v[key] = beta2 * v[key] + (1.0 - beta2) * grads[key] ** 2
                    m_hat = m[key] / (1.0 - beta1**step)
                    v_hat = v[key] / (1.0 - beta2**step)
                    p[key] -= self.learning_rate * m_hat / (np.sqrt(v_hat) + eps)
        self.params_ = p
        return self

    def predict(self, states: np.ndarray) -> np.ndarray:
        if not self.params_:
            raise RuntimeError("fit() must be called before predict()")
        xs = self._in.transform(np.asarray(states, dtype=np.float64))
        out, _ = self._forward(xs, self.params_)
        return self._out.inverse(out)

    def to_dict(self) -> dict:
        return {
            "type": "mlp_clone",
            "hidden": list(self.hidden),
            "in_mean": self._in.mean.tolist(),
            "in_std": self._in.std.tolist(),
            "out_mean": self._out.mean.tolist(),
            "out_std": self._out.std.tolist(),
            "params": {k: v.tolist() for k, v in self.params_.items()},
        }

    @classmethod
    def from_dict(cls, data: dict) -> "MLPClone":
        if data.get("type") != "mlp_clone":
            raise ValueError("not an mlp_clone payload")
        obj = cls(hidden=tuple(int(h) for h in data["hidden"]))
        obj._in.mean = np.asarray(data["in_mean"], dtype=np.float64)
        obj._in.std = np.asarray(data["in_std"], dtype=np.float64)
        obj._out.mean = np.asarray(data["out_mean"], dtype=np.float64)
        obj._out.std = np.asarray(data["out_std"], dtype=np.float64)
        obj.params_ = {k: np.asarray(v, dtype=np.float64) for k, v in data["params"].items()}
        return obj

    def save(self, path: str | Path) -> None:
        Path(path).write_text(json.dumps(self.to_dict(), indent=2) + "\n", encoding="utf-8")

    @classmethod
    def load(cls, path: str | Path) -> "MLPClone":
        return cls.from_dict(json.loads(Path(path).read_text(encoding="utf-8")))
