"""In-domain imitation learning for reaching the red pipette.

The expert is the existing Jacobian controller and sees the pipette pose.
The student sees a camera image, the arm's own joints and hand position,
and a fixed language instruction. It does not receive the pipette pose.

Successful expert episodes train the student. Failed expert episodes are
kept beside them so a later flywheel can train on misses too.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np

HOME_Q = np.array([0.0, 0.2, 0.0, -1.5, 0.0, 1.5, 0.0], dtype=np.float64)
INSTRUCTION = "move the gripper to the red pipette"
IMAGE_SIZE = 96
REACH_M = 0.05
STATE_DIM = 10
ACTION_DIM = 7


def reached(distance_m: float, *, limit_m: float = REACH_M) -> bool:
    return float(distance_m) <= float(limit_m)


def standardize(values: np.ndarray, mean: np.ndarray, std: np.ndarray) -> np.ndarray:
    return (values - mean) / np.maximum(std, 1e-6)


@dataclass
class Episode:
    images: np.ndarray
    states: np.ndarray
    actions: np.ndarray
    distance_m: float
    pipette_m: np.ndarray

    @property
    def ok(self) -> bool:
        return reached(self.distance_m)


def _hand_id(sim: Any) -> int:
    import mujoco

    bid = int(mujoco.mj_name2id(sim.model, mujoco.mjtObj.mjOBJ_BODY, "hand"))
    if bid < 0:
        bid = int(mujoco.mj_name2id(sim.model, mujoco.mjtObj.mjOBJ_BODY, "link7"))
    return bid


def _q(sim: Any) -> np.ndarray:
    return np.array([sim.data.qpos[a] for a in sim.arm_qpos_addrs[:7]], dtype=np.float64)


def _limits(sim: Any) -> tuple[np.ndarray, np.ndarray]:
    lo = np.full(7, -2.7, dtype=np.float64)
    hi = np.full(7, 2.7, dtype=np.float64)
    for i, adr in enumerate(sim.arm_qpos_addrs[:7]):
        matches = np.where(sim.model.jnt_qposadr == adr)[0]
        if len(matches) == 0:
            continue
        j = int(matches[0])
        if int(sim.model.jnt_limited[j]):
            lo[i] = float(sim.model.jnt_range[j, 0])
            hi[i] = float(sim.model.jnt_range[j, 1])
    return lo, hi


def _state(sim: Any) -> np.ndarray:
    return np.concatenate([_q(sim), sim.ee_pos()]).astype(np.float32)


def _expert_delta(sim: Any, target: np.ndarray, *, max_dq: float) -> np.ndarray:
    import mujoco

    bid = _hand_id(sim)
    jacp = np.zeros((3, sim.model.nv))
    jacr = np.zeros((3, sim.model.nv))
    mujoco.mj_jacBody(sim.model, sim.data, jacp, jacr, bid)
    jac = jacp[:, :7]
    err = np.asarray(target, dtype=np.float64) - sim.data.xpos[bid]
    step = jac.T @ np.linalg.solve(jac @ jac.T + 1e-3 * np.eye(3), err)
    return np.clip(0.55 * step, -max_dq, max_dq)


def _apply(sim: Any, delta: np.ndarray, lo: np.ndarray, hi: np.ndarray) -> None:
    q = np.clip(_q(sim) + delta, lo, hi)
    sim.set_arm_qpos(q)
    sim.step(2, audit_pen=False)


def _camera(sim: Any, renderer: Any) -> np.ndarray:
    import mujoco

    cam = mujoco.MjvCamera()
    mujoco.mjv_defaultCamera(cam)
    cam.lookat[:] = [0.40, 0.0, 0.25]
    cam.distance = 1.35
    cam.azimuth = 135
    cam.elevation = -28
    renderer.update_scene(sim.data, camera=cam)
    return np.asarray(renderer.render()).copy()


def _pin_pipette(sim: Any, pos: np.ndarray) -> None:
    """Keep the pipette at the sampled pose. The stand weld would otherwise pull it home."""
    sim.release_weld("weld_p200")
    sim.teleport_body("pipette_p200", pos)


def _place_pipette(sim: Any, rng: np.random.Generator) -> np.ndarray:
    pos = np.array(
        [
            float(rng.uniform(0.34, 0.52)),
            float(rng.uniform(-0.16, 0.18)),
            0.16,
        ],
        dtype=np.float64,
    )
    _pin_pipette(sim, pos)
    return pos


def _reset_arm(sim: Any, rng: np.random.Generator, lo: np.ndarray, hi: np.ndarray) -> None:
    q = HOME_Q + rng.normal(0.0, 0.04, size=7)
    sim.set_arm_qpos(np.clip(q, lo, hi))
    sim.open_gripper()


def collect_episode(sim: Any, renderer: Any, rng: np.random.Generator, *, max_dq: float = 0.12) -> Episode:
    lo, hi = _limits(sim)
    pipette = _place_pipette(sim, rng)
    _reset_arm(sim, rng, lo, hi)
    hover = pipette + np.array([0.0, 0.0, 0.12])
    grasp = pipette + np.array([0.0, 0.0, 0.05])
    images: list[np.ndarray] = []
    states: list[np.ndarray] = []
    actions: list[np.ndarray] = []
    phase = hover
    for _ in range(36):
        if phase is hover and float(np.linalg.norm(sim.ee_pos() - hover)) < 0.03:
            phase = grasp
        images.append(_camera(sim, renderer))
        states.append(_state(sim))
        delta = _expert_delta(sim, phase, max_dq=max_dq)
        actions.append(delta.astype(np.float32))
        _apply(sim, delta, lo, hi)
        _pin_pipette(sim, pipette)
        if phase is grasp and float(np.linalg.norm(sim.ee_pos() - grasp)) < 0.02:
            break
    distance = float(np.linalg.norm(sim.ee_pos() - grasp))
    return Episode(
        images=np.stack(images),
        states=np.stack(states),
        actions=np.stack(actions),
        distance_m=distance,
        pipette_m=pipette.astype(np.float32),
    )


def collect(n: int, *, seed: int = 0, electric_pipette: bool = True) -> tuple[list[Episode], list[Episode]]:
    import mujoco

    from biospatial_os.sim_mujoco.lab_arm import LabArmSim

    rng = np.random.default_rng(seed)
    sim = LabArmSim.create(electric_pipette=electric_pipette)
    renderer = mujoco.Renderer(sim.model, height=IMAGE_SIZE, width=IMAGE_SIZE)
    ok: list[Episode] = []
    bad: list[Episode] = []
    tries = 0
    while len(ok) < n and tries < n * 4:
        tries += 1
        episode = collect_episode(sim, renderer, rng)
        (ok if episode.ok else bad).append(episode)
    renderer.close()
    return ok, bad


def save_episodes(path: Path, episodes: list[Episode]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if not episodes:
        np.savez_compressed(path, images=np.zeros((0, IMAGE_SIZE, IMAGE_SIZE, 3), np.uint8))
        return
    np.savez_compressed(
        path,
        images=np.concatenate([ep.images for ep in episodes]),
        states=np.concatenate([ep.states for ep in episodes]),
        actions=np.concatenate([ep.actions for ep in episodes]),
        lengths=np.array([len(ep.actions) for ep in episodes], dtype=np.int32),
        distances=np.array([ep.distance_m for ep in episodes], dtype=np.float32),
        pipettes=np.stack([ep.pipette_m for ep in episodes]),
        instruction=np.array(INSTRUCTION),
    )


def _torch_policy(state_dim: int = STATE_DIM):
    import torch
    from torch import nn

    class ReachPolicy(nn.Module):
        def __init__(self) -> None:
            super().__init__()
            self.vision = nn.Sequential(
                nn.Conv2d(3, 16, 5, stride=2, padding=2),
                nn.ReLU(),
                nn.Conv2d(16, 32, 3, stride=2, padding=1),
                nn.ReLU(),
                nn.Conv2d(32, 32, 3, stride=2, padding=1),
                nn.ReLU(),
                nn.AdaptiveAvgPool2d(4),
            )
            self.head = nn.Sequential(
                nn.Linear(32 * 4 * 4 + state_dim, 128),
                nn.ReLU(),
                nn.Linear(128, ACTION_DIM),
            )

        def forward(self, image: torch.Tensor, state: torch.Tensor) -> torch.Tensor:
            visual = self.vision(image).flatten(1)
            return self.head(torch.cat([visual, state], dim=1))

    return ReachPolicy


def train_policy(
    images: np.ndarray,
    states: np.ndarray,
    actions: np.ndarray,
    *,
    epochs: int = 40,
    batch_size: int = 64,
    seed: int = 0,
    lr: float = 1e-3,
) -> tuple[Any, dict[str, Any]]:
    import torch
    from torch import nn

    torch.manual_seed(seed)
    mean = states.mean(axis=0).astype(np.float32)
    std = states.std(axis=0).astype(np.float32)
    x_img = torch.from_numpy(np.transpose(images, (0, 3, 1, 2))).float() / 255.0
    x_state = torch.from_numpy(standardize(states, mean, std).astype(np.float32))
    y = torch.from_numpy(actions.astype(np.float32))
    policy = _torch_policy(int(states.shape[1]))()
    opt = torch.optim.Adam(policy.parameters(), lr=lr, weight_decay=1e-4)
    loss_fn = nn.MSELoss()
    n = len(y)
    history: list[float] = []
    for _ in range(epochs):
        perm = torch.randperm(n)
        total = 0.0
        for start in range(0, n, batch_size):
            idx = perm[start : start + batch_size]
            pred = policy(x_img[idx], x_state[idx])
            loss = loss_fn(pred, y[idx])
            opt.zero_grad()
            loss.backward()
            opt.step()
            total += float(loss.detach()) * len(idx)
        history.append(total / n)
    stats = {"state_mean": mean, "state_std": std, "loss_start": history[0], "loss_end": history[-1]}
    return policy, stats


def _act(policy: Any, stats: dict[str, Any], image: np.ndarray, state: np.ndarray) -> np.ndarray:
    import torch

    img = torch.from_numpy(np.transpose(image, (2, 0, 1))[None]).float() / 255.0
    st = standardize(state.astype(np.float32), stats["state_mean"], stats["state_std"])
    with torch.inference_mode():
        delta = policy(img, torch.from_numpy(st[None])).numpy()[0]
    return np.clip(delta, -0.12, 0.12)


def rollout(
    sim: Any,
    renderer: Any,
    rng: np.random.Generator,
    policy: Any,
    stats: dict[str, Any],
    *,
    handoff_m: float | None = None,
) -> float:
    """Closed-loop reach. ``handoff_m`` switches the last centimeters to Jacobian IK."""
    lo, hi = _limits(sim)
    pipette = _place_pipette(sim, rng)
    _reset_arm(sim, rng, lo, hi)
    grasp = pipette + np.array([0.0, 0.0, 0.05])
    for _ in range(36):
        dist = float(np.linalg.norm(sim.ee_pos() - grasp))
        if handoff_m is not None and dist < handoff_m:
            sim.ik_jacobian(grasp, steps=40)
            break
        delta = _act(policy, stats, _camera(sim, renderer), _state(sim))
        _apply(sim, delta, lo, hi)
        _pin_pipette(sim, pipette)
    return float(np.linalg.norm(sim.ee_pos() - grasp))


def dagger_episode(
    sim: Any,
    renderer: Any,
    rng: np.random.Generator,
    policy: Any,
    stats: dict[str, Any],
    *,
    steps: int = 24,
) -> Episode:
    """Roll the student out, and label every visited state with the expert's delta."""
    lo, hi = _limits(sim)
    pipette = _place_pipette(sim, rng)
    _reset_arm(sim, rng, lo, hi)
    grasp = pipette + np.array([0.0, 0.0, 0.05])
    images: list[np.ndarray] = []
    states: list[np.ndarray] = []
    actions: list[np.ndarray] = []
    for _ in range(steps):
        images.append(_camera(sim, renderer))
        states.append(_state(sim))
        expert = _expert_delta(sim, grasp, max_dq=0.12)
        actions.append(expert.astype(np.float32))
        student = _act(policy, stats, images[-1], states[-1])
        _apply(sim, student, lo, hi)
        _pin_pipette(sim, pipette)
        if float(np.linalg.norm(sim.ee_pos() - grasp)) < 0.02:
            break
    return Episode(
        images=np.stack(images),
        states=np.stack(states),
        actions=np.stack(actions),
        distance_m=float(np.linalg.norm(sim.ee_pos() - grasp)),
        pipette_m=pipette.astype(np.float32),
    )


