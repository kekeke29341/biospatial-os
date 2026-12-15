"""Vision-Language-Action (VLA) benchmark: grounding, ablations, held-out pairs.

A small tabletop reaching task gives the policy a 16x16 RGB image, a 3-token
instruction (verb, colour, noun) and end-effector proprioception.  An
attention-based NumPy policy is trained by behaviour cloning on 6 of the 9
(verb, colour) instruction pairs and evaluated on the 3 held-out pairs.  In
this task only the colour token determines the target; the verb and noun
tokens are distractors (see ``biospatial_os/learning/vla.py``).

Train and test use disjoint scene splits (scene-id split over the 3,360
colour placements).  Measured quantities:
  * one-step action accuracy on training and held-out pairs
  * attention localisation: does the peak-attention patch contain the
    instructed colour?
  * closed-loop success and steps on train / held-out pairs, with Wilson 95%
    confidence intervals aggregated over multiple seeds
  * counterfactual colour swap, verb/noun token swap (colour kept),
    language-blind trained policy, language removed at test time (OOD), blank
    image (OOD), random policy, and a flatten-MLP baseline on the same data

    python experiments/bench_vla.py
"""
from __future__ import annotations

import argparse
import json
import math
import sys
import time
from dataclasses import replace
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from biospatial_os.learning.vla import (  # noqa: E402
    ACTION_DELTAS,
    ACTION_STEP,
    ALL_PAIRS,
    COLOR_NAMES,
    HELD_OUT_PAIRS,
    IMAGE_SIZE,
    INSTRUCTION_LENGTH,
    MAX_STEPS,
    N_ACTIONS,
    NOUNS,
    VERBS,
    SUCCESS_RADIUS,
    TOKEN_TO_ID,
    TOKENS,
    TRAIN_PAIRS,
    Demonstration,
    VLAPolicy,
    collect_demonstrations,
    enumerate_scenes,
    expert_action,
    position_to_patch_index,
    render_scene,
    sample_instruction_tokens,
    sample_scene,
)

BLANK_IMAGE = np.full((IMAGE_SIZE, IMAGE_SIZE, 3), (0.05, 0.05, 0.07), dtype=np.float32)


def _split_scenes(seed: int, train_episodes: int, eval_episodes: int) -> tuple[list[dict], list[dict]]:
    """Disjoint train/test scene split over the 3,360 possible placements."""
    scenes = enumerate_scenes()
    n_train = min(max(int(train_episodes), 1), len(scenes) - 1)
    n_test = min(max(int(eval_episodes), 1), len(scenes) - n_train)
    order = np.random.default_rng(seed + 50_000).permutation(len(scenes))
    train_scenes = [scenes[int(i)] for i in order[:n_train]]
    test_scenes = [scenes[int(i)] for i in order[n_train : n_train + n_test]]
    return train_scenes, test_scenes


