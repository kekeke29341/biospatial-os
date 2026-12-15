"""Vision-Language-Action (VLA) reference task and a small NumPy policy.

Task: a 2D tabletop with three coloured targets (red / green / blue) placed on
a 4x4 grid.  A language instruction names the colour to reach (e.g. "pick red
block").  The policy receives a 16x16 RGB image of the table, three token ids
of the instruction (verb, colour, noun) and its own end-effector position, and
outputs one of four discrete moves.  Demonstrations come from a scripted expert
that moves toward the named colour.

Task scope: in this reference task the target is determined solely by the
colour token; the verb and noun tokens are distractors.  The held-out
(verb, colour) pairs therefore test grounding of the colour token and
robustness to unseen token combinations, not verb semantics or full
compositional language understanding.

The policy is a compact multimodal network with an explicit grounding step:

* vision encoder: average-pool RGB patches (4x4 grid), shared 3 -> 16 linear +
  ReLU per patch
* language encoder: embed the three instruction tokens (d=8), concatenate,
  linear 24 -> 16 + ReLU; this vector is the query
* attention grounding: softmax over patches of ``(patch_feature . query)/sqrt(d)``;
  the attention weights over patches are combined with fixed patch-centre
  coordinates to produce a target position estimate
* action head: ``[target_estimate, query, proprioception]`` -> 64 ReLU -> 4
  action logits

Training is behaviour cloning on scripted demonstrations with cross-entropy
loss, Adam, and hand-written gradients (checked numerically in the tests).  The
attention is inspected in the benchmark to verify that the policy looks at the
patch containing the instructed colour.  ``experiments/bench_vla.py`` measures
one-step accuracy, closed-loop success on training and held-out (verb, colour)
pairs, attention localisation accuracy, and language/vision ablations.
"""
from __future__ import annotations

import json
from dataclasses import asdict, dataclass
from pathlib import Path

import numpy as np

IMAGE_SIZE = 16
PATCH_SIZE = 4
TOKEN_COUNT = 10
INSTRUCTION_LENGTH = 3

COLOR_NAMES = ("red", "green", "blue")
COLOR_RGB = {
    "red": (0.95, 0.20, 0.20),
    "green": (0.20, 0.85, 0.35),
    "blue": (0.25, 0.45, 1.00),
}
VERBS = ("pick", "grasp", "move")
NOUNS = ("block", "cube", "target")
TOKENS = ("<pad>", *VERBS, *COLOR_NAMES, *NOUNS)
TOKEN_TO_ID = {token: index for index, token in enumerate(TOKENS)}
assert len(TOKENS) == TOKEN_COUNT

ACTION_DELTAS = np.array([[1.0, 0.0], [-1.0, 0.0], [0.0, 1.0], [0.0, -1.0]])
N_ACTIONS = 4
ACTION_STEP = 0.16
SUCCESS_RADIUS = 0.12
MAX_STEPS = 24

# Six of the nine (verb, colour) pairs are used for training; the remaining
# three combinations are held out to test compositional generalisation.
ALL_PAIRS = [(verb, colour) for verb in VERBS for colour in COLOR_NAMES]
TRAIN_PAIRS = [
    ("pick", "red"), ("pick", "green"),
    ("grasp", "green"), ("grasp", "blue"),
    ("move", "blue"), ("move", "red"),
]
HELD_OUT_PAIRS = [pair for pair in ALL_PAIRS if pair not in TRAIN_PAIRS]

# Centres of the 4x4 patch cells of the 16x16 image.  They line up with the
# pixel grid: (x + 1) * 0.5 * (IMAGE_SIZE - 1) for each coordinate gives the
# patch centre pixel index (1.5, 5.5, 9.5, 13.5).
TARGET_COORDS = (-0.8, -4.0 / 15.0, 4.0 / 15.0, 0.8)


def patch_positions(image_size: int = IMAGE_SIZE, patch_size: int = PATCH_SIZE) -> np.ndarray:
    """Return patch-centre coordinates in image row-major order (P, 2)."""
    if image_size % patch_size:
        raise ValueError("image_size must be divisible by patch_size")
    grid = image_size // patch_size
    coords = np.linspace(-0.8, 0.8, grid, dtype=np.float32)
    positions = []
    for row in range(grid):
        for col in range(grid):
            # Image row 0 is the top of the image (positive y).
            positions.append((coords[col], coords[grid - 1 - row]))
    return np.asarray(positions, dtype=np.float32)


