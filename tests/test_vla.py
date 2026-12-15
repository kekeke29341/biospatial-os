import json

import numpy as np
import pytest

from biospatial_os.learning.vla import (
    ALL_PAIRS,
    COLOR_RGB,
    HELD_OUT_PAIRS,
    IMAGE_SIZE,
    INSTRUCTION_LENGTH,
    TARGET_COORDS,
    TOKEN_TO_ID,
    TRAIN_PAIRS,
    Demonstration,
    VLAPolicy,
    collect_demonstrations,
    patch_positions,
    patchify,
    position_to_patch_index,
    render_scene,
    sample_instruction_tokens,
    sample_scene,
)


def test_render_and_patchify_place_targets_in_their_patches():
    positions = {
        "red": (TARGET_COORDS[0], TARGET_COORDS[3]),
        "green": (TARGET_COORDS[1], TARGET_COORDS[2]),
        "blue": (TARGET_COORDS[3], TARGET_COORDS[0]),
    }
    image = render_scene(positions, (0.1, -0.2), size=IMAGE_SIZE)
    assert image.shape == (IMAGE_SIZE, IMAGE_SIZE, 3)
    assert image.dtype == np.float32
    assert float(image.min()) >= 0.0 and float(image.max()) <= 1.0
    patches = patchify(image[None, ...])[0]
    assert patches.shape == (16, 3)
    for colour, point in positions.items():
        index = position_to_patch_index(point)
        expected = np.asarray(COLOR_RGB[colour])
        # The instructed colour dominates the patch's average RGB.
        assert int(np.argmax(patches[index])) == int(np.argmax(expected))
        assert patches[index].max() > 0.5
    assert np.allclose(patch_positions()[0], (TARGET_COORDS[0], TARGET_COORDS[3]))


def test_instruction_tokens_and_compositional_split():
    rng = np.random.default_rng(0)
    seen = set()
    for _ in range(200):
        tokens, colour = sample_instruction_tokens(rng)
        assert tokens.shape == (INSTRUCTION_LENGTH,)
        assert TOKEN_TO_ID[colour] == int(tokens[1])
        assert int(tokens[0]) in {TOKEN_TO_ID[v] for v, _ in TRAIN_PAIRS}
        verb = next(v for v, c in ALL_PAIRS if TOKEN_TO_ID[v] == int(tokens[0]) and c == colour)
        seen.add((verb, colour))
    assert seen == set(TRAIN_PAIRS)
    assert len(HELD_OUT_PAIRS) == 3
    assert not set(HELD_OUT_PAIRS) & set(TRAIN_PAIRS)
    assert len(set(TRAIN_PAIRS) | set(HELD_OUT_PAIRS)) == 9


def test_vla_gradients_match_finite_differences():
    rng = np.random.default_rng(3)
    demo = collect_demonstrations(12, seed=3)
    images = demo.images[:4]
    tokens = demo.tokens[:4]
    proprio = demo.proprio[:4]
    actions = demo.actions[:4]
    eps = 1e-5
    for weight_decay in (0.0, 1e-3):
        policy = VLAPolicy(
            patch_dim=8, embed_dim=4, hidden_dim=10, epochs=1, seed=1,
            weight_decay=weight_decay,
        )
        policy.params_ = policy._init_params(np.random.default_rng(1))
        loss, grads = policy.loss_and_grads(images, tokens, proprio, actions)
        assert np.isfinite(loss)
        worst = 0.0
        for key, param in policy.params_.items():
            flat = param.reshape(-1)
            grad_flat = grads[key].reshape(-1)
            assert grad_flat.shape == flat.shape
            for index in rng.choice(len(flat), size=min(5, len(flat)), replace=False):
                original = flat[index]
                flat[index] = original + eps
                loss_plus, _ = policy.loss_and_grads(images, tokens, proprio, actions)
                flat[index] = original - eps
                loss_minus, _ = policy.loss_and_grads(images, tokens, proprio, actions)
                flat[index] = original
                numeric = (loss_plus - loss_minus) / (2.0 * eps)
                worst = max(worst, abs(numeric - grad_flat[index]))
        assert worst < 1e-3, (weight_decay, worst)


