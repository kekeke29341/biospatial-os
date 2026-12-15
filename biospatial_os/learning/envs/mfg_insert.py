"""Manufacturing insert env — discrete pocket choice + refuse.

Shares the learning schema with the lab placement env so one cycle runner
covers both domains.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Callable

import numpy as np

from biospatial_os.learning.tagging import tag_mfg_episode
from biospatial_os.learning.types import Domain, EpisodeRecord, FailureTag, Transition
from biospatial_os.mfg.fixtures import CELL_2X2, PART_CATALOG, PART_SHARES, FixtureSpec
from biospatial_os.mfg.policy import POLICIES, REFUSE, score_plan


@dataclass
class MfgInsertEnv:
    fixture: FixtureSpec = CELL_2X2
    n_parts: int = 3
    diameter_bin_mm: float = 0.05

    def __post_init__(self) -> None:
        self.rng = np.random.default_rng(0)
        self.parts: list[str] = []
        self.diameters: list[float] = []
        self.free: list[int] = []
        self.part_i = 0
        self.assignments: list[int] = []
        self.last_scores: list[dict] = []

    def reset(self, seed: int) -> dict[str, Any]:
        self.rng = np.random.default_rng(seed)
        keys = list(PART_SHARES.keys())
        probs = np.array([PART_SHARES[k] for k in keys], dtype=float)
        probs /= probs.sum()
        picks = self.rng.choice(keys, size=self.n_parts, p=probs)
        self.parts = list(picks)
        self.diameters = []
        for key in self.parts:
            part = PART_CATALOG[key]
            d = float(self.rng.normal(part.diameter_mm, part.diameter_tol_mm / 2))
            self.diameters.append(d)
        self.free = [p.index for p in self.fixture.pockets]
        self.part_i = 0
        self.assignments = []
        self.last_scores = []
        return self._obs()

    def _obs(self) -> dict[str, Any]:
        d = self.diameters[self.part_i] if self.part_i < len(self.diameters) else 0.0
        return {
            "part_i": self.part_i,
            "n_parts": len(self.parts),
            "part_key": self.parts[self.part_i] if self.part_i < len(self.parts) else "",
            "diameter_bin": int(round(d / self.diameter_bin_mm)),
            "n_free": len(self.free),
            "free": list(self.free),
            "occ_pattern": tuple(
                0 if p.index in self.free else 1 for p in self.fixture.pockets
            ),
        }

    def binned_obs(self, obs: dict[str, Any]) -> dict[str, Any]:
        return {
            "diameter_bin": obs["diameter_bin"],
            "n_free": obs["n_free"],
            "occ_pattern": obs["occ_pattern"],
            "part_i": obs["part_i"],
        }

    def legal_actions(self) -> list[int]:
        return list(self.free) + [REFUSE]

    def step(self, action: int) -> tuple[dict[str, Any], float, bool, dict[str, Any]]:
        if self.part_i >= len(self.parts):
            raise RuntimeError("episode already done")
        part = PART_CATALOG[self.parts[self.part_i]]
        diameter = self.diameters[self.part_i]
        from biospatial_os.mfg.policy import InsertPlan
        plan = InsertPlan("step", int(action), True)
        score = score_plan(plan, self.fixture, part, diameter, self.rng)
        reward = -0.05
        if action == REFUSE:
            self.assignments.append(REFUSE)
            reward = 0.0
        elif action not in self.free:
            reward = -1.0
            self.assignments.append(REFUSE)
            score = {**score, "success": False, "reason": "illegal"}
        else:
            self.free.remove(action)
            self.assignments.append(action)
            reward = 1.0 if score["success"] else -1.0
        self.last_scores.append(score)
        self.part_i += 1
        done = self.part_i >= len(self.parts)
        info = {**score, "action": action}
        if done:
            info["episode_success"] = self._episode_success()
        return self._obs(), reward, done, info

    def _episode_success(self) -> bool:
        """All non-refused inserts must succeed; at least one insert attempted
        OR a full refuse of an un-insertable batch is allowed only if every
        refused part would have failed every free pocket at decision time —
        v0: require every attempted insert succeeded and none perched/jammed.
        """
        attempted = [s for s, a in zip(self.last_scores, self.assignments) if a != REFUSE]
        if not attempted:
            return True  # empty cell / full refuse — safe, zero throughput
        return all(s.get("success") for s in attempted)

    def finalize(self, policy: str, seed: int,
                 transitions: list[Transition]) -> EpisodeRecord:
        success = self._episode_success()
        # Aggregate flags for tagging: any pose-pass/fixture-fail?
        pose_ok = all(s.get("pose_ok", True) for s in self.last_scores) if self.last_scores else True
        fixture_ok = all(
            (a == REFUSE) or s.get("fixture_ok", False)
            for s, a in zip(self.last_scores, self.assignments)
        ) if self.last_scores else True
        refused = any(a == REFUSE for a in self.assignments)
        # Pose-pass physics-fail if any attempted insert had pose_ok & not fixture_ok
        for s, a in zip(self.last_scores, self.assignments):
            if a != REFUSE and s.get("pose_ok") and not s.get("fixture_ok"):
                pose_ok = True
                fixture_ok = False
                break
        tag = tag_mfg_episode(fixture_ok=fixture_ok and success, pose_ok=pose_ok,
                              refused=refused and not success)
        if success and refused and not any(a != REFUSE for a in self.assignments):
            tag = FailureTag.REFUSED
        n_ok = sum(1 for s, a in zip(self.last_scores, self.assignments)
                   if a != REFUSE and s.get("success"))
        n_attempt = sum(1 for a in self.assignments if a != REFUSE)
        return EpisodeRecord(
            domain=Domain.MFG,
            episode_id=f"mfg-{seed}-{policy}",
            seed=seed,
            policy=policy,
            success=success,
            tag=tag,
            score={
                "insert_success_rate": n_ok / max(n_attempt, 1),
                "n_attempted": float(n_attempt),
                "n_refused": float(sum(1 for a in self.assignments if a == REFUSE)),
            },
            transitions=transitions,
            detail={
                "assignments": list(self.assignments),
                "parts": list(self.parts),
                "diameters": list(self.diameters),
                "reasons": [s.get("reason") for s in self.last_scores],
            },
        )


def rollout_heuristic(env: MfgInsertEnv, seed: int, policy_name: str) -> EpisodeRecord:
    obs = env.reset(seed)
    transitions: list[Transition] = []
    policy = POLICIES[policy_name]
    for _ in range(env.n_parts):
        part = PART_CATALOG[env.parts[env.part_i]]
        diameter = env.diameters[env.part_i]
        plan = policy(env.fixture, list(env.free), part, diameter, env.rng)
        action = int(plan.pocket_index)
        binned = env.binned_obs(obs)
        legal = set(env.legal_actions())
        if action not in legal:
            action = REFUSE
        obs, reward, done, info = env.step(action)
        transitions.append(Transition(
            obs=binned, action={"pocket": action}, reward=reward, done=done, info=info,
        ))
        if done:
            break
    return env.finalize(policy_name, seed, transitions)


def rollout_learned(env: MfgInsertEnv, seed: int, table_policy,
                    baseline_name: str = "generic_nearest") -> EpisodeRecord:
    obs = env.reset(seed)
    transitions: list[Transition] = []
    baseline = POLICIES[baseline_name]
    for _ in range(env.n_parts):
        part = PART_CATALOG[env.parts[env.part_i]]
        diameter = env.diameters[env.part_i]
        plan = baseline(env.fixture, list(env.free), part, diameter, env.rng)
        legal = env.legal_actions()
        candidates = [str(a) for a in legal]
        binned = env.binned_obs(obs)
        fallback = str(plan.pocket_index if plan.pocket_index in legal else REFUSE)
        choice = table_policy.prefer(binned, candidates, fallback=fallback)
        action = int(choice)
        obs, reward, done, info = env.step(action)
        transitions.append(Transition(
            obs=binned, action={"pocket": action}, reward=reward, done=done, info=info,
        ))
        if done:
            break
    return env.finalize("learned_tabular", seed, transitions)


def evaluate_mfg(rollout_fn: Callable[[MfgInsertEnv, int], EpisodeRecord],
                 n: int, seed0: int = 0) -> dict[str, float]:
    env = MfgInsertEnv()
    successes = 0
    lir = 0
    insert_rates: list[float] = []
    for i in range(n):
        ep = rollout_fn(env, seed0 + i)
        successes += int(ep.success)
        if ep.tag == FailureTag.POSE_PASS_PHYSICS_FAIL:
            lir += 1
        insert_rates.append(float(ep.score.get("insert_success_rate", 0.0)))
    return {
        "success_rate": successes / max(n, 1),
        "lir_rate": lir / max(n, 1),
        "insert_success_rate_mean": float(np.mean(insert_rates)) if insert_rates else 0.0,
    }