def position_to_patch_index(
    position: tuple[float, float] | np.ndarray,
    image_size: int = IMAGE_SIZE,
    patch_size: int = PATCH_SIZE,
) -> int:
    """Nearest patch index for a tabletop coordinate."""
    positions = patch_positions(image_size, patch_size)
    dist = ((positions - np.asarray(position, dtype=np.float32)) ** 2).sum(axis=1)
    return int(np.argmin(dist))


def enumerate_scenes() -> list[dict[str, tuple[float, float]]]:
    """Enumerate all 3,360 ordered placements of three colours on the 4x4 grid."""
    cells = [(x, y) for x in TARGET_COORDS for y in TARGET_COORDS]
    scenes: list[dict[str, tuple[float, float]]] = []
    for red in range(len(cells)):
        for green in range(len(cells)):
            if green == red:
                continue
            for blue in range(len(cells)):
                if blue == red or blue == green:
                    continue
                scenes.append(
                    {"red": cells[red], "green": cells[green], "blue": cells[blue]}
                )
    return scenes


def sample_scene(
    rng: np.random.Generator,
    scenes: list[dict[str, tuple[float, float]]] | None = None,
) -> dict[str, tuple[float, float]]:
    """Sample three distinct coloured targets on the 4x4 tabletop grid.

    When ``scenes`` is given (for example a held-out scene split), the scene is
    drawn from that list instead of the full 3,360-scene space.
    """
    if scenes is not None:
        if not scenes:
            raise ValueError("scenes must be non-empty when provided")
        base = scenes[int(rng.integers(len(scenes)))]
        return dict(base)
    cells = [(x, y) for x in TARGET_COORDS for y in TARGET_COORDS]
    chosen = rng.choice(len(cells), size=len(COLOR_NAMES), replace=False)
    return {colour: cells[int(index)] for colour, index in zip(COLOR_NAMES, chosen)}


def sample_instruction_tokens(
    rng: np.random.Generator, pairs=TRAIN_PAIRS
) -> tuple[np.ndarray, str]:
    """Sample an instruction as token ids and return the instructed colour."""
    verb, colour = pairs[int(rng.integers(len(pairs)))]
    noun = NOUNS[int(rng.integers(len(NOUNS)))]
    tokens = np.array(
        [TOKEN_TO_ID[verb], TOKEN_TO_ID[colour], TOKEN_TO_ID[noun]], dtype=np.int64
    )
    return tokens, colour


def render_scene(
    positions: dict[str, tuple[float, float]],
    ee: tuple[float, float] | np.ndarray,
    *,
    size: int = IMAGE_SIZE,
) -> np.ndarray:
    """Render a small RGB tabletop image (float32 in [0, 1], H x W x 3)."""
    image = np.zeros((size, size, 3), dtype=np.float32)
    image[:] = (0.05, 0.05, 0.07)
    ys, xs = np.mgrid[0:size, 0:size].astype(np.float32)

    def to_pixel(point) -> tuple[float, float]:
        px = (float(point[0]) + 1.0) * 0.5 * (size - 1)
        py = (1.0 - (float(point[1]) + 1.0) * 0.5) * (size - 1)
        return px, py

    # Targets sit at patch-cell centres; the disc stays inside its 4x4 cell so
    # average-pooled patch colours are not mixed with neighbouring targets.
    radius = size * 0.145
    for colour in COLOR_NAMES:
        px, py = to_pixel(positions[colour])
        dist = np.sqrt((xs - px) ** 2 + (ys - py) ** 2)
        blob = np.clip((radius - dist) / 0.20, 0.0, 1.0)
        rgb = np.asarray(COLOR_RGB[colour], dtype=np.float32)
        image = np.maximum(image, blob[..., None] * rgb[None, None, :])

    px, py = to_pixel(ee)
    dist = np.sqrt((xs - px) ** 2 + (ys - py) ** 2)
    ee_blob = np.clip(1.0 - (dist - 0.4) / 1.2, 0.0, 1.0)
    image = np.maximum(
        image, ee_blob[..., None] * np.array([1.0, 1.0, 1.0], dtype=np.float32)
    )
    return np.clip(image, 0.0, 1.0)


