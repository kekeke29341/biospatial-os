"""Room-scale mobile manipulation demo.

instruction -> task graph -> (locate on station with on-board camera -> dock ->
grasp -> stow -> drive across the lab -> locate destination -> dock -> place ->
verify) with a hash-chained audit log.

    python -m biospatial_os.app.run_mobile_demo --headless --no-claude
    python -m biospatial_os.app.run_mobile_demo --task "go to the imaging bench"

The robot only knows which *station* each item lives on (an inventory record);
it finds exact poses with its own mast camera. The base is driven under
physics; contacts with anything but the floor are counted and fail the nav leg.
"""
from __future__ import annotations

import argparse
import json
import sys

import numpy as np
import pybullet as p

from ..compliance.audit import AuditLog
from ..config import SIM, TOP_DOWN_CAMERA
from ..motion import planner
from ..motion.execute import Orchestrator
from ..nav.mobile_manipulation import MobilePlanner, MobileWorkcell
from ..nav.navigator import Navigator
from ..nav.occupancy import from_pybullet
from ..perception.detect import SimMaskDetector
from ..perception.pipeline import SpatialPerception
from ..protocol import parser as protocol_parser
from ..recovery.agent import RecoveryAgent
from ..sim.mobile_base import PANDA_TUCK, RobotMastCamera
from ..sim.mobile_lab import ROOM_BOUNDS, build_mobile_lab

DEFAULT_TASK = "Take the 96-well plate to the centrifuge"


def build_args(argv=None):
    ap = argparse.ArgumentParser(description="BioSpatial mobile manipulation demo")
    ap.add_argument("--task", default=DEFAULT_TASK)
    ap.add_argument("--gui", action="store_true")
    ap.add_argument("--headless", action="store_true")
    ap.add_argument("--seed", type=int, default=SIM.seed)
    ap.add_argument("--audit", default="audit_mobile.jsonl")
    ap.add_argument("--no-claude", action="store_true")
    ap.add_argument("--no-instruments", action="store_true",
                    help="omit catalog instruments (fewer obstacles)")
    ap.add_argument("--clutter", action="store_true", help="scatter bench consumables")
    ap.add_argument("--json", metavar="PATH", help="write a run summary JSON")
    return ap.parse_args(argv)


def build_stack(lab, audit, seed: int):
    w = lab.world
    detector = SimMaskDetector(w.body_to_labware)
    perception = SpatialPerception(detector, TOP_DOWN_CAMERA, rng=np.random.default_rng(seed))
    cam = RobotMastCamera(lab.robot)
    nav = Navigator(lab.robot, ROOM_BOUNDS, dt=SIM.timestep, step=p.stepSimulation,
                    map_builder=lambda ex: from_pybullet(ROOM_BOUNDS, exclude=ex),
                    audit=audit)
    mplanner = MobilePlanner(planner, PANDA_TUCK)
    recovery = RecoveryAgent(w, perception, cam, audit, max_retries=2, planner_mod=mplanner)
    mobility = MobileWorkcell(navigator=nav, perception=perception, camera=cam,
                              planner=mplanner, world=w, stations=lab.stations,
                              inventory=lab.inventory, audit=audit, carry_q=PANDA_TUCK)
    orch = Orchestrator(w, perception, cam, audit, recovery, planner_mod=mplanner,
                        mobility=mobility)
    return orch, nav, mobility


def main(argv=None) -> int:
    args = build_args(argv)
    gui = args.gui and not args.headless
    graph = protocol_parser.parse(args.task, prefer_claude=not args.no_claude)
    print(f"[parser] source={graph.source}")
    print(json.dumps(graph.to_dict(), indent=2))

    lab = build_mobile_lab(seed=args.seed, gui=gui, instruments=not args.no_instruments,
                           bench_clutter=args.clutter)
    audit = AuditLog(args.audit)
    orch, nav, mobility = build_stack(lab, audit, args.seed)

    # Whole-run contact monitor (navigation *and* manipulation). Contacts with
    # the task payloads are expected (grasp, set-down); anything else the
    # robot touches is a collision.
    payloads = {lab.world.bodies[k] for k in ("well_plate", "tube_rack", "tip_rack")
                if k in lab.world.bodies}
    monitor = {"steps": 0, "bodies": set()}

    def hook():
        cs = lab.robot.contacts(ignore=payloads)
        if cs:
            monitor["steps"] += 1
            monitor["bodies"].update(int(b) for _, b in cs)

    result = orch.run(graph, hook=hook)

    # Ground truth is used only *after* the run, for scoring.
    summary = {
        "task": args.task, "seed": args.seed, "success": result.success,
        "primitives": result.primitives,
        "nav_contact_steps": lab.robot.collision_steps,
        "run_contact_steps": monitor["steps"],
        "run_contact_bodies": sorted(monitor["bodies"]),
    }
    for label_key in ("well_plate", "tube_rack", "centrifuge"):
        gt = lab.world.get_pose(label_key)
        if gt is not None:
            summary.setdefault("final_gt_xyz", {})[label_key] = [round(float(v), 4) for v in gt[0]]
    print("\n[execution]")
    for r in result.primitives:
        print("  ", r)
    print(f"[execution] overall success = {result.success}  "
          f"contact steps: nav={lab.robot.collision_steps} whole-run={monitor['steps']} "
          f"bodies={sorted(monitor['bodies'])}")
    if args.json:
        with open(args.json, "w", encoding="utf-8") as fh:
            json.dump(summary, fh, indent=2, default=float)
    lab.world.disconnect()
    return 0 if result.success else 1


if __name__ == "__main__":
    sys.exit(main())
