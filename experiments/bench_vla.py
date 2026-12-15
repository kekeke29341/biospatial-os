"""Vision-Language-Action (VLA) benchmark: grounding, ablations, held-out pairs.

A small tabletop reaching task gives the policy a 16x16 RGB image, a 3-token
instruction (verb, colour, noun) and end-effector proprioception.  An
attention-based NumPy policy is trained by behaviour cloning on 6 of the 9
(verb, colour) instruction pairs and evaluated on the 3 held-out pairs.

Measured quantities:
  * one-step action accuracy on training and held-out pairs
  * attention localisation: does the peak-attention patch contain the
    instructed colour?
  * closed-loop success and steps on train / held-out pairs
  * counterfactual colour swap: same scene and start, different colour token;
    the policy must reach the newly instructed colour
  * ablations: language-blind policy trained without instruction tokens,
    full policy with the language removed at test time, full policy with the
    image replaced by a blank tabletop, and a uniform random policy

    python experiments/bench_vla.py
"""
from __future__ import annotations

import argparse
import json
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
    SUCCESS_RADIUS,
    TOKEN_TO_ID,
    TOKENS,
    TRAIN_PAIRS,
    Demonstration,
    VLAPolicy,
    collect_demonstrations,
    expert_action,
    position_to_patch_index,
    render_scene,
    sample_instruction_tokens,
    sample_scene,
)

BLANK_IMAGE = np.full((IMAGE_SIZE, IMAGE_SIZE, 3), (0.05, 0.05, 0.07), dtype=np.float32)


def _rollout(
    policy: VLAPolicy,
    *,
    episodes: int,
    seed: int,
    pairs=TRAIN_PAIRS,
    mask_instruction: bool = False,
    blank_image: bool = False,
    swap_colour: bool = False,
    random_actions: bool = False,
) -> dict:
    rng = np.random.default_rng(seed)
    successes = 0
    steps_total = 0
    for _ in range(episodes):
        positions = sample_scene(rng)
        instruction, colour = sample_instruction_tokens(rng, pairs=pairs)
        if swap_colour:
            index = COLOR_NAMES.index(colour)
            colour = COLOR_NAMES[(index + 1) % len(COLOR_NAMES)]
            instruction = instruction.copy()
            instruction[1] = TOKEN_TO_ID[colour]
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
            if random_actions:
                action = int(rng.integers(N_ACTIONS))
            else:
                action = policy.act(image, instruction, ee)
            ee = np.clip(ee + ACTION_STEP * ACTION_DELTAS[action], -1.0, 1.0)
        else:
            if float(np.linalg.norm(ee - np.asarray(target))) <= SUCCESS_RADIUS:
                successes += 1
            steps_total += MAX_STEPS
    return {
        "success_rate": round(successes / max(episodes, 1), 3),
        "mean_steps": round(steps_total / max(episodes, 1), 1),
    }


def _one_step_metrics(
    policy: VLAPolicy,
    demo: Demonstration,
    *,
    mask_instruction: bool = False,
    blank_image: bool = False,
) -> dict:
    images = np.broadcast_to(BLANK_IMAGE, demo.images.shape).copy() if blank_image else demo.images
    tokens = (
        np.zeros_like(demo.tokens) if mask_instruction else demo.tokens
    )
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
    return {
        "accuracy_all": round(float(correct.mean()), 3),
        "accuracy_train_pairs": round(float(correct[~held_mask].mean()), 3),
        "accuracy_held_out_pairs": round(float(correct[held_mask].mean()), 3),
        "attention_localization_accuracy": round(float(localized.mean()), 3),
    }


def _counterfactual_actions(policy: VLAPolicy, *, states: int, seed: int) -> dict:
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