def expert_action(ee: np.ndarray, target: tuple[float, float]) -> int:
    """Move along the axis with the larger remaining error."""
    dx = target[0] - float(ee[0])
    dy = target[1] - float(ee[1])
    if abs(dx) >= abs(dy):
        return 0 if dx > 0 else 1
    return 2 if dy > 0 else 3


@dataclass
class Demonstration:
    images: np.ndarray  # (N, H, W, 3)
    tokens: np.ndarray  # (N, 3)
    proprio: np.ndarray  # (N, 2)
    actions: np.ndarray  # (N,)
    targets: np.ndarray | None = None  # (N, 2) target coordinate per step

    def __len__(self) -> int:
        return int(self.actions.shape[0])


def collect_demonstrations(
    episodes: int,
    *,
    seed: int = 0,
    pairs=TRAIN_PAIRS,
    image_size: int = IMAGE_SIZE,
    scenes: list[dict[str, tuple[float, float]]] | None = None,
) -> Demonstration:
    """Roll out the scripted expert and store per-step transitions."""
    rng = np.random.default_rng(seed)
    images, tokens, proprios, actions, targets = [], [], [], [], []
    for _ in range(episodes):
        positions = sample_scene(rng, scenes)
        instruction, colour = sample_instruction_tokens(rng, pairs=pairs)
        target = positions[colour]
        ee = np.array([rng.uniform(-0.8, 0.8), rng.uniform(-0.8, 0.8)], dtype=np.float64)
        for _step in range(MAX_STEPS):
            if float(np.linalg.norm(ee - np.asarray(target))) <= SUCCESS_RADIUS:
                break
            image = render_scene(positions, ee, size=image_size)
            action = expert_action(ee, target)
            images.append(image)
            tokens.append(instruction)
            proprios.append(ee.astype(np.float32))
            actions.append(action)
            targets.append(target)
            ee = np.clip(ee + ACTION_STEP * ACTION_DELTAS[action], -1.0, 1.0)
    if not actions:
        return Demonstration(
            images=np.zeros((0, image_size, image_size, 3), dtype=np.float32),
            tokens=np.zeros((0, INSTRUCTION_LENGTH), dtype=np.int64),
            proprio=np.zeros((0, 2), dtype=np.float32),
            actions=np.zeros((0,), dtype=np.int64),
            targets=np.zeros((0, 2), dtype=np.float32),
        )
    return Demonstration(
        images=np.asarray(images, dtype=np.float32),
        tokens=np.asarray(tokens, dtype=np.int64),
        proprio=np.asarray(proprios, dtype=np.float32),
        actions=np.asarray(actions, dtype=np.int64),
        targets=np.asarray(targets, dtype=np.float32),
    )


def _relu(x: np.ndarray) -> np.ndarray:
    return np.maximum(x, 0.0)


def patchify(images: np.ndarray, patch_size: int = PATCH_SIZE) -> np.ndarray:
    """Average-pool each (patch x patch) cell into one RGB triple (B, P, 3)."""
    if images.ndim != 4 or images.shape[-1] != 3:
        raise ValueError("images must have shape (B, H, W, 3)")
    batch, height, width, channels = images.shape
    if height % patch_size or width % patch_size:
        raise ValueError("image size must be divisible by patch_size")
    grid_h, grid_w = height // patch_size, width // patch_size
    cells = images.reshape(batch, grid_h, patch_size, grid_w, patch_size, channels).mean(
        axis=(2, 4)
    )
    return cells.reshape(batch, grid_h * grid_w, channels)


def _softmax(x: np.ndarray) -> np.ndarray:
    shifted = x - x.max(axis=1, keepdims=True)
    exp = np.exp(shifted)
    return exp / exp.sum(axis=1, keepdims=True)