def test_vla_policy_trains_grounds_language_and_roundtrips(tmp_path):
    from experiments.bench_vla import run

    result = run(seed=0, train_episodes=320, eval_episodes=30, epochs=25, extra_seeds=())
    assert result["closed_loop"]["train_pairs"]["success_rate"] >= 0.85
    assert result["closed_loop"]["held_out_pairs"]["success_rate"] >= 0.85
    assert result["closed_loop"]["counterfactual_colour_swap"]["success_rate"] >= 0.85
    assert result["one_step"]["attention_localization_accuracy"] >= 0.9
    assert result["ablations"]["language_blind_trained"]["held_out_pairs"]["success_rate"] <= 0.5
    assert (
        result["baselines"]["flatten_mlp"]["held_out_pairs"]["success_rate"]
        < result["closed_loop"]["held_out_pairs"]["success_rate"]
    )

    demo = collect_demonstrations(20, seed=5)
    policy = VLAPolicy(epochs=2, seed=0).fit(demo)
    logits, attention = policy.predict(demo.images[:8], demo.tokens[:8], demo.proprio[:8])
    assert logits.shape == (8, 4)
    assert attention.shape == (8, 16)
    np.testing.assert_allclose(attention.sum(axis=1), 1.0, atol=1e-10)

    path = tmp_path / "vla_policy.json"
    policy.save(path)
    loaded = VLAPolicy.load(path)
    logits_loaded, attention_loaded = loaded.predict(demo.images[:8], demo.tokens[:8], demo.proprio[:8])
    np.testing.assert_allclose(logits_loaded, logits, atol=1e-12)
    np.testing.assert_allclose(attention_loaded, attention, atol=1e-12)
    assert loaded.act(demo.images[0], demo.tokens[0], demo.proprio[0]) == policy.act(
        demo.images[0], demo.tokens[0], demo.proprio[0]
    )

    payload = json.loads(path.read_text(encoding="utf-8"))
    payload["type"] = "other"
    with pytest.raises(ValueError):
        VLAPolicy.from_dict(payload)
    payload = json.loads(path.read_text(encoding="utf-8"))
    payload["params"]["W2"] = [[0.0] * 4]
    with pytest.raises(ValueError):
        VLAPolicy.from_dict(payload)


def test_vla_policy_validates_inputs_and_errors():
    unfitted = VLAPolicy()
    image = np.zeros((IMAGE_SIZE, IMAGE_SIZE, 3), dtype=np.float32)
    tokens = np.array([TOKEN_TO_ID["pick"], TOKEN_TO_ID["red"], TOKEN_TO_ID["block"]])
    with pytest.raises(RuntimeError):
        unfitted.action_probs(image, tokens, np.zeros(2, dtype=np.float32))
    with pytest.raises(ValueError):
        VLAPolicy(epochs=1).fit(Demonstration(
            images=np.zeros((0, IMAGE_SIZE, IMAGE_SIZE, 3), dtype=np.float32),
            tokens=np.zeros((0, 3), dtype=np.int64),
            proprio=np.zeros((0, 2), dtype=np.float32),
            actions=np.zeros((0,), dtype=np.int64),
        ))
    demo = collect_demonstrations(4, seed=0)
    policy = VLAPolicy(epochs=1, seed=0).fit(demo)
    with pytest.raises(ValueError):
        policy.predict(demo.images[:1, :8, :8], demo.tokens[:1], demo.proprio[:1])
    with pytest.raises(ValueError):
        policy.predict(demo.images[:1], demo.tokens[:1, :2], demo.proprio[:1])
    with pytest.raises(ValueError):
        policy.predict(demo.images[:1], demo.tokens[:1], demo.proprio[:1, :1])
    probs = policy.action_probs(image, tokens, np.zeros(2, dtype=np.float32))
    assert probs.shape == (4,)
    np.testing.assert_allclose(probs.sum(), 1.0, atol=1e-10)
    with pytest.raises(ValueError):
        policy.action_probs(image, tokens[:2], np.zeros(2, dtype=np.float32))
    mismatched = Demonstration(
        images=demo.images[:2], tokens=demo.tokens[:1], proprio=demo.proprio[:2],
        actions=demo.actions[:2],
    )
    with pytest.raises(ValueError):
        VLAPolicy(epochs=1).fit(mismatched)