def ik_only(sim: Any, rng: np.random.Generator) -> float:
    lo, hi = _limits(sim)
    pipette = _place_pipette(sim, rng)
    _reset_arm(sim, rng, lo, hi)
    grasp = pipette + np.array([0.0, 0.0, 0.05])
    sim.ik_jacobian(pipette + np.array([0.0, 0.0, 0.12]), steps=50)
    _pin_pipette(sim, pipette)
    sim.ik_jacobian(grasp, steps=50)
    _pin_pipette(sim, pipette)
    return float(np.linalg.norm(sim.ee_pos() - grasp))


def evaluate(policy: Any, stats: dict[str, Any], *, n: int = 8, seed: int = 1000) -> dict[str, Any]:
    import mujoco

    from biospatial_os.sim_mujoco.lab_arm import LabArmSim

    sim = LabArmSim.create(electric_pipette=True)
    renderer = mujoco.Renderer(sim.model, height=IMAGE_SIZE, width=IMAGE_SIZE)
    rng = np.random.default_rng(seed)
    learned = [rollout(sim, renderer, rng, policy, stats) for _ in range(n)]
    rng_h = np.random.default_rng(seed)
    hybrid = [rollout(sim, renderer, rng_h, policy, stats, handoff_m=0.12) for _ in range(n)]
    rng_k = np.random.default_rng(seed)
    rules = [ik_only(sim, rng_k) for _ in range(n)]
    renderer.close()

    def pack(name: str, dist: list[float]) -> dict[str, Any]:
        arr = np.array(dist, dtype=np.float64)
        return {
            "name": name,
            "n": n,
            "success_rate": float(np.mean([reached(d) for d in dist])),
            "mean_distance_m": float(arr.mean()),
            "distances_m": [float(d) for d in dist],
        }

    return {
        "learned_pixels": pack("behavior cloning, image + proprio", learned),
        "hybrid": pack("behavior cloning, then Jacobian inside 12 cm", hybrid),
        "rules": pack("Jacobian IK with the registered pipette pose", rules),
    }


def write_report(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
