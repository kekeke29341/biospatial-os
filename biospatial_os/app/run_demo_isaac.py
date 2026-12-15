"""BioSpatial OS demo on Isaac Sim — same task, same stack, Omniverse backend.

    .venv-isaac\\Scripts\\python.exe -m biospatial_os.app.run_demo_isaac --headless

The perception, recovery, orchestration, protocol, and compliance layers are
byte-identical to the PyBullet demo; only the world, cameras, and motion
backend differ (see docs/isaac-integration.md).
"""
from __future__ import annotations

import argparse
import json
import sys

DEFAULT_TASK = "Pick up the 96-well plate and place it into the centrifuge"


def build_args(argv=None):
    ap = argparse.ArgumentParser(description="BioSpatial OS demo (Isaac Sim)")
    ap.add_argument("--task", default=DEFAULT_TASK)
    ap.add_argument("--gui", action="store_true", help="run with the Isaac UI")
    ap.add_argument("--headless", action="store_true")
    ap.add_argument("--audit", default="audit_trail_isaac.jsonl")
    ap.add_argument("--record", metavar="PATH", help="write an MP4 of the run")
    ap.add_argument("--max-retries", type=int, default=2)
    ap.add_argument("--seed", type=int, default=7)
    ap.add_argument("--no-claude", action="store_true")
    ap.add_argument("--demo-retry", action="store_true")
    return ap.parse_args(argv)


def main(argv=None) -> int:
    args = build_args(argv)

    # Boot the Kit app before any isaacsim import (hard requirement).
    from ..sim_isaac.app import boot
    boot(headless=not args.gui)

    import numpy as np

    from ..compliance.audit import AuditLog
    from ..config import TOP_DOWN_CAMERA
    from ..motion import isaac_planner
    from ..motion.execute import Orchestrator
    from ..perception.detect import SimMaskDetector
    from ..perception.pipeline import SpatialPerception
    from ..protocol import parser as protocol_parser
    from ..recovery.agent import RecoveryAgent
    from ..sim_isaac.cameras import TopDownCamera
    from ..sim_isaac.world import build_world

    graph = protocol_parser.parse(args.task, prefer_claude=not args.no_claude)
    print(f"[parser] source={graph.source}")
    print(json.dumps(graph.to_dict(), indent=2))

    world = build_world(seed=args.seed)
    detector = SimMaskDetector(world.body_to_labware)
    perception = SpatialPerception(detector, TOP_DOWN_CAMERA,
                                   rng=np.random.default_rng(args.seed))
    top_cam = TopDownCamera(world)
    audit = AuditLog(args.audit)
    recovery = RecoveryAgent(world, perception, top_cam, audit,
                             max_retries=args.max_retries,
                             perturb_first=args.demo_retry,
                             planner_mod=isaac_planner)
    orch = Orchestrator(world, perception, top_cam, audit, recovery,
                        planner_mod=isaac_planner)

    hook = None
    recorder_frames: list = []
    if args.record:
        from ..config import CameraConfig, WORKSPACE
        from ..sim_isaac.cameras import IsaacCamera
        cine = IsaacCamera(world, CameraConfig(width=1280, height=720,
                                               fov=60.0, near=0.05, far=3.0),
                           prim_path="/World/cine_cam")
        cx, cy, _ = WORKSPACE.table_center
        from ..sim_isaac.glmath import camera_basis
        R = camera_basis((cx + 0.75, cy - 0.65, WORKSPACE.table_height + 0.65),
                         (cx, cy, WORKSPACE.table_height + 0.05), (0, 0, 1))
        from ..sim_isaac.cameras import _matrix_to_quat_wxyz
        cine.camera.set_world_pose(
            position=np.array([cx + 0.75, cy - 0.65, WORKSPACE.table_height + 0.65]),
            orientation=_matrix_to_quat_wxyz(R), camera_axes="usd")
        counter = {"n": 0}

        def hook():
            counter["n"] += 1
            if counter["n"] % 12 == 0:  # 20 fps of sim time
                frame = cine.capture_fast_rgb()
                if frame is not None:
                    recorder_frames.append(frame)

    result = orch.run(graph, hook=hook)

    print("\n[execution]")
    for r in result.primitives:
        print("  ", r)
    print(f"[execution] overall success = {result.success}")
    print(f"[audit] {len(audit.events)} events -> {args.audit}")

    if args.record and recorder_frames:
        import imageio.v2 as imageio
        imageio.mimsave(args.record, recorder_frames, fps=20)
        print(f"[record] wrote {len(recorder_frames)} frames -> {args.record}")

    world.disconnect()
    return 0 if result.success else 1


if __name__ == "__main__":
    sys.exit(main())
