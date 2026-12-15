"""Task id picks a point. IK carries the hand. A linear map may memorize the point.

Gates are fixed in ``biospatial_os/learning/wetlab_isaac_il.py`` before this
run. The student never receives the registered point. The hybrid does: if the
student is still outside 2 cm, IK finishes from the registered point.

The loose-pipette lift is a fixed joint with robot contacts off. It is not a
friction grasp.

    .venv-isaac\\Scripts\\python.exe experiments\\isaac_wetlab_learn.py
"""
from __future__ import annotations

import json
import os
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from biospatial_os.learning.wetlab_isaac_il import (  # noqa: E402
    TASKS,
    act,
    judge_drift,
    judge_hybrid,
    judge_lift,
    judge_student,
    one_hot,
    straight_samples,
    train_delta,
)

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "docs" / "benchmarks" / "2026-11-17" / "isaac_wetlab_learn"
GPU_CLAIMS = Path(os.environ.get("BIOSPATIAL_GPU_CLAIMS", str(Path.home() / "biospatial-gpu-claims")))
GPU_CLAIM = GPU_CLAIMS / "biospatial.json"


def _reserve_gpu() -> None:
    now = time.time()
    if GPU_CLAIMS.is_dir():
        for path in GPU_CLAIMS.glob("*.json"):
            if path.resolve() == GPU_CLAIM.resolve():
                continue
            try:
                rec = json.loads(path.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError):
                continue
            if float(rec.get("until", 0)) > now:
                raise SystemExit(f"GPU reserved by {path.name} until {rec.get('until')}")
    GPU_CLAIMS.mkdir(parents=True, exist_ok=True)
    payload = {
        "project": "biospatial",
        "priority": 10,
        "pid": os.getpid(),
        "until": int(now) + 5400,
        "note": "isaac wetlab learn",
    }
    GPU_CLAIM.write_text(json.dumps(payload, indent=2), encoding="utf-8")


def _release_gpu() -> None:
    GPU_CLAIM.unlink(missing_ok=True)


def _xy_drift(before: dict, after: dict) -> dict[str, float]:
    import numpy as np

    drift = {}
    for key, origin in before.items():
        if key not in after:
            continue
        drift[key] = float(np.linalg.norm(np.array(after[key][:2]) - np.array(origin[:2])))
    return drift


def _poses(world) -> dict[str, list[float]]:
    import numpy as np

    poses = {}
    for key in world.prim_paths:
        pos, _ = world.get_pose(key)
        if pos is None or not np.all(np.isfinite(pos)):
            raise RuntimeError(f"{key} has no finite pose")
        poses[key] = [float(v) for v in pos]
    return poses


def main() -> int:
    hour = datetime.now().hour
    if 6 <= hour < 11:
        print("urakarte holds the GPU from 06:30; not starting", flush=True)
        return 2
    _reserve_gpu()
    world = None
    try:
        report = _run(lambda built: _remember(built))
    finally:
        _release_gpu()
    return 0 if report.get("promoted") else 1


def _remember(world) -> None:
    global _WORLD
    _WORLD = world


_WORLD = None