def _rollout(
    policy,
    *,
    episodes: int,
    seed: int,
    pairs=TRAIN_PAIRS,
    scenes: list[dict] | None = None,
    mask_instruction: bool = False,
    swap_non_colour: bool = False,
    blank_image: bool = False,
    swap_colour: bool = False,
) -> dict:
    rng = np.random.default_rng(seed)
    successes = 0
    steps_total = 0
    for _ in range(episodes):
        positions = sample_scene(rng, scenes)
        instruction, colour = sample_instruction_tokens(rng, pairs=pairs)
        if swap_colour:
            index = COLOR_NAMES.index(colour)
            colour = COLOR_NAMES[(index + 1) % len(COLOR_NAMES)]
            instruction = instruction.copy()
            instruction[1] = TOKEN_TO_ID[colour]
        if swap_non_colour:
            instruction = instruction.copy()
            verb = TOKENS[int(instruction[0])]
            noun = TOKENS[int(instruction[2])]
            instruction[0] = TOKEN_TO_ID[VERBS[(VERBS.index(verb) + 1) % len(VERBS)]]
            instruction[2] = TOKEN_TO_ID[NOUNS[(NOUNS.index(noun) + 1) % len(NOUNS)]]
        if mask_instruction:
            instruction = np.zeros(INSTRUCTION_LENGTH, dtype=np.int64)
        target = positions[colour]
        ee = np.array([rng.uniform(-0.8, 0.8), rng.uniform(-0.8, 0.8)], dtype=np.float64)
        for step in range(1, MAX_STEPS + 1):
            if float(np.linalg.norm(ee - np.asarray(target))) <= SUCCESS_RADIUS:
                successes += 1
                steps_total += step - 1
                break
            image = BLANK_IMAGE if blank_image else render_scene(positions, ee)
            action = policy.act(image, instruction, ee)
            ee = np.clip(ee + ACTION_STEP * ACTION_DELTAS[action], -1.0, 1.0)
        else:
            if float(np.linalg.norm(ee - np.asarray(target))) <= SUCCESS_RADIUS:
                successes += 1
            steps_total += MAX_STEPS
    return {
        "success_rate": round(successes / max(episodes, 1), 3),
        "successes": successes,
        "episodes": episodes,
        "mean_steps": round(steps_total / max(episodes, 1), 1),
    }


def _one_step_metrics(
    policy,
    demo: Demonstration,
    *,
    mask_instruction: bool = False,
    blank_image: bool = False,
) -> dict:
    images = np.broadcast_to(BLANK_IMAGE, demo.images.shape).copy() if blank_image else demo.images
    tokens = np.zeros_like(demo.tokens) if mask_instruction else demo.tokens
    logits, attention = policy.predict(images, tokens, demo.proprio)
    predicted = logits.argmax(axis=1)
    correct = predicted == demo.actions
    pair_set = set(HELD_OUT_PAIRS)
    held_mask = np.array(
        [
            (TOKENS[int(verb_id)], TOKENS[int(colour_id)]) in pair_set
            for verb_id, colour_id in zip(demo.tokens[:, 0], demo.tokens[:, 1])
        ],
        dtype=bool,
    )
    assert demo.targets is not None
    target_patches = np.array(
        [position_to_patch_index(target) for target in demo.targets], dtype=np.int64
    )
    localized = attention.argmax(axis=1) == target_patches
    by_colour = {}
    for colour in COLOR_NAMES:
        mask = demo.tokens[:, 1] == TOKEN_TO_ID[colour]
        if np.any(mask):
            by_colour[colour] = round(float(localized[mask].mean()), 3)
    return {
        "accuracy_all": round(float(correct.mean()), 3),
        "accuracy_train_pairs": round(float(correct[~held_mask].mean()), 3),
        "accuracy_held_out_pairs": round(float(correct[held_mask].mean()), 3),
        "attention_localization_accuracy": round(float(localized.mean()), 3),
        "attention_localization_by_colour": by_colour,
    }


def _counterfactual_actions(policy, *, states: int, seed: int) -> dict:
    """Action agreement with the expert for a swapped colour token.

    Only states where the expert action for the original colour differs from
    the expert action for the swapped colour are counted.
    """
    rng = np.random.default_rng(seed)
    informative = 0
    matched = 0
    for _ in range(states):
        positions = sample_scene(rng)
        instruction, colour = sample_instruction_tokens(rng, pairs=ALL_PAIRS)
        ee = np.array([rng.uniform(-0.8, 0.8), rng.uniform(-0.8, 0.8)], dtype=np.float64)
        original_action = expert_action(ee, positions[colour])
        index = COLOR_NAMES.index(colour)
        swapped_colour = COLOR_NAMES[(index + 1) % len(COLOR_NAMES)]
        swapped_instruction = instruction.copy()
        swapped_instruction[1] = TOKEN_TO_ID[swapped_colour]
        swapped_action = expert_action(ee, positions[swapped_colour])
        if swapped_action == original_action:
            continue
        informative += 1
        prediction = policy.act(render_scene(positions, ee), swapped_instruction, ee)
        if prediction == swapped_action:
            matched += 1
    return {
        "informative_states": informative,
        "action_match_rate": round(matched / max(informative, 1), 3),
    }