@dataclass
class VLAPolicy:
    """Small attention-based vision-language-action policy.

    Override ``image_size``/``patch_size`` for other grid sizes; the camera and
    action constants at module level assume the defaults (16x16, 4x4 patches).
    """

    image_size: int = IMAGE_SIZE
    patch_size: int = PATCH_SIZE
    token_count: int = TOKEN_COUNT
    patch_dim: int = 16
    embed_dim: int = 8
    hidden_dim: int = 64
    epochs: int = 30
    batch_size: int = 64
    learning_rate: float = 3e-3
    weight_decay: float = 1e-4
    seed: int = 0

    def __post_init__(self) -> None:
        if self.image_size % self.patch_size:
            raise ValueError("image_size must be divisible by patch_size")
        self.grid = self.image_size // self.patch_size
        self.pos_ = patch_positions(self.image_size, self.patch_size).astype(np.float64)
        self.params_: dict[str, np.ndarray] = {}
        self._m: dict[str, np.ndarray] = {}
        self._v: dict[str, np.ndarray] = {}
        self._step = 0
        self.final_loss_ = float("nan")

    # ------------------------------------------------------------- parameters
    def _init_params(self, rng: np.random.Generator) -> dict[str, np.ndarray]:
        def glorot(fan_in: int, fan_out: int) -> np.ndarray:
            limit = np.sqrt(6.0 / (fan_in + fan_out))
            return rng.uniform(-limit, limit, size=(fan_in, fan_out))

        d = self.patch_dim
        e = self.embed_dim
        h = self.hidden_dim
        return {
            "W_patch": glorot(3, d),
            "b_patch": np.zeros(d),
            "E": rng.normal(0.0, 0.1, size=(self.token_count, e)),
            "W_lang": glorot(INSTRUCTION_LENGTH * e, d),
            "b_lang": np.zeros(d),
            "W1": glorot(2 + d + 2, h),
            "b1": np.zeros(h),
            "W2": glorot(h, N_ACTIONS),
            "b2": np.zeros(N_ACTIONS),
        }

    def _validate_inputs(self, images, tokens, proprio) -> None:
        if not self.params_:
            raise RuntimeError("VLAPolicy is not fitted")
        if images.ndim != 4 or images.shape[-1] != 3:
            raise ValueError("images must have shape (B, H, W, 3)")
        if images.shape[1] != self.image_size or images.shape[2] != self.image_size:
            raise ValueError("image size does not match policy.image_size")
        if tokens.ndim != 2 or tokens.shape[1] != INSTRUCTION_LENGTH:
            raise ValueError(f"tokens must have shape (B, {INSTRUCTION_LENGTH})")
        if proprio.ndim != 2 or proprio.shape[1] != 2:
            raise ValueError("proprio must have shape (B, 2)")
        batch = images.shape[0]
        if tokens.shape[0] != batch or proprio.shape[0] != batch:
            raise ValueError("batch dimension mismatch")

    def _forward(self, images, tokens, proprio, params):
        x_patch = patchify(images, self.patch_size)  # (B, P, 3)
        patch_h_pre = x_patch @ params["W_patch"] + params["b_patch"]  # (B, P, d)
        patch_feat = _relu(patch_h_pre)
        embeddings = params["E"][tokens]  # (B, L, e)
        flat_emb = embeddings.reshape(embeddings.shape[0], -1)
        l_pre = flat_emb @ params["W_lang"] + params["b_lang"]  # (B, d)
        query = _relu(l_pre)
        scale = 1.0 / np.sqrt(float(self.patch_dim))
        scores = np.einsum("bpd,bd->bp", patch_feat, query) * scale  # (B, P)
        attention = _softmax(scores)
        target_estimate = attention @ self.pos_  # (B, 2)
        fused = np.concatenate([target_estimate, query, proprio], axis=1)
        head_h_pre = fused @ params["W1"] + params["b1"]
        hidden = _relu(head_h_pre)
        logits = hidden @ params["W2"] + params["b2"]
        cache = {
            "x_patch": x_patch,
            "patch_h_pre": patch_h_pre,
            "patch_feat": patch_feat,
            "tokens": tokens,
            "flat_emb": flat_emb,
            "l_pre": l_pre,
            "query": query,
            "attention": attention,
            "fused": fused,
            "head_h_pre": head_h_pre,
            "hidden": hidden,
        }
        return logits, cache

    def loss_and_grads(self, images, tokens, proprio, actions) -> tuple[float, dict[str, np.ndarray]]:
        logits, cache = self._forward(images, tokens, proprio, self.params_)
        batch = images.shape[0]
        probs = _softmax(logits)
        nll = -np.log(np.maximum(probs[np.arange(batch), actions], 1e-12)).mean()
        loss = float(nll)
        p = self.params_
        g: dict[str, np.ndarray] = {}

        d_logits = probs.copy()
        d_logits[np.arange(batch), actions] -= 1.0
        d_logits /= batch
        g["W2"] = cache["hidden"].T @ d_logits + self.weight_decay * p["W2"]
        g["b2"] = d_logits.sum(axis=0)
        d_hidden = (d_logits @ p["W2"].T) * (cache["head_h_pre"] > 0.0)
        g["W1"] = cache["fused"].T @ d_hidden + self.weight_decay * p["W1"]
        g["b1"] = d_hidden.sum(axis=0)
        d_fused = d_hidden @ p["W1"].T
        d_target = d_fused[:, :2]
        d_query = d_fused[:, 2 : 2 + self.patch_dim].copy()

        # target_estimate = attention @ pos -> attention backward
        attention = cache["attention"]
        d_attention = d_target @ self.pos_.T  # (B, P)
        d_scores = attention * (
            d_attention - (d_attention * attention).sum(axis=1, keepdims=True)
        )
        scale = 1.0 / np.sqrt(float(self.patch_dim))
        d_patch_feat = (
            d_scores[:, :, None] * cache["query"][:, None, :] * scale
        )
        d_query += np.einsum("bp,bpd->bd", d_scores, cache["patch_feat"]) * scale

        d_patch_pre = d_patch_feat * (cache["patch_h_pre"] > 0.0)
        x_patch = cache["x_patch"]
        g["W_patch"] = (
            x_patch.reshape(-1, 3).T @ d_patch_pre.reshape(-1, self.patch_dim)
            + self.weight_decay * p["W_patch"]
        )
        g["b_patch"] = d_patch_pre.sum(axis=(0, 1))

        d_l_pre = d_query * (cache["l_pre"] > 0.0)
        g["W_lang"] = (
            cache["flat_emb"].T @ d_l_pre + self.weight_decay * p["W_lang"]
        )
        g["b_lang"] = d_l_pre.sum(axis=0)
        d_flat = (d_l_pre @ p["W_lang"].T).reshape(batch, INSTRUCTION_LENGTH, self.embed_dim)
        d_emb = np.zeros_like(p["E"])
        for position in range(INSTRUCTION_LENGTH):
            np.add.at(d_emb, tokens[:, position], d_flat[:, position])
        g["E"] = d_emb
        return loss, g

    def fit(self, demo: Demonstration) -> "VLAPolicy":
        if len(demo) == 0:
            raise ValueError("cannot fit on an empty demonstration")
        lengths = (len(demo.images), len(demo.tokens), len(demo.proprio), len(demo.actions))
        if any(length != lengths[0] for length in lengths):
            raise ValueError("demonstration arrays must have the same length")
        rng = np.random.default_rng(self.seed)
        params = self._init_params(rng)
        self.params_ = params
        self._m = {k: np.zeros_like(v) for k, v in params.items()}
        self._v = {k: np.zeros_like(v) for k, v in params.items()}
        self._step = 0
        n = len(demo)
        beta1, beta2, eps = 0.9, 0.999, 1e-8
        loss = float("nan")
        for _ in range(self.epochs):
            order = rng.permutation(n)
            for start in range(0, n, self.batch_size):
                idx = order[start : start + self.batch_size]
                loss, grads = self.loss_and_grads(
                    demo.images[idx], demo.tokens[idx], demo.proprio[idx], demo.actions[idx]
                )
                self._step += 1
                for key in params:
                    self._m[key] = beta1 * self._m[key] + (1.0 - beta1) * grads[key]
                    self._v[key] = beta2 * self._v[key] + (1.0 - beta2) * grads[key] ** 2
                    m_hat = self._m[key] / (1.0 - beta1**self._step)
                    v_hat = self._v[key] / (1.0 - beta2**self._step)
                    params[key] -= self.learning_rate * m_hat / (np.sqrt(v_hat) + eps)
        self.final_loss_ = loss
        return self

    # ------------------------------------------------------------- inference
    def predict(
        self, images: np.ndarray, tokens: np.ndarray, proprio: np.ndarray
    ) -> tuple[np.ndarray, np.ndarray]:
        """Return ``(logits, attention)`` for a batch of observations."""
        images = np.asarray(images, dtype=np.float32)
        tokens = np.asarray(tokens, dtype=np.int64)
        proprio = np.asarray(proprio, dtype=np.float32)
        self._validate_inputs(images, tokens, proprio)
        logits, cache = self._forward(images, tokens, proprio, self.params_)
        return logits, cache["attention"]

    def action_probs(self, image: np.ndarray, tokens: np.ndarray, proprio: np.ndarray) -> np.ndarray:
        logits, _ = self.predict(image[None, ...], tokens[None, :], proprio[None, :])
        return _softmax(logits)[0]

    def attention(self, image: np.ndarray, tokens: np.ndarray, proprio: np.ndarray) -> np.ndarray:
        """Attention distribution over patches for one observation."""
        _, attention = self.predict(image[None, ...], tokens[None, :], proprio[None, :])
        return attention[0]

    def act(self, image: np.ndarray, tokens: np.ndarray, proprio: np.ndarray) -> int:
        return int(np.argmax(self.action_probs(image, tokens, proprio)))

    # ---------------------------------------------------------- serialisation
    def to_dict(self) -> dict:
        if not self.params_:
            raise RuntimeError("VLAPolicy is not fitted")
        config = asdict(self)
        return {
            "type": "vla_policy_v1",
            "config": config,
            "params": {key: value.tolist() for key, value in self.params_.items()},
        }

    @classmethod
    def from_dict(cls, data: dict) -> "VLAPolicy":
        if not isinstance(data, dict) or data.get("type") != "vla_policy_v1":
            raise ValueError("not a vla_policy_v1 payload")
        policy = cls(**data.get("config", {}))
        raw = data.get("params", {})
        params = {
            key: np.asarray(value, dtype=np.float64) for key, value in raw.items()
        }
        expected = policy._init_params(np.random.default_rng(0))
        if set(params) != set(expected):
            raise ValueError("parameter keys do not match the policy")
        for key, value in expected.items():
            if params[key].shape != value.shape:
                raise ValueError(f"parameter {key} has shape {params[key].shape}, expected {value.shape}")
        policy.params_ = params
        return policy

    def save(self, path: str | Path) -> None:
        Path(path).write_text(json.dumps(self.to_dict(), indent=2) + "\n", encoding="utf-8")

    @classmethod
    def load(cls, path: str | Path) -> "VLAPolicy":
        return cls.from_dict(json.loads(Path(path).read_text(encoding="utf-8")))