def run(
    seed: int = 0,
    train_episodes: int = 800,
    eval_episodes: int = 100,
    epochs: int = 30,
    extra_seeds: tuple[int, ...] = (1, 2),
) -> dict:
    t0 = time.perf_counter()
    train_demo = collect_demonstrations(train_episodes, seed=seed)
    collect_seconds = time.perf_counter() - t0

    test_demo = collect_demonstrations(eval_episodes, seed=seed + 1000, pairs=ALL_PAIRS)

    t1 = time.perf_counter()
    policy = VLAPolicy(epochs=epochs, seed=seed).fit(train_demo)
    train_seconds = time.perf_counter() - t1

    one_step = _one_step_metrics(policy, test_demo)
    closed_loop = {
        "train_pairs": _rollout(policy, episodes=eval_episodes, seed=seed + 2000, pairs=TRAIN_PAIRS),
        "held_out_pairs": _rollout(
            policy, episodes=eval_episodes, seed=seed + 2001, pairs=HELD_OUT_PAIRS
        ),
        "counterfactual_colour_swap": _rollout(
            policy, episodes=eval_episodes, seed=seed + 2002, pairs=ALL_PAIRS, swap_colour=True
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
                blind_policy, episodes=eval_episodes, seed=seed + 2000,
                pairs=TRAIN_PAIRS, mask_instruction=True,
            ),
            "held_out_pairs": _rollout(
                blind_policy, episodes=eval_episodes, seed=seed + 2001,
                pairs=HELD_OUT_PAIRS, mask_instruction=True,
            ),
            "one_step": blind_one_step,
            "train_seconds": round(blind_seconds, 2),
        },
        "language_removed_at_test": {
            "held_out_pairs": _rollout(
                policy, episodes=eval_episodes, seed=seed + 2001,
                pairs=HELD_OUT_PAIRS, mask_instruction=True,
            ),
            "one_step": _one_step_metrics(policy, test_demo, mask_instruction=True),
        },
        "blank_image": {
            "held_out_pairs": _rollout(
                policy, episodes=eval_episodes, seed=seed + 2001,
                pairs=HELD_OUT_PAIRS, blank_image=True,
            ),
            "one_step": _one_step_metrics(policy, test_demo, blank_image=True),
        },
        "random_policy": {
            "held_out_pairs": _random_rollout(eval_episodes, seed + 2001, HELD_OUT_PAIRS),
        },
    }

    robustness = []
    for extra_seed in extra_seeds:
        extra_train = collect_demonstrations(train_episodes, seed=extra_seed)
        extra_policy = VLAPolicy(epochs=epochs, seed=extra_seed).fit(extra_train)
        extra_blind = VLAPolicy(epochs=epochs, seed=extra_seed).fit(_blind_demo(extra_train))
        robustness.append(
            {
                "seed": int(extra_seed),
                "train_pairs": _rollout(
                    extra_policy, episodes=eval_episodes, seed=extra_seed + 2000, pairs=TRAIN_PAIRS
                ),
                "held_out_pairs": _rollout(
                    extra_policy, episodes=eval_episodes, seed=extra_seed + 2001, pairs=HELD_OUT_PAIRS
                ),
                "language_blind_held_out_pairs": _rollout(
                    extra_blind, episodes=eval_episodes, seed=extra_seed + 2001,
                    pairs=HELD_OUT_PAIRS, mask_instruction=True,
                ),
            }
        )

    return {
        "config": {
            "seed": seed,
            "train_episodes": train_episodes,
            "eval_episodes": eval_episodes,
            "epochs": epochs,
            "extra_seeds": list(extra_seeds),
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
        },
        "demonstrations": len(train_demo),
        "test_transitions": len(test_demo),
        "train_seconds": round(train_seconds, 2),
        "collection_seconds": round(collect_seconds, 2),
        "one_step": one_step,
        "closed_loop": closed_loop,
        "counterfactual_actions": counterfactual_actions,
        "ablations": ablations,
        "seed_robustness": robustness,
    }


def _random_rollout(episodes: int, seed: int, pairs) -> dict:
    rng = np.random.default_rng(seed)
    successes = 0
    steps_total = 0
    for _ in range(episodes):
        positions = sample_scene(rng)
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
        "mean_steps": round(steps_total / max(episodes, 1), 1),
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seed", type=int, default=0)
    parser.add_argument("--train-episodes", type=int, default=800)
    parser.add_argument("--eval-episodes", type=int, default=100)
    parser.add_argument("--epochs", type=int, default=30)
    parser.add_argument("--extra-seeds", type=int, nargs="*", default=[1, 2])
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
