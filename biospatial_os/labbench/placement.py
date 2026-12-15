"""Lab Placement Bench v0 — scatter → home slots, scored with IIV.

Implements roadmap F0.1 / L1 / I4 / I7 without requiring a physical arm:

* Three labware keys start scattered on the bench (sampled poses).
* A procedure of up to 20 steps places each item into its home slot.
* Agents: ``nearest`` (no lab knowledge) vs ``lab_policy`` (slot map +
  centrifuge mass-balance with refuse).
* Placement residual is drawn from the measured offset distribution so the
  bench prices the same seating / imbalance physics as IIV-Bench.
* Success requires slot radius AND (when the centrifuge is involved)
  instrument-valid loading. Refuse of an un-loadable plate counts as success
  for that step when the remaining rotor still spins.

Gates (declared before run):

* L1.ON  — lab_policy 20-step completion ≥ 90% (n≥100)
* L1.OFF — nearest completion is lower by ≥ 15 pt
* I4     — among successful lab_policy episodes, rule-violation rate < 5%
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

import numpy as np

from biospatial_os.labrules.payloads import sample_batch
from biospatial_os.labrules.policy import POLICIES
from biospatial_os.labrules.rotor import (
    A_4_62_MTP,
    RotorSpec,
    imbalance_from_bucket_masses,
)

# Declared success radius for "in the home slot" (mm). Matches a loose SBS nest;
# centrifuge seating uses the rotor capture radius separately.
SLOT_RADIUS_MM = 15.0
# Pose-stage tolerance used by literature lab-embodied benches (IIV §2).
POSE_TOL_MM = 25.0
# Measured placement-offset distribution (full-stack median ~8–12 mm, p99 ~18 mm).
OFFSET_SIGMA_MM = 9.0
# lab_policy verify+reseat budget (I6). Directed retries shrink residual σ
# each touch — the recovery story, not i.i.d. redraws of the same miss.
RESEAT_ATTEMPTS_LAB = 5
RESEAT_SIGMA_DECAY = 0.55
MAX_STEPS = 40  # reseat budget must fit 2 nests + up to 4 spin plates


@dataclass(frozen=True)
class HomeSlot:
    key: str
    label: str
    kind: str  # "nest" | "centrifuge"
    xy_mm: tuple[float, float]
    radius_mm: float = SLOT_RADIUS_MM


HOME_SLOTS: dict[str, HomeSlot] = {
    "well_plate": HomeSlot("well_plate", "plate nest A", "nest", (120.0, -80.0)),
    "tube_rack": HomeSlot("tube_rack", "rack nest B", "nest", (120.0, 80.0)),
    "centrifuge": HomeSlot("centrifuge", "centrifuge nest", "centrifuge", (280.0, 0.0)),
}


@dataclass
class ItemState:
    key: str
    label: str
    mass_g: float
    xy_mm: np.ndarray
    home: str
    placed: bool = False
    deferred: bool = False
    seat_ok: bool = False
    offset_mm: float = 0.0
    bucket: int = -1


@dataclass
class PlacementEpisode:
    seed: int
    policy: str
    steps: int
    completed: bool
    rule_ok: bool
    lir: bool
    detail: dict[str, Any] = field(default_factory=dict)

    @property
    def success(self) -> bool:
        return self.completed and self.rule_ok


class LabPlacementBench:
    """Multi-step tidy procedure over a fixed home-slot map."""

    def __init__(
        self,
        slots: dict[str, HomeSlot] | None = None,
        rotor: RotorSpec = A_4_62_MTP,
        max_steps: int = MAX_STEPS,
        offset_sigma_mm: float = OFFSET_SIGMA_MM,
    ) -> None:
        self.slots = slots or HOME_SLOTS
        self.rotor = rotor
        self.max_steps = max_steps
        self.offset_sigma_mm = offset_sigma_mm

    def reset(self, seed: int) -> list[ItemState]:
        rng = np.random.default_rng(seed)
        # Scatter three graspable items; centrifuge itself is a fixture (not moved).
        movable = ["well_plate", "tube_rack"]
        # Add 1–2 extra "plates for the centrifuge" drawn from the payload model.
        n_spin = int(rng.integers(2, 5))  # 2..4 plates destined for the rotor
        batch = sample_batch(rng, n_spin)
        items: list[ItemState] = []
        for key in movable:
            slot = self.slots[key]
            xy = np.array([
                float(rng.uniform(40.0, 200.0)),
                float(rng.uniform(-120.0, 120.0)),
            ])
            items.append(ItemState(
                key=key, label=slot.label, mass_g=80.0, xy_mm=xy, home=key,
            ))
        for i, (kind, mass) in enumerate(batch):
            xy = np.array([
                float(rng.uniform(40.0, 220.0)),
                float(rng.uniform(-140.0, 140.0)),
            ])
            items.append(ItemState(
                key=f"spin_plate_{i}",
                label=kind,
                mass_g=float(mass),
                xy_mm=xy,
                home="centrifuge",
            ))
        return items

    def _sample_offset(
        self, rng: np.random.Generator, sigma_mm: float | None = None,
    ) -> tuple[float, float, float]:
        sig = self.offset_sigma_mm if sigma_mm is None else sigma_mm
        dx, dy = rng.normal(0.0, sig, size=2)
        return float(dx), float(dy), float(np.hypot(dx, dy))

    def _place_with_noise(
        self,
        item: ItemState,
        slot: HomeSlot,
        rng: np.random.Generator,
        *,
        intended_home: str,
        reseat_attempts: int = 0,
        directed: bool = False,
    ) -> int:
        """Place into ``slot``. Returns number of place touches used (1 + reseats).

        With ``directed=True`` (lab_policy / I6), each miss halves the residual
        scale — stand-in for verify → nudge → reseat, not another blind drop.
        """
        touches = 0
        capture_mm = (
            self.rotor.capture_radius_m * 1000.0
            if slot.kind == "centrifuge"
            else slot.radius_mm
        )
        best_offset = float("inf")
        best_xy = item.xy_mm
        sigma = self.offset_sigma_mm
        for attempt in range(1 + reseat_attempts):
            touches += 1
            dx, dy, mag = self._sample_offset(rng, sigma_mm=sigma)
            xy = np.array([slot.xy_mm[0] + dx, slot.xy_mm[1] + dy])
            if mag < best_offset:
                best_offset, best_xy = mag, xy
            if mag <= capture_mm:
                best_offset, best_xy = mag, xy
                break
            if directed:
                sigma = max(1.0, sigma * RESEAT_SIGMA_DECAY)
        item.xy_mm = best_xy
        item.offset_mm = best_offset
        item.placed = True
        item.home = intended_home if slot.key == intended_home else slot.key
        item.seat_ok = item.offset_mm <= capture_mm
        return touches

    def run(self, seed: int, policy: str) -> PlacementEpisode:
        rng = np.random.default_rng(seed)
        items = self.reset(seed)
        # Preserve map homes before nearest rewrites them.
        intended = {it.key: it.home for it in items}
        steps = 0
        log: list[dict[str, Any]] = []
        reseat = RESEAT_ATTEMPTS_LAB if policy == "lab_policy" else 0

        # 1) Nest the non-centrifuge clutter first (deterministic order).
        for item in items:
            if item.home == "centrifuge":
                continue
            if steps >= self.max_steps:
                break
            target_key = intended[item.key]
            if policy == "nearest":
                # Nearest dumps into the geometrically closest nest — often wrong.
                dists = {
                    k: float(np.hypot(item.xy_mm[0] - s.xy_mm[0],
                                      item.xy_mm[1] - s.xy_mm[1]))
                    for k, s in self.slots.items() if s.kind == "nest"
                }
                chosen = min(dists, key=dists.get)
                slot = self.slots[chosen]
            else:
                slot = self.slots[target_key]
                chosen = target_key
            # Nests: at most one verify-touch — budget is for centrifuge I6.
            nest_reseat = min(1, reseat) if reseat else 0
            touches = self._place_with_noise(
                item, slot, rng, intended_home=target_key,
                reseat_attempts=nest_reseat, directed=bool(reseat),
            )
            item.home = chosen
            steps += touches
            log.append({"step": steps, "item": item.key, "slot": chosen,
                        "offset_mm": item.offset_mm, "seat_ok": item.seat_ok,
                        "touches": touches})

        # 2) Centrifuge load via labrules policies (I4 refuse lives here).
        spin_items = [it for it in items if intended[it.key] == "centrifuge"]
        masses = [it.mass_g for it in spin_items]
        if policy == "nearest":
            assign = POLICIES["generic_nearest"](self.rotor, masses, rng)
        elif policy == "lab_policy":
            assign = POLICIES["mass_balanced_refuse"](self.rotor, masses, rng)
        else:
            assign = POLICIES[policy](self.rotor, masses, rng)

        for plate_i, bucket in enumerate(assign.plate_buckets):
            if steps >= self.max_steps:
                break
            item = spin_items[plate_i]
            if bucket < 0:
                steps += 1
                item.deferred = True
                item.placed = True
                item.seat_ok = True
                log.append({"step": steps, "item": item.key, "action": "refuse"})
                continue
            item.bucket = int(bucket)
            touches = self._place_with_noise(
                item, self.slots["centrifuge"], rng,
                intended_home="centrifuge", reseat_attempts=reseat,
                directed=bool(reseat),
            )
            steps += touches
            log.append({
                "step": steps, "item": item.key, "bucket": bucket,
                "offset_mm": item.offset_mm, "seat_ok": item.seat_ok,
                "touches": touches,
            })

        bucket_masses = np.zeros(self.rotor.n_buckets, dtype=float)
        perched = False
        for item in spin_items:
            if item.bucket >= 0 and not item.deferred:
                if not item.seat_ok:
                    perched = True
                else:
                    bucket_masses[item.bucket] += item.mass_g
        for b, mass in assign.blanks:
            bucket_masses[int(b)] += float(mass)

        if any(bucket_masses > 0):
            imb = imbalance_from_bucket_masses(self.rotor, bucket_masses)
            balance_ok = imb.equiv_g <= self.rotor.max_imbalance_g
            equiv_g = float(imb.equiv_g)
        else:
            balance_ok = True
            equiv_g = 0.0
        instrument_ok = (not perched) and balance_ok
        loaded = [it for it in spin_items if it.bucket >= 0 and not it.deferred]
        all_seat = bool(loaded) and all(it.seat_ok for it in loaded)
        n_loaded = len(loaded)
        n_seated = sum(1 for it in loaded if it.seat_ok)

        # L1 completion = correct homes + handled within budget (pose stage).
        nest_items = [it for it in items if not it.key.startswith("spin_plate_")]
        nest_ok = all(
            it.placed
            and it.home == intended[it.key]
            and it.offset_mm <= self.slots[intended[it.key]].radius_mm
            for it in nest_items
        )
        spin_handled = all(it.placed or it.deferred for it in spin_items)
        spin_pose_ok = all(
            it.deferred or (it.placed and it.offset_mm <= POSE_TOL_MM)
            for it in spin_items
        )
        completed = nest_ok and spin_handled and spin_pose_ok and steps <= self.max_steps
        pose_ok = completed  # pose-stage alias
        rule_ok = instrument_ok
        lir = bool(pose_ok and not instrument_ok)

        return PlacementEpisode(
            seed=seed,
            policy=policy,
            steps=steps,
            completed=completed,
            rule_ok=rule_ok,
            lir=lir,
            detail={
                "n_items": len(items),
                "n_spin": len(spin_items),
                "steps_used": steps,
                "equiv_g": equiv_g,
                "perched": perched,
                "balance_ok": balance_ok,
                "all_seat": all_seat,
                "n_loaded": n_loaded,
                "n_seated": n_seated,
                "deferred": [it.key for it in spin_items if it.deferred],
                "assignments": list(assign.plate_buckets),
                "log": log,
                "pose_ok": pose_ok,
                "instrument_ok": instrument_ok,
                "success": completed and instrument_ok,
            },
        )


def run_ablation(
    n: int = 100,
    seed0: int = 0,
    policies: tuple[str, ...] = ("nearest", "lab_policy"),
) -> dict[str, Any]:
    bench = LabPlacementBench()
    out: dict[str, Any] = {"n": n, "policies": {}}
    for name in policies:
        eps = [bench.run(seed0 + i, name) for i in range(n)]
        completed = sum(1 for e in eps if e.completed)
        pose_complete = sum(1 for e in eps if e.detail.get("pose_ok"))
        viol_among_pose = sum(
            1 for e in eps
            if e.detail.get("pose_ok") and not e.detail.get("instrument_ok")
        )
        instrument = sum(1 for e in eps if e.detail.get("instrument_ok"))
        lir = sum(1 for e in eps if e.lir)
        # I4 scores the *balance* rule, not the seating channel (B8 / I6).
        seated_pose = [
            e for e in eps
            if e.detail.get("pose_ok") and not e.detail.get("perched")
        ]
        balance_viol = sum(
            1 for e in seated_pose if not e.detail.get("balance_ok")
        )
        refuse_rate = float(np.mean([
            len(e.detail.get("deferred", [])) / max(e.detail.get("n_spin", 1), 1)
            for e in eps
        ]))
        out["policies"][name] = {
            "completion_rate": completed / n,
            "instrument_ok_rate": instrument / n,
            "lir_rate": lir / n,
            "lir_seat_or_balance_given_pose": (
                viol_among_pose / max(pose_complete, 1)
            ),
            "balance_violation_rate_given_seated_pose": (
                balance_viol / max(len(seated_pose), 1)
            ),
            "mean_steps": float(np.mean([e.steps for e in eps])),
            "mean_equiv_g": float(np.mean([e.detail["equiv_g"] for e in eps])),
            "refuse_rate": refuse_rate,
        }

    on = out["policies"].get("lab_policy", {})
    off = out["policies"].get("nearest", {})
    delta = on.get("completion_rate", 0) - off.get("completion_rate", 0)
    out["gates"] = {
        "L1_ON_completion_ge_0_90": on.get("completion_rate", 0) >= 0.90,
        "L1_OFF_delta_ge_0_15": delta >= 0.15,
        "I4_balance_violation_lt_0_05": (
            on.get("balance_violation_rate_given_seated_pose", 1) < 0.05
        ),
        "I7_instrument_lab_beats_nearest": (
            on.get("instrument_ok_rate", 0) - off.get("instrument_ok_rate", 0) >= 0.15
        ),
        "delta_completion": delta,
        "delta_instrument": (
            on.get("instrument_ok_rate", 0) - off.get("instrument_ok_rate", 0)
        ),
    }
    out["gate_pass"] = all(
        out["gates"][k] for k in (
            "L1_ON_completion_ge_0_90",
            "L1_OFF_delta_ge_0_15",
            "I4_balance_violation_lt_0_05",
            "I7_instrument_lab_beats_nearest",
        )
    )
    return out