def evaluate_policy(
    policy: VLAPolicy,
    *,
    episodes: int = 100,
    seed: int = 2000,
    pairs=HELD_OUT_PAIRS,
    image_size: int = IMAGE_SIZE,
    scenes: list[dict[str, tuple[float, float]]] | None = None,
) -> tuple[float, float]:
    """Closed-loop success rate and mean steps on language-conditioned reaching."""
    rng = np.random.default_rng(seed)
    successes = 0
    steps_total = 0
    for _ in range(episodes):
        positions = sample_scene(rng, scenes)
        instruction, colour = sample_instruction_tokens(rng, pairs=pairs)
        target = positions[colour]
        ee = np.array([rng.uniform(-0.8, 0.8), rng.uniform(-0.8, 0.8)], dtype=np.float64)
        for step in range(1, MAX_STEPS + 1):
            if float(np.linalg.norm(ee - np.asarray(target))) <= SUCCESS_RADIUS:
                successes += 1
                steps_total += step - 1
                break
            image = render_scene(positions, ee, size=image_size)
            action = policy.act(image, instruction, ee)
            ee = np.clip(ee + ACTION_STEP * ACTION_DELTAS[action], -1.0, 1.0)
        else:
            if float(np.linalg.norm(ee - np.asarray(target))) <= SUCCESS_RADIUS:
                successes += 1
            steps_total += MAX_STEPS
    return successes / max(episodes, 1), steps_total / max(episodes, 1)
