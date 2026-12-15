"""Multi-seed benchmark for room-scale mobile manipulation.

Each seed re-randomises labware placement on the prep bench and the centrifuge
spot on the instrument bench; the robot starts in the main corridor. A run is
a success only if, scored from ground truth *after* the run:

* the orchestrator reports success,
* the plate rests on the centrifuge (xy within 6 cm, above its top),
* the robot made no contact with anything but the floor while driving.

Whole-run contacts (incl. arm motion while docked) are reported separately.

    python experiments/run_mobile_bench.py --seeds 0-19 --workers 4 \
        --out docs/benchmarks/2026-11-17/mobile_bench.json
"""
from __future__ import annotations

import argparse
import json
import math
import multiprocessing as mp
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

TASK = "Take the 96-well plate to the centrifuge"


def run_one(seed: int, instruments: bool = True) -> dict:
    import numpy as np

    from biospatial_os.app.run_mobile_demo import build_stack
    from biospatial_os.compliance.audit import AuditLog
    from biospatial_os.protocol import parser
    from biospatial_os.sim.mobile_lab import build_mobile_lab

    t0 = time.time()
    lab = build_mobile_lab(seed=seed, instruments=instruments)
    try:
        audit = AuditLog(None)
        orch, nav, mob = build_stack(lab, audit, seed)
        payloads = {lab.world.bodies[k] for k in ("well_plate", "tube_rack") if k in lab.world.bodies}
        mon = {"steps": 0, "bodies": set()}

        def hook():
            cs = lab.robot.contacts(ignore=payloads)
            if cs:
                mon["steps"] += 1
                mon["bodies"].update(int(b) for _, b in cs)

        graph = parser.parse(TASK, prefer_claude=False)
        res = orch.run(graph, hook=hook)
        plate = lab.world.get_pose("well_plate")[0]
        cfg = lab.world.get_pose("centrifuge")[0]
        on_top = bool(np.linalg.norm(plate[:2] - cfg[:2]) < 0.06 and plate[2] > cfg[2])
        navs = [e for e in audit.events if e.get("event") == "nav_goto"]
        names = {v: k for k, v in lab.world.room_bodies.items()}
        names.update({v: k for k, v in lab.world.bodies.items()})
        out = {
            "seed": seed,
            "orchestrator_success": res.success,
            "plate_on_centrifuge_gt": on_top,
            "nav_contact_steps": lab.robot.collision_steps,
            "run_contact_steps": mon["steps"],
            "run_contact_bodies": sorted(names.get(b, str(b)) for b in mon["bodies"]),
            "success": bool(res.success and on_top and lab.robot.collision_steps == 0),
            "n_nav_legs": len(navs),
            "drive_m": round(sum(e.get("path_length_m", 0.0) for e in navs
                                 if e.get("success")), 2),
            "sim_drive_s": round(sum(e.get("sim_time_s", 0.0) for e in navs), 1),
            "primitives": res.primitives,
            "wall_s": round(time.time() - t0, 1),
        }
        return json.loads(json.dumps(out, default=float))
    except Exception as exc:  # a crash is a failure, recorded not hidden
        return {"seed": seed, "success": False, "error": repr(exc),
                "wall_s": round(time.time() - t0, 1)}
    finally:
        lab.world.disconnect()


def _wilson(k: int, n: int, z: float = 1.96) -> tuple[float, float]:
    if n == 0:
        return (0.0, 1.0)
    ph = k / n
    d = 1 + z * z / n
    c = (ph + z * z / (2 * n)) / d
    h = z * math.sqrt(ph * (1 - ph) / n + z * z / (4 * n * n)) / d
    return (max(0.0, c - h), min(1.0, c + h))


def _parse_seeds(s: str) -> list[int]:
    if "-" in s:
        a, b = s.split("-")
        return list(range(int(a), int(b) + 1))
    return [int(x) for x in s.split(",")]


def _child(seed: int, instruments: bool, q) -> None:
    q.put(run_one(seed, instruments))


def run_seeds(seeds: list[int], workers: int, instruments: bool,
              timeout_s: float) -> list[dict]:
    """One process per seed, at most ``workers`` at a time. A seed that
    exceeds ``timeout_s`` (e.g. a renderer hang inside C code, which no
    in-process timer can interrupt) is killed and recorded as a failure."""
    ctx = mp.get_context("fork" if sys.platform != "win32" else "spawn")
    pending = list(seeds)
    running: dict[int, tuple] = {}
    results: dict[int, dict] = {}
    while pending or running:
        while pending and len(running) < workers:
            s = pending.pop(0)
            q = ctx.Queue()
            proc = ctx.Process(target=_child, args=(s, instruments, q))
            proc.start()
            running[s] = (proc, q, time.time())
        for s, (proc, q, t0) in list(running.items()):
            if not q.empty():
                results[s] = q.get()
                proc.join(5)
                del running[s]
            elif not proc.is_alive():
                results[s] = {"seed": s, "success": False,
                              "error": f"worker exited with code {proc.exitcode}",
                              "wall_s": round(time.time() - t0, 1)}
                del running[s]
            elif time.time() - t0 > timeout_s:
                proc.kill()
                proc.join(5)
                results[s] = {"seed": s, "success": False,
                              "error": f"timeout after {timeout_s:.0f}s",
                              "wall_s": round(time.time() - t0, 1)}
                del running[s]
            else:
                continue
            r = results[s]
            print(f"[seed {s}] {'OK' if r['success'] else 'FAIL'} {r.get('wall_s')}s "
                  f"{r.get('error', '')}", flush=True)
        time.sleep(0.5)
    return [results[s] for s in seeds]


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--seeds", default="0-9")
    ap.add_argument("--workers", type=int, default=2)
    ap.add_argument("--timeout", type=float, default=900.0, help="per-seed wall limit (s)")
    ap.add_argument("--no-instruments", action="store_true")
    ap.add_argument("--out", default=None)
    args = ap.parse_args(argv)
    seeds = _parse_seeds(args.seeds)
    runs = run_seeds(seeds, args.workers, not args.no_instruments, args.timeout)
    k = sum(r["success"] for r in runs)
    lo, hi = _wilson(k, len(runs))
    summary = {
        "task": TASK, "n": len(runs), "successes": k,
        "success_rate": k / len(runs), "wilson95": [round(lo, 3), round(hi, 3)],
        "orchestrator_success": sum(bool(r.get("orchestrator_success")) for r in runs),
        "plate_on_centrifuge_gt": sum(bool(r.get("plate_on_centrifuge_gt")) for r in runs),
        "runs_with_nav_contact": sum(r.get("nav_contact_steps", 0) > 0 for r in runs),
        "runs_with_any_contact": sum(r.get("run_contact_steps", 0) > 0 for r in runs),
        "errors": sum("error" in r for r in runs),
        "timeouts": sum("timeout" in str(r.get("error", "")) for r in runs),
        "runs": runs,
    }
    print(json.dumps({k: v for k, v in summary.items() if k != "runs"}, indent=2))
    for r in runs:
        print(r["seed"], "OK " if r["success"] else "FAIL",
              r.get("error") or [(x.get("kind"), x.get("success"), x.get("reason")) for x in r.get("primitives", [])],
              "contacts:", r.get("run_contact_bodies"))
    if args.out:
        Path(args.out).parent.mkdir(parents=True, exist_ok=True)
        Path(args.out).write_text(json.dumps(summary, indent=2), encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
