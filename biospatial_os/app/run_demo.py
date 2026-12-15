"""BioSpatial OS demo: natural language -> perceive -> pick & place -> verify.

Examples:
    python -m biospatial_os.app.run_demo --headless --record demo.mp4
    python -m biospatial_os.app.run_demo --gui --demo-retry
    python -m biospatial_os.app.run_demo --task "Pick up the PCR tube rack and place it into the centrifuge"
"""
from __future__ import annotations

import argparse
import json
import sys

import numpy as np
import pybullet as p

from ..compliance.audit import AuditLog
from ..config import TOP_DOWN_CAMERA, WORKSPACE, SIM
from ..motion.execute import Orchestrator
from ..perception.detect import SimMaskDetector
from ..perception.pipeline import SpatialPerception
from ..protocol import parser as protocol_parser
from ..recovery.agent import RecoveryAgent
from ..sim.cameras import TopDownCamera
from ..sim.world import build_world

DEFAULT_TASK = "Pick up the 96-well plate and place it into the centrifuge"


class Recorder:
    """Renders a cinematic perspective view every few sim steps for the demo video."""

    def __init__(self, every: int = 8, width: int = 640, height: int = 480):
        self.every = every
        self.width = width
        self.height = height
        self.frames: list[np.ndarray] = []
        self._n = 0
        self._proj = p.computeProjectionMatrixFOV(60.0, width / height, 0.05, 3.0)

    def hook(self) -> None:
        self._n += 1
        if self._n % self.every == 0:
            self.capture()

    def capture(self) -> None:
        cx, cy, _ = WORKSPACE.table_center
        view = p.computeViewMatrix(
            cameraEyePosition=[cx + 0.75, cy - 0.65, WORKSPACE.table_height + 0.65],
            cameraTargetPosition=[cx, cy, WORKSPACE.table_height + 0.05],
            cameraUpVector=[0, 0, 1])
        _, _, rgba, _, _ = p.getCameraImage(
            self.width, self.height, view, self._proj, renderer=p.ER_TINY_RENDERER)
        rgba = np.reshape(np.asarray(rgba, dtype=np.uint8), (self.height, self.width, 4))
        self.frames.append(rgba[:, :, :3].copy())

    def save(self, path: str, fps: int = 30) -> None:
        import imageio.v2 as imageio
        if not self.frames:
            self.capture()
        imageio.mimsave(path, self.frames, fps=fps)


def build_args(argv=None):
    ap = argparse.ArgumentParser(description="BioSpatial OS pick-and-place demo")
    ap.add_argument("--task", default=DEFAULT_TASK, help="natural language instruction")
    ap.add_argument("--gui", action="store_true", help="show the PyBullet GUI window")
    ap.add_argument("--headless", action="store_true", help="run without a window (default)")
    ap.add_argument("--record", metavar="PATH", help="write an MP4 of the run")
    ap.add_argument("--audit", metavar="PATH", default="audit_trail.jsonl",
                    help="append-only audit log path")
    ap.add_argument("--max-retries", type=int, default=2)
    ap.add_argument("--seed", type=int, default=SIM.seed)
    ap.add_argument("--no-claude", action="store_true",
                    help="force the offline rule-based parser")
    ap.add_argument("--demo-retry", action="store_true",
                    help="script a first-attempt miss to showcase the recovery loop")
    return ap.parse_args(argv)


def main(argv=None) -> int:
    args = build_args(argv)
    gui = args.gui and not args.headless

    # 1) Parse the natural-language protocol into a task graph.
    graph = protocol_parser.parse(args.task, prefer_claude=not args.no_claude)
    print(f"[parser] source={graph.source}")
    print(json.dumps(graph.to_dict(), indent=2))

    # 2) Build the world and the perception / recovery / orchestration stack.
    world = build_world(gui=gui, seed=args.seed)
    detector = SimMaskDetector(world.body_to_labware)
    rng = np.random.default_rng(args.seed)
    perception = SpatialPerception(detector, TOP_DOWN_CAMERA, rng=rng)
    top_cam = TopDownCamera()
    audit = AuditLog(args.audit)
    recovery = RecoveryAgent(world, perception, top_cam, audit,
                             max_retries=args.max_retries, perturb_first=args.demo_retry)
    orch = Orchestrator(world, perception, top_cam, audit, recovery)

    recorder = Recorder() if args.record else None
    hook = recorder.hook if recorder else None
    if recorder:
        recorder.capture()

    # 3) Execute.
    result = orch.run(graph, hook=hook)

    print("\n[execution]")
    for r in result.primitives:
        print("  ", r)
    print(f"[execution] overall success = {result.success}")
    print(f"[audit] {len(audit.events)} events -> {args.audit}")

    if recorder:
        recorder.capture()
        recorder.save(args.record)
        print(f"[record] wrote {len(recorder.frames)} frames -> {args.record}")

    world.disconnect()
    return 0 if result.success else 1


if __name__ == "__main__":
    sys.exit(main())
