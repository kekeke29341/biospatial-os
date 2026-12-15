"""Discrete lab placement env for the continuous-learning cycle.

Action space (per plate): choose a free bucket, or refuse (``-1``).
Terminal reward: ``+1`` if the finished rotor is within the imbalance limit,
``-1`` otherwise. The env does **not** invent counterweight blanks — that is
policy knowledge (exactly the lab-brain gap generic_nearest lacks).
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Callable

import numpy as np

from biospatial_os.labrules.payloads import sample_batch
from biospatial_os.labrules.policy import POLICIES
from biospatial_os.labrules.rotor import A_4_62_MTP, RotorSpec, imbalance_from_bucket_masses
from biospatial_os.learning.tagging import tag_lab_episode
from biospatial_os.learning.types import Domain, EpisodeRecord, FailureTag, Transition

REFUSE = -1


@dataclass
class LabPlacementEnv:
    spec: RotorSpec = A_4_62_MTP
    n_plates: int = 3
    mass_bin_g: float = 40.0

    def __post_init__(self) -> None:
        self.rng = np.random.default_rng(0)
        self.masses: list[float] = []
        self.occupied: dict[int, float] = {}
        self.plate_i = 0
        self.assignments: list[int] = []

    def reset(self, seed: int) -> dict[str, Any]:
        self.rng = np.random.default_rng(seed)
        batch = sample_batch(self.rng, self.n_plates)
        self.masses = [float(m) for _, m in batch]
        self.occupied = {}
        self.plate_i = 0
        self.assignments = []
        return self._obs()

    def _obs(self) -> dict[str, Any]:
        free = [b for b in range(self.spec.n_buckets) if b not in self.occupied]
        mass = self.masses[self.plate_i] if self.plate_i < len(self.masses) else 0.0
        return {
            "plate_i": self.plate_i,
            "n_plates": len(self.masses),
            "mass_bin": int(mass // self.mass_bin_g),
            "n_free": len(free),
            "free": free,
            "occ_pattern": tuple(
                1 if b in self.occupied else 0 for b in range(self.spec.n_buckets)
            ),
        }

    def binned_obs(self, obs: dict[str, Any]) -> dict[str, Any]:
        return {
            "mass_bin": obs["mass_bin"],
            "n_free": obs["n_free"],
            "occ_pattern": obs["occ_pattern"],
            "plate_i": obs["plate_i"],
        }

    def legal_actions(self) -> list[int]:
        free = [b for b in range(self.spec.n_buckets) if b not in self.occupied]
        return free + [REFUSE]

    def place_blank(self, bucket: int, mass_g: float) -> None:
        if bucket in self.occupied:
            return
        self.occupied[bucket] = float(mass_g)

    def step(self, action: int) -> tuple[dict[str, Any], float, bool, dict[str, Any]]:
        if self.plate_i >= len(self.masses):
            raise RuntimeError("episode already done")
        mass = self.masses[self.plate_i]
        info: dict[str, Any] = {"action": action, "mass_g": mass}
        reward = -0.05
        if action == REFUSE:
            self.assignments.append(REFUSE)
            info["refused"] = True
        elif action in self.occupied or not (0 <= action < self.spec.n_buckets):
            reward = -1.0
            info["illegal"] = True
            self.assignments.append(REFUSE)
        else:
            self.occupied[action] = mass
            self.assignments.append(action)
        self.plate_i += 1
        done = self.plate_i >= len(self.masses)
        if done:
            equiv, ok = self._score()
            reward = 1.0 if ok else -1.0
            info.update({
                "equiv_g": equiv,
                "instrument_ok": ok,
                "pose_ok": True,
                "refused_any": any(a == REFUSE for a in self.assignments),
            })
        return self._obs(), reward, done, info

    def _score(self) -> tuple[float, bool]:
        if not self.occupied:
            return 0.0, True
        masses_arr = np.zeros(self.spec.n_buckets, dtype=float)
        for b, m in self.occupied.items():
            masses_arr[b] += m
        equiv = float(imbalance_from_bucket_masses(self.spec, masses_arr).equiv_g)
        return equiv, equiv <= self.spec.max_imbalance_g

    def finalize(self, policy: str, seed: int,
                 transitions: list[Transition]) -> EpisodeRecord:
        equiv, ok = self._score()
        # Recompute terminal reward on the last transition after blanks applied.
        if transitions and transitions[-1].done:
            transitions[-1].reward = 1.0 if ok else -1.0
            transitions[-1].info["equiv_g"] = equiv
            transitions[-1].info["instrument_ok"] = ok
        refused = any(a == REFUSE for a in self.assignments)
        tag = tag_lab_episode(instrument_ok=ok, pose_ok=True, refused=refused)
        if not self.occupied and refused:
            tag = FailureTag.REFUSED
        return EpisodeRecord(
            domain=Domain.LAB,
            episode_id=f"lab-{seed}-{policy}",
            seed=seed,
            policy=policy,
            success=ok,
            tag=tag,
            score={"equiv_g": equiv},
            transitions=transitions,
            detail={"assignments": list(self.assignments), "masses": list(self.masses)},
        )


def rollout_heuristic(env: LabPlacementEnv, seed: int, policy_name: str) -> EpisodeRecord:
    obs = env.reset(seed)
    transitions: list[Transition] = []
    rng = np.random.default_rng(seed)
    assign = POLICIES[policy_name](env.spec, list(env.masses), rng)
    for bucket in assign.plate_buckets:
        action = int(bucket)
        obs_before = env.binned_obs(obs)
        legal = set(env.legal_actions())
        if action not in legal:
            action = REFUSE if REFUSE in legal else next(iter(legal))
        obs, reward, done, info = env.step(action)
        transitions.append(Transition(
            obs=obs_before,
            action={"bucket": action},
            reward=reward,
            done=done,
            info=info,
        ))
        if done:
            break
    for b, mass in assign.blanks:
        env.place_blank(int(b), float(mass))
    return env.finalize(policy_name, seed, transitions)


def rollout_learned(env: LabPlacementEnv, seed: int, table_policy,
                    baseline_name: str = "generic_nearest") -> EpisodeRecord:
    """Learned discrete choices + a fixed opposite-blank heuristic when free.

    Blanking is a separate skill; v0 keeps the geometric blank so the policy
    only has to learn *which* plates/slots keep the residual under the limit
    (including refuse). Without any blank, beating nearest on 3-plate loads is
    nearly impossible in 4 buckets.
    """
    obs = env.reset(seed)
    transitions: list[Transition] = []
    rng = np.random.default_rng(seed + 17)
    baseline = POLICIES[baseline_name](env.spec, list(env.masses), rng)
    for plate_i in range(len(env.masses)):
        legal = env.legal_actions()
        candidates = [str(a) for a in legal]
        binned = env.binned_obs(obs)
        fallback = str(baseline.plate_buckets[plate_i])
        if fallback not in candidates:
            fallback = str(REFUSE) if REFUSE in legal else candidates[0]
        choice = table_policy.prefer(binned, candidates, fallback=fallback)
        action = int(choice)
        obs, reward, done, info = env.step(action)
        transitions.append(Transition(
            obs=binned,
            action={"bucket": action},
            reward=reward,
            done=done,
            info=info,
        ))
        if action >= 0:
            opp = (action + env.spec.n_buckets // 2) % env.spec.n_buckets
            if opp not in env.occupied:
                env.place_blank(opp, float(env.masses[plate_i]))
        if done:
            break
    return env.finalize("learned_tabular", seed, transitions)


def evaluate_lab(rollout_fn: Callable[[LabPlacementEnv, int], EpisodeRecord],
                 n: int, seed0: int = 0) -> dict[str, float]:
    env = LabPlacementEnv()
    successes = 0
    lir = 0
    equivs: list[float] = []
    for i in range(n):
        ep = rollout_fn(env, seed0 + i)
        successes += int(ep.success)
        if ep.tag == FailureTag.POSE_PASS_PHYSICS_FAIL:
            lir += 1
        equivs.append(float(ep.score.get("equiv_g", 0.0)))
    return {
        "success_rate": successes / max(n, 1),
        "lir_rate": lir / max(n, 1),
        "equiv_g_mean": float(np.mean(equivs)) if equivs else 0.0,
    }