def _blind_demo(demo: Demonstration) -> Demonstration:
    return replace(demo, tokens=np.zeros_like(demo.tokens))


def wilson_ci(successes: int, n: int, z: float = 1.959963984540054) -> list[float]:
    """Wilson score 95% confidence interval for a binomial proportion."""
    if n <= 0:
        return [0.0, 0.0]
    p = successes / n
    denom = 1.0 + z * z / n
    centre = (p + z * z / (2.0 * n)) / denom
    half = z * math.sqrt(p * (1.0 - p) / n + z * z / (4.0 * n * n)) / denom
    return [round(max(0.0, centre - half), 4), round(min(1.0, centre + half), 4)]


class _FlattenMLP:
    """Baseline: flatten the image + token one-hot + proprioception -> MLP."""

    def __init__(self, *, hidden: int = 64, epochs: int = 30, batch_size: int = 64,
                 learning_rate: float = 1e-3, weight_decay: float = 1e-4, seed: int = 0) -> None:
        self.hidden = hidden
        self.epochs = epochs
        self.batch_size = batch_size
        self.learning_rate = learning_rate
        self.weight_decay = weight_decay
        self.seed = seed
        self.params: dict[str, np.ndarray] = {}

    @staticmethod
    def _features(images, tokens, proprio):
        batch = images.shape[0]
        flat = images.reshape(batch, -1).astype(np.float64)
        onehot = np.zeros((batch, INSTRUCTION_LENGTH * len(TOKENS)), dtype=np.float64)
        for pos in range(INSTRUCTION_LENGTH):
            onehot[np.arange(batch), pos * len(TOKENS) + tokens[:, pos]] = 1.0
        return np.concatenate([flat, onehot, np.asarray(proprio, dtype=np.float64)], axis=1)

    def fit(self, demo: Demonstration) -> "_FlattenMLP":
        rng = np.random.default_rng(self.seed)
        x = self._features(demo.images, demo.tokens, demo.proprio)
        n, d = x.shape
        lim1 = np.sqrt(6.0 / (d + self.hidden))
        lim2 = np.sqrt(6.0 / (self.hidden + N_ACTIONS))
        params = {
            "W1": rng.uniform(-lim1, lim1, size=(d, self.hidden)),
            "b1": np.zeros(self.hidden),
            "W2": rng.uniform(-lim2, lim2, size=(self.hidden, N_ACTIONS)),
            "b2": np.zeros(N_ACTIONS),
        }
        m = {k: np.zeros_like(v) for k, v in params.items()}
        v = {k: np.zeros_like(v) for k, v in params.items()}
        step = 0
        beta1, beta2, eps = 0.9, 0.999, 1e-8
        for _ in range(self.epochs):
            order = rng.permutation(n)
            for start in range(0, n, self.batch_size):
                idx = order[start : start + self.batch_size]
                xb = x[idx]
                yb = demo.actions[idx]
                h_pre = xb @ params["W1"] + params["b1"]
                h = np.maximum(h_pre, 0.0)
                logits = h @ params["W2"] + params["b2"]
                shifted = logits - logits.max(axis=1, keepdims=True)
                probs = np.exp(shifted)
                probs /= probs.sum(axis=1, keepdims=True)
                dl = probs.copy()
                dl[np.arange(len(idx)), yb] -= 1.0
                dl /= len(idx)
                grads = {
                    "W2": h.T @ dl + self.weight_decay * params["W2"],
                    "b2": dl.sum(axis=0),
                }
                dh = (dl @ params["W2"].T) * (h_pre > 0.0)
                grads["W1"] = xb.T @ dh + self.weight_decay * params["W1"]
                grads["b1"] = dh.sum(axis=0)
                step += 1
                for key in params:
                    m[key] = beta1 * m[key] + (1.0 - beta1) * grads[key]
                    v[key] = beta2 * v[key] + (1.0 - beta2) * grads[key] ** 2
                    mh = m[key] / (1.0 - beta1**step)
                    vh = v[key] / (1.0 - beta2**step)
                    params[key] -= self.learning_rate * mh / (np.sqrt(vh) + eps)
        self.params = params
        return self

    def predict(self, images, tokens, proprio):
        x = self._features(images, tokens, proprio)
        h = np.maximum(x @ self.params["W1"] + self.params["b1"], 0.0)
        return h @ self.params["W2"] + self.params["b2"]

    def act(self, image, tokens, proprio) -> int:
        logits = self.predict(
            image[None, ...].astype(np.float32),
            tokens[None, :].astype(np.int64),
            proprio[None, :].astype(np.float32),
        )
        return int(np.argmax(logits[0]))


