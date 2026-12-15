"""Behavior-cloning benchmark: linear vs MLP student on a 2-link reaching expert.

The expert is a damped-least-squares Jacobian controller that sees the target
and the joint angles.  A student observes only the state (joint angles as
sin/cos plus target xy) and is trained on expert transitions.  Both clones
are evaluated open-loop (one-step action MSE on held-out expert transitions)
and closed-loop (the student steers the arm from random initial poses to
held-out targets).

    python experiments/bench_behavior_cloning.py
"""
from __future__ import annotations

import argparse
import json
import math
import sys
import time
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from biospatial_os.learning.behavior_cloning import LinearClone, MLPClone  # noqa: E402

L1, L2 = 0.45, 0.35
MAX_STEP = 0.15
SUCCESS_RADIUS = 0.04
MAX_EPISODE_STEPS = 40


def fk(q: np.ndarray) -> np.ndarray:
    t1, t2 = q
    return np.array([L1 * math.cos(t1) + L2 * math.cos(t1 + t2),
                     L1 * math.sin(t1) + L2 * math.sin(t1 + t2)])


def jacobian(q: np.ndarray) -> np.ndarray:
    t1, t2 = q
    return np.array([
        [-L1 * math.sin(t1) - L2 * math.sin(t1 + t2), -L2 * math.sin(t1 + t2)],
        [L1 * math.cos(t1) + L2 * math.cos(t1 + t2), L2 * math.cos(t1 + t2)],
    ])


def expert_action(q: np.ndarray, target: np.ndarray, damping: float = 0.05) -> np.ndarray:
    j = jacobian(q)
    err = target - fk(q)
    delta = j.T @ np.linalg.solve(j @ j.T + damping * np.eye(2), err)
    return np.clip(delta, -MAX_STEP, MAX_STEP)


def observation(q: np.ndarray, target: np.ndarray) -> np.ndarray:
    return np.array([math.sin(q[0]), math.cos(q[0]), math.sin(q[1]), math.cos(q[1]),
                     target[0], target[1]], dtype=np.float64)


def sample_episode_start(rng: np.random.Generator) -> tuple[np.ndarray, np.ndarray]:
    """Sample a reachable target pose and an initial joint pose near it."""
    q_target = np.array([rng.uniform(-1.8, 1.8), rng.uniform(-2.0, 2.0)])
    target = fk(q_target)
    q0 = np.clip(q_target + rng.uniform(-1.0, 1.0, size=2), -2.6, 2.6)
    return target, q0


def collect_demonstrations(rng: np.random.Generator, n_episodes: int):
    states, actions = [], []
    solved = 0
    for _ in range(n_episodes):
        target, q = sample_episode_start(rng)
        for _step in range(MAX_EPISODE_STEPS):
            action = expert_action(q, target)
            states.append(observation(q, target))
            actions.append(action)
            q = np.clip(q + action, -math.pi, math.pi)
            if np.linalg.norm(fk(q) - target) <= SUCCESS_RADIUS:
                solved += 1
                break
    return np.asarray(states), np.asarray(actions), solved / n_episodes


def rollout_success(policy, rng: np.random.Generator, n_episodes: int) -> tuple[float, float, float, int]:
    """Return (success_rate, mean_steps_all, mean_steps_successful, n_success)."""
    successes = 0
    steps_total = 0
    success_steps_total = 0
    for _ in range(n_episodes):
        target, q = sample_episode_start(rng)
        for step in range(1, MAX_EPISODE_STEPS + 1):
            state = observation(q, target)[None, :]
            action = np.clip(np.asarray(policy.predict(state))[0], -MAX_STEP, MAX_STEP)
            q = np.clip(q + action, -math.pi, math.pi)
            if np.linalg.norm(fk(q) - target) <= SUCCESS_RADIUS:
                successes += 1
                steps_total += step
                success_steps_total += step
                break
        else:
            steps_total += MAX_EPISODE_STEPS
    success_rate = successes / max(n_episodes, 1)
    mean_all = steps_total / max(n_episodes, 1)
    mean_success = success_steps_total / max(successes, 1)
    return success_rate, mean_all, mean_success, successes


def run(seed: int = 0, train_episodes: int = 240, test_episodes: int = 200,
        extra_seeds: tuple[int, ...] = ()) -> dict:
    rng = np.random.default_rng(seed)
    t0 = time.perf_counter()
    states, actions, expert_rate = collect_demonstrations(rng, train_episodes)
    test_rng = np.random.default_rng(seed + 1000)
    held_states, held_actions, _ = collect_demonstrations(test_rng, 30)
    t_collect = time.perf_counter() - t0

    results = {"demonstrations": int(states.shape[0]), "expert_closed_loop_success": expert_rate}
    for name, model in (("linear", LinearClone(l2=1e-3)), ("mlp", MLPClone(seed=seed))):
        t1 = time.perf_counter()
        model.fit(states, actions)
        train_s = time.perf_counter() - t1
        pred = model.predict(held_states)
        mse = float(np.mean((pred - held_actions) ** 2))
        eval_rng = np.random.default_rng(seed + 2000)
        success, mean_steps_all, mean_steps_success, n_success = rollout_success(
            model, eval_rng, test_episodes
        )
        results[name] = {
            "action_mse": round(mse, 6),
            "action_rmse": round(math.sqrt(mse), 5),
            "closed_loop_success": round(success, 3),
            # mean_steps_all: failed episodes count as MAX_EPISODE_STEPS (40).
            "mean_steps_all_episodes": round(mean_steps_all, 1),
            "mean_steps_successful_only": round(mean_steps_success, 1),
            "successes": int(n_success),
            "episodes": int(test_episodes),
            "train_seconds": round(train_s, 2),
        }
    results["collection_seconds"] = round(t_collect, 2)
    if extra_seeds:
        all_seeds = [seed] + [s for s in extra_seeds if s != seed]
        rows = [{
            "seed": seed,
            "linear_success": results["linear"]["closed_loop_success"],
            "mlp_success": results["mlp"]["closed_loop_success"],
        }]
        for other in all_seeds[1:]:
            other_result = run(other, train_episodes, test_episodes, extra_seeds=())
            rows.append({
                "seed": other,
                "linear_success": other_result["linear"]["closed_loop_success"],
                "mlp_success": other_result["mlp"]["closed_loop_success"],
            })
        def _agg(key: str) -> dict:
            values = [row[key] for row in rows]
            return {
                "mean": round(float(np.mean(values)), 3),
                "min": round(float(np.min(values)), 3),
                "max": round(float(np.max(values)), 3),
            }
        results["seed_summary"] = {
            "seeds": all_seeds,
            "linear": _agg("linear_success"),
            "mlp": _agg("mlp_success"),
            "rows": rows,
        }
    return results


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seed", type=int, default=0)
    parser.add_argument("--train-episodes", type=int, default=240)
    parser.add_argument("--test-episodes", type=int, default=200)
    parser.add_argument("--extra-seeds", type=int, nargs="*", default=list(range(1, 10)))
    parser.add_argument("--json", default="docs/benchmarks/behavior-cloning.json")
    args = parser.parse_args(argv)
    result = run(
        seed=args.seed,
        train_episodes=args.train_episodes,
        test_episodes=args.test_episodes,
        extra_seeds=tuple(args.extra_seeds),
    )
    print(json.dumps(result, indent=2))
    if args.json:
        out = Path(args.json)
        if not out.is_absolute():
            out = ROOT / out
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