def _run(_keep) -> dict:
    from biospatial_os.sim_isaac.app import boot

    boot(headless=True)
    import numpy as np

    from biospatial_os.learning.registry import LocalRegistry, default_registry_root
    from biospatial_os.learning.types import Domain
    from biospatial_os.motion.isaac_planner import (
        _attach,
        _down_R,
        _goto_joints,
        _set_robot_collision,
        detach,
        ee_position,
        move_to,
        set_fingers,
    )
    from biospatial_os.sim_isaac.wetlab_cell import (
        PLATE_GRASP_Z,
        WETLAB_HOME,
        build_wetlab_cell,
        grasp_point,
    )
    from biospatial_os.sim_isaac.world import FINGER_CLOSED

    OUT.mkdir(parents=True, exist_ok=True)
    t0 = time.perf_counter()
    world = build_wetlab_cell()
    offsets = {
        "pipette_p200": 0.05,
        "well_plate_0": PLATE_GRASP_Z + 0.05,
        "well_plate_2": PLATE_GRASP_Z + 0.05,
        "tip_p200_0": 0.05,
    }

    def home() -> None:
        # Joint-space return sweeps the deck and rolled the marker pen 5.9 cm.
        # Lift the hand first, then fold.
        hand = ee_position(world)
        if float(hand[2]) < 0.40:
            raised = np.array([float(hand[0]), float(hand[1]), 0.45])
            move_to(world, raised, _down_R(0.0), steps=40, max_rounds=2)
        _goto_joints(world, WETLAB_HOME, steps=80)

    def carry(point: np.ndarray) -> float:
        above = np.asarray(point, dtype=float) + np.array([0.0, 0.0, 0.18])
        move_to(world, above, _down_R(0.0), steps=60, max_rounds=3)
        move_to(world, point, _down_R(0.0), steps=80, max_rounds=4)
        return float(np.linalg.norm(ee_position(world) - np.asarray(point, dtype=float)))

    def target_of(key: str) -> np.ndarray:
        return grasp_point(world, key, offsets[key])

    settled = _poses(world)
    home_ee = ee_position(world).copy()
    rows_s: list[np.ndarray] = []
    rows_a: list[np.ndarray] = []
    expert_gaps = []
    registered: list[np.ndarray] = []

    for index, key in enumerate(TASKS):
        target = target_of(key)
        registered.append(target.copy())
        seen: list[np.ndarray] = []

        tick = {"n": 0}

        def hook(bucket: list[np.ndarray] = seen, clock: dict = tick) -> None:
            clock["n"] += 1
            if clock["n"] % 8 == 0:
                bucket.append(ee_position(world).copy())

        above = target + np.array([0.0, 0.0, 0.18])
        move_to(world, above, _down_R(0.0), steps=60, max_rounds=3, hook=hook)
        move_to(world, target, _down_R(0.0), steps=80, max_rounds=4, hook=hook)
        gap = float(np.linalg.norm(ee_position(world) - target))
        expert_gaps.append(gap)
        print(f"expert {key} gap_cm {gap * 100:.2f}", flush=True)
        for hand in seen[::8]:
            rows_s.append(np.concatenate([hand, one_hot(index)]))
            rows_a.append(target - hand)
        line_s, line_a = straight_samples(home_ee, target, index)
        rows_s.append(line_s)
        rows_a.append(line_a)
        home()

    after_expert = _poses(world)
    drift = _xy_drift(settled, after_expert)
    worst = max(drift, key=drift.get)
    drift_ok = judge_drift(drift[worst])
    print(f"drift worst {worst} cm {drift[worst] * 100:.2f}", flush=True)

    def _stack(rows: list[np.ndarray]) -> np.ndarray:
        return np.concatenate([
            row if row.ndim == 2 else row.reshape(1, -1) for row in rows
        ])

    states = _stack(rows_s)
    actions = _stack(rows_a)
    model = train_delta(states, actions)

    def propose(which, index: int) -> tuple[np.ndarray, list[np.ndarray]]:
        hand = home_ee.copy()
        seen_hands = [hand.copy()]
        for _ in range(40):
            hand = hand + act(which, hand, one_hot(index))
            seen_hands.append(hand.copy())
        return hand, seen_hands

    def student_carry(which) -> tuple[list[float], list[np.ndarray], list[np.ndarray]]:
        gaps = []
        fresh_s: list[np.ndarray] = []
        fresh_a: list[np.ndarray] = []
        for index, target in enumerate(registered):
            home()
            proposed, hands = propose(which, index)
            for hand in hands:
                fresh_s.append(np.concatenate([hand, one_hot(index)]))
                fresh_a.append(target - hand)
            carry(proposed)
            gap = float(np.linalg.norm(ee_position(world) - target))
            gaps.append(gap)
            print(f"student {TASKS[index]} gap_cm {gap * 100:.2f}", flush=True)
            home()
        return gaps, fresh_s, fresh_a

    first_gaps, extra_s, extra_a = student_carry(model)
    student = {**judge_student(first_gaps), "gaps_m": first_gaps}
    dagger = None
    if not student["pass"] and extra_s:
        states = np.concatenate([states, np.stack(extra_s)])
        actions = np.concatenate([actions, np.stack(extra_a)])
        model = train_delta(states, actions)
        dagger_gaps, _, _ = student_carry(model)
        dagger = {**judge_student(dagger_gaps), "gaps_m": dagger_gaps}
        print(f"dagger pass={dagger['pass']} mean_cm={dagger['mean_m'] * 100:.1f}", flush=True)

    hybrid_gaps = []
    for index, target in enumerate(registered):
        home()
        proposed, _ = propose(model, index)
        carry(proposed)
        gap = float(np.linalg.norm(ee_position(world) - target))
        if gap > 0.02:
            home()
            carry(target)
            gap = float(np.linalg.norm(ee_position(world) - target))
        hybrid_gaps.append(gap)
        print(f"hybrid {TASKS[index]} gap_cm {gap * 100:.2f}", flush=True)
        home()
    hybrid = {**judge_hybrid(hybrid_gaps), "gaps_m": hybrid_gaps}
    learned = dagger if dagger is not None else student

    home()
    lift = _lift_loose(world, ee_position, move_to, _down_R, _set_robot_collision,
                       set_fingers, _attach, detach, FINGER_CLOSED)
    print(f"lift dz_cm {lift['dz_m'] * 100:.2f} slip_cm {lift['slip_m'] * 100:.2f} "
          f"pass={lift['pass']}", flush=True)

    learned_pass = bool(learned["pass"])
    promoted = bool(drift_ok and learned_pass and hybrid["pass"] and lift["pass"])
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    cycle_id = f"isaac-learn-{stamp}"
    report = {
        "cycle_id": cycle_id,
        "promoted": promoted,
        "expert_gap_m": expert_gaps,
        "drift_m": drift,
        "drift_worst": worst,
        "drift_ok": drift_ok,
        "marker_before_m": settled.get("marker_pen"),
        "marker_after_m": after_expert.get("marker_pen"),
        "student": student,
        "dagger": dagger,
        "hybrid": hybrid,
        "lift": lift,
        "seconds": round(time.perf_counter() - t0, 1),
    }
    (OUT / "report.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    registry = LocalRegistry(default_registry_root())
    ref = registry.save_run(Domain.LAB, report, cycle_id=cycle_id)
    print(json.dumps({
        "promoted": report["promoted"],
        "drift_ok": drift_ok,
        "student_pass": learned_pass,
        "hybrid_pass": hybrid["pass"],
        "lift_pass": lift["pass"],
        "registry": ref.uri,
    }), flush=True)
    # Isaac's close() ends the process before main's finally runs.
    _release_gpu()
    world.disconnect()
    return report


def _lift_loose(world, ee_position, move_to, down_R, set_collision, set_fingers,
                attach, detach_fn, finger_closed) -> dict:
    import numpy as np

    key = "pipette_loose"
    before, _ = world.get_pose(key)
    before = np.asarray(before, dtype=float)
    # The centrifuge sits just north of this pipette, so a top-down hand stops
    # about 3 cm short. Come in from the south, and aim at the near surface.
    front_R = np.array([[1.0, 0.0, 0.0], [0.0, 0.0, 1.0], [0.0, -1.0, 0.0]])
    target = before + np.array([0.0, -0.03, 0.04])
    above = target + np.array([0.0, -0.16, 0.06])
    move_to(world, above, front_R, steps=80, max_rounds=4)
    prim = world.prim_paths[key]
    set_collision(world, prim, False)
    move_to(world, target, front_R, steps=100, max_rounds=6)
    reach = float(np.linalg.norm(ee_position(world) - target))
    slipped = {"dz_m": 0.0, "slip_m": 0.0, "reach_m": reach, "pass": False}
    if reach > 0.02:
        set_collision(world, prim, True)
        return slipped
    set_fingers(world, finger_closed, steps=40)
    body = world.bodies[key]
    constraint = attach(world, body)
    lift_to = ee_position(world) + np.array([0.0, 0.0, 0.10])
    move_to(world, lift_to, front_R, steps=60, max_rounds=3)
    after, _ = world.get_pose(key)
    after = np.asarray(after, dtype=float)
    dz = float(after[2] - before[2])
    slip = float(np.linalg.norm(after[:2] - before[:2]))
    detach_fn(world, constraint, body)
    return {
        "dz_m": dz,
        "slip_m": slip,
        "reach_m": reach,
        "pass": judge_lift(dz, slip),
    }


if __name__ == "__main__":
    raise SystemExit(main())