def run(
    seed: int = 0,
    train_episodes: int = 800,
    eval_episodes: int = 100,
    epochs: int = 30,
    extra_seeds: tuple[int, ...] = (1, 2, 3, 4, 5, 6, 7, 8, 9),
) -> dict:
    t0 = time.perf_counter()
    scenes = enumerate_scenes()
    train_scenes, test_scenes = _split_scenes(seed, train_episodes, max(eval_episodes * 2, 100))
    assert not (
        {tuple(sorted(s.items())) for s in train_scenes}
        & {tuple(sorted(s.items())) for s in test_scenes}
    )
    train_demo = collect_demonstrations(train_episodes, seed=seed, scenes=train_scenes)
    collect_seconds = time.perf_counter() - t0
    test_demo = collect_demonstrations(
        eval_episodes, seed=seed + 1000, pairs=ALL_PAIRS, scenes=test_scenes
    )

    t1 = time.perf_counter()
    policy = VLAPolicy(epochs=epochs, seed=seed).fit(train_demo)
    train_seconds = time.perf_counter() - t1

    one_step = _one_step_metrics(policy, test_demo)
    eval_seed = seed * 100_000
    closed_loop = {
        "train_pairs": _rollout(
            policy, episodes=eval_episodes, seed=eval_seed + 2000,
            pairs=TRAIN_PAIRS, scenes=test_scenes,
        ),
        "held_out_pairs": _rollout(
            policy, episodes=eval_episodes, seed=eval_seed + 2001,
            pairs=HELD_OUT_PAIRS, scenes=test_scenes,
        ),
        "counterfactual_colour_swap": _rollout(
            policy, episodes=eval_episodes, seed=eval_seed + 2002, pairs=ALL_PAIRS,
            scenes=test_scenes, swap_colour=True,
        ),
        "non_colour_tokens_swapped": _rollout(
            policy, episodes=eval_episodes, seed=eval_seed + 2003, pairs=HELD_OUT_PAIRS,
            scenes=test_scenes, swap_non_colour=True,
        ),
    }
    counterfactual_actions = _counterfactual_actions(policy, states=eval_episodes * 10, seed=seed + 3000)

    t2 = time.perf_counter()
    blind_policy = VLAPolicy(epochs=epochs, seed=seed).fit(_blind_demo(train_demo))
    blind_seconds = time.perf_counter() - t2
    blind_one_step = _one_step_metrics(blind_policy, test_demo, mask_instruction=True)
    ablations = {
        "language_blind_trained": {
            "train_pairs": _rollout(
                blind_policy, episodes=eval_episodes, seed=eval_seed + 2000,
                pairs=TRAIN_PAIRS, scenes=test_scenes, mask_instruction=True,
            ),
            "held_out_pairs": _rollout(
                blind_policy, episodes=eval_episodes, seed=eval_seed + 2001,
                pairs=HELD_OUT_PAIRS, scenes=test_scenes, mask_instruction=True,
            ),
            "one_step": blind_one_step,
            "train_seconds": round(blind_seconds, 2),
        },
        "language_removed_at_test_ood": {
            "note": "OOD: the policy was trained with language and receives zero tokens only at test time",
            "held_out_pairs": _rollout(
                policy, episodes=eval_episodes, seed=eval_seed + 2001,
                pairs=HELD_OUT_PAIRS, scenes=test_scenes, mask_instruction=True,
            ),
            "one_step": _one_step_metrics(policy, test_demo, mask_instruction=True),
        },
        "blank_image_ood": {
            "note": "OOD: the policy was trained on rendered scenes and receives a blank image at test time",
            "held_out_pairs": _rollout(
                policy, episodes=eval_episodes, seed=eval_seed + 2001,
                pairs=HELD_OUT_PAIRS, scenes=test_scenes, blank_image=True,
            ),
            "one_step": _one_step_metrics(policy, test_demo, blank_image=True),
        },
        "random_policy": {
            "held_out_pairs": _random_rollout(
                eval_episodes, eval_seed + 2001, HELD_OUT_PAIRS, scenes=test_scenes
            ),
        },
    }

    t3 = time.perf_counter()
    mlp = _FlattenMLP(epochs=epochs, seed=seed).fit(train_demo)
    mlp_seconds = time.perf_counter() - t3
    mlp_logits = mlp.predict(test_demo.images, test_demo.tokens, test_demo.proprio)
    baselines = {
        "flatten_mlp": {
            "description": "flattened 16x16x3 image + token one-hot + proprioception -> 64 ReLU -> 4 logits, same training data/epochs",
            "one_step_accuracy_all": round(
                float((mlp_logits.argmax(axis=1) == test_demo.actions).mean()), 3
            ),
            "train_pairs": _rollout(
                mlp, episodes=eval_episodes, seed=eval_seed + 2000,
                pairs=TRAIN_PAIRS, scenes=test_scenes,
            ),
            "held_out_pairs": _rollout(
                mlp, episodes=eval_episodes, seed=eval_seed + 2001,
                pairs=HELD_OUT_PAIRS, scenes=test_scenes,
            ),
            "train_seconds": round(mlp_seconds, 2),
        }
    }

    all_seeds = [int(seed)] + [int(s) for s in extra_seeds if int(s) != int(seed)]
    seed_rows = []
    for current_seed in all_seeds:
        if current_seed == seed:
            curve = {
                "train_pairs": closed_loop["train_pairs"],
                "held_out_pairs": closed_loop["held_out_pairs"],
                "language_blind_held_out_pairs": ablations["language_blind_trained"]["held_out_pairs"],
            }
        else:
            run_train_scenes, run_test_scenes = _split_scenes(
                current_seed, train_episodes, max(eval_episodes * 2, 100)
            )
            run_train = collect_demonstrations(
                train_episodes, seed=current_seed, scenes=run_train_scenes
            )
            run_policy = VLAPolicy(epochs=epochs, seed=current_seed).fit(run_train)
            run_blind = VLAPolicy(epochs=epochs, seed=current_seed).fit(_blind_demo(run_train))
            run_eval_seed = current_seed * 100_000
            curve = {
                "train_pairs": _rollout(
                    run_policy, episodes=eval_episodes, seed=run_eval_seed + 2000,
                    pairs=TRAIN_PAIRS, scenes=run_test_scenes,
                ),
                "held_out_pairs": _rollout(
                    run_policy, episodes=eval_episodes, seed=run_eval_seed + 2001,
                    pairs=HELD_OUT_PAIRS, scenes=run_test_scenes,
                ),
                "language_blind_held_out_pairs": _rollout(
                    run_blind, episodes=eval_episodes, seed=run_eval_seed + 2001,
                    pairs=HELD_OUT_PAIRS, scenes=run_test_scenes, mask_instruction=True,
                ),
            }
        seed_rows.append({"seed": current_seed, **curve})

    def _aggregate(key: str) -> dict:
        rows = [row[key] for row in seed_rows]
        successes = sum(row["successes"] for row in rows)
        episodes_total = sum(row["episodes"] for row in rows)
        rates = [row["success_rate"] for row in rows]
        return {
            "seeds": len(rows),
            "episodes": episodes_total,
            "successes": successes,
            "mean_success_rate": round(float(np.mean(rates)), 4),
            "min_success_rate": round(float(np.min(rates)), 3),
            "max_success_rate": round(float(np.max(rates)), 3),
            "wilson_95ci": wilson_ci(successes, episodes_total),
        }

    return {
        "config": {
            "seed": seed,
            "train_episodes": train_episodes,
            "eval_episodes": eval_episodes,
            "epochs": epochs,
            "extra_seeds": list(extra_seeds),
            "scene_split": {
                "total_scenes": len(scenes),
                "train_scenes": len(train_scenes),
                "test_scenes": len(test_scenes),
                "disjoint": True,
            },
            "policy": {
                "image_size": policy.image_size,
                "patch_size": policy.patch_size,
                "patch_dim": policy.patch_dim,
                "embed_dim": policy.embed_dim,
                "hidden_dim": policy.hidden_dim,
                "learning_rate": policy.learning_rate,
                "weight_decay": policy.weight_decay,
                "batch_size": policy.batch_size,
            },
            "train_pairs": [list(pair) for pair in TRAIN_PAIRS],
            "held_out_pairs": [list(pair) for pair in HELD_OUT_PAIRS],
            "task_note": "target is determined only by the colour token; verb and noun are distractors",
        },
        "demonstrations": len(train_demo),
        "test_transitions": len(test_demo),
        "train_seconds": round(train_seconds, 2),
        "collection_seconds": round(collect_seconds, 2),
        "one_step": one_step,
        "closed_loop": closed_loop,
        "counterfactual_actions": counterfactual_actions,
        "ablations": ablations,
        "baselines": baselines,
        "seed_summary": {
            "train_pairs": _aggregate("train_pairs"),
            "held_out_pairs": _aggregate("held_out_pairs"),
            "language_blind_held_out_pairs": _aggregate("language_blind_held_out_pairs"),
        },
        "seed_robustness": seed_rows,
    }


def _random_rollout(episodes: int, seed: int, pairs, *, scenes=None) -> dict:
    rng = np.random.default_rng(seed)
    successes = 0
    steps_total = 0
    for _ in range(episodes):
        positions = sample_scene(rng, scenes)
        _, colour = sample_instruction_tokens(rng, pairs=pairs)
        target = positions[colour]
        ee = np.array([rng.uniform(-0.8, 0.8), rng.uniform(-0.8, 0.8)], dtype=np.float64)
        for step in range(1, MAX_STEPS + 1):
            if float(np.linalg.norm(ee - np.asarray(target))) <= SUCCESS_RADIUS:
                successes += 1
                steps_total += step - 1
                break
            action = int(rng.integers(N_ACTIONS))
            ee = np.clip(ee + ACTION_STEP * ACTION_DELTAS[action], -1.0, 1.0)
        else:
            if float(np.linalg.norm(ee - np.asarray(target))) <= SUCCESS_RADIUS:
                successes += 1
            steps_total += MAX_STEPS
    return {
        "success_rate": round(successes / max(episodes, 1), 3),
        "successes": successes,
        "episodes": episodes,
        "mean_steps": round(steps_total / max(episodes, 1), 1),
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seed", type=int, default=0)
    parser.add_argument("--train-episodes", type=int, default=800)
    parser.add_argument("--eval-episodes", type=int, default=100)
    parser.add_argument("--epochs", type=int, default=30)
    parser.add_argument("--extra-seeds", type=int, nargs="*", default=[1, 2, 3, 4, 5, 6, 7, 8, 9])
    parser.add_argument("--json", default="docs/benchmarks/vla-policy.json")
    args = parser.parse_args(argv)
    result = run(
        seed=args.seed,
        train_episodes=args.train_episodes,
        eval_episodes=args.eval_episodes,
        epochs=args.epochs,
        extra_seeds=tuple(args.extra_seeds),
    )
    print(json.dumps(result, indent=2, ensure_ascii=False))
    if args.json:
        out = Path(args.json)
        if not out.is_absolute():
            out = ROOT / out
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(result, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
