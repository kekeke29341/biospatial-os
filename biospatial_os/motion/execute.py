"""Orchestrator — runs a TaskGraph against the simulated bench.

For each motion primitive it drives the perceive -> pose(/tf) -> plan -> act ->
verify -> (retry) loop, threading the "currently held object" through pick/place.
Both pick *and* place are verified with a fresh perception snap (arm parked out
of view) and retried on failure. This is the MVP analogue of the decoupled ROS 2
node graph (parser -> perception -> motion), collapsed into one process.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from ..config import LABWARE, WORKSPACE
from ..interfaces.messages import LabwarePose, TaskGraph
from ..recovery.agent import GraspOutcome, RecoveryAgent

# Margin beyond the destination's footprint half-extent that still counts as
# "placed on the destination".
PLACE_XY_MARGIN = 0.02
# Gap left between the payload's bottom and the destination's top at release.
RELEASE_GAP = 0.015


@dataclass
class ExecutionResult:
    success: bool
    primitives: list[dict[str, Any]] = field(default_factory=list)


class Orchestrator:
    def __init__(self, world, perception, top_cam, audit, recovery: RecoveryAgent,
                 max_place_retries: int = 1, planner_mod=None, mobility=None):
        if planner_mod is None:  # default backend; injectable for other simulators
            from . import planner as planner_mod
        self.planner = planner_mod
        self.world = world
        self.perception = perception
        self.top_cam = top_cam
        self.audit = audit
        self.recovery = recovery
        self.max_place_retries = max_place_retries
        self._held: GraspOutcome | None = None
        # Optional mobile-base hook (nav.mobile_manipulation.MobileWorkcell):
        # locate + dock before pick/place, stow while carrying.
        self.mobility = mobility

    def _perceive(self, label: str, hook=None,
                  allow_cached: bool = True) -> LabwarePose | None:
        """Fresh perception snap for `label`, arm parked out of the camera view.

        With ``allow_cached=False`` a miss returns None instead of the last
        published /tf pose. Verification must use that mode: falling back to
        the cached (pre-grasp) pose would judge the place against where the
        object *used to be*.
        """
        if self.recovery.park_before_look:
            self.planner.go_park(self.world, hook=hook)
        for pose in self.perception.perceive(self.top_cam.snap()):
            if pose.label == label:
                return pose
        return self.perception.tf.lookup(label) if allow_cached else None

    def _spec_of(self, pose: LabwarePose | None):
        # Prefer the live world's spec: a room may register a key (e.g. a
        # catalog instrument) whose geometry differs from the canonical bench.
        if pose is None:
            return None
        specs = getattr(self.world, "specs", None) or {}
        if pose.key in specs:
            return specs[pose.key]
        return LABWARE.get(pose.key)

    def _release_height(self, dest: LabwarePose, held: GraspOutcome) -> float | None:
        """EE height that sets the payload down gently on top of the destination.

        The grasp attached the EE ~1 cm above the payload's top, so the payload
        bottom sits `height + 1 cm` below the EE. Lower until that bottom hovers
        `RELEASE_GAP` above the destination's top surface, then release.
        """
        dest_spec = self._spec_of(dest)
        held_spec = self._spec_of(held.pose) if held.pose else None
        if dest_spec is None or held_spec is None:
            return None
        dest_top = dest.translation[2] + dest_spec.size[2] / 2.0
        return dest_top + held_spec.size[2] + 0.01 + RELEASE_GAP

    def _verify_place(self, target_label: str, dest: LabwarePose,
                      hook=None) -> dict[str, Any]:
        """Re-perceive after release and judge whether the payload sits on the
        destination (closed perception loop for *place*, mirroring the grasp
        verification)."""
        placed = self._perceive(target_label, hook=hook, allow_cached=False)
        dest_spec = self._spec_of(dest)
        tol = PLACE_XY_MARGIN + (max(dest_spec.size[:2]) / 2.0 if dest_spec else 0.05)
        if placed is None:
            return {"verified": False, "reason": "target lost after release",
                    "xy_offset": None, "tolerance": tol}
        dx = placed.translation[0] - dest.translation[0]
        dy = placed.translation[1] - dest.translation[1]
        xy_offset = float((dx * dx + dy * dy) ** 0.5)
        # The payload must rest *on* the destination, i.e. clearly above the bench.
        min_z = WORKSPACE.table_height + (dest_spec.size[2] * 0.5 if dest_spec else 0.0)
        elevated = placed.translation[2] >= min_z
        return {"verified": xy_offset <= tol and elevated, "xy_offset": xy_offset,
                "tolerance": tol, "elevated": elevated,
                "placed_z": placed.translation[2]}

    def _run_place(self, prim, hook=None) -> dict[str, Any]:
        if self._held is None or not self._held.success:
            return {"kind": "place", "target": prim.target_label,
                    "success": False, "reason": "nothing held"}

        attempts = 0
        while True:
            # While holding, never swing to park for a look — a large joint-space
            # sweep with a payload risks flinging it. Static destination
            # equipment was already perceived (and published to /tf) during the
            # parked snap that preceded the grasp, so the cached pose is fresh.
            dest = self.perception.tf.lookup(prim.destination_label) \
                if prim.destination_label else None
            if dest is None:
                # Set the payload down where it is rather than carrying it around
                # attached (and with gripper contacts still suspended) forever.
                self.planner.detach(self.world, self._held.constraint_id,
                                    self._held.body, hook=hook)
                self.planner.go_home(self.world, hook=hook)
                self._held = None
                return {"kind": "place", "destination": prim.destination_label,
                        "success": False, "reason": "destination not found"}

            release_z = self._release_height(dest, self._held)
            self.planner.execute_place(self.world, dest, self._held.body,
                                  self._held.constraint_id, release_z=release_z,
                                  hook=hook)
            self._held = None
            attempts += 1

            verdict = self._verify_place(prim.target_label, dest, hook=hook)
            self.audit.log("place_verify", target=prim.target_label,
                           destination=prim.destination_label, attempt=attempts,
                           **verdict)
            if verdict["verified"]:
                self.audit.log("place", target=prim.target_label,
                               destination=prim.destination_label,
                               destination_xyz=list(dest.translation),
                               attempts=attempts)
                return {"kind": "place", "target": prim.target_label,
                        "destination": prim.destination_label,
                        "success": True, "attempts": attempts}
            if attempts > self.max_place_retries:
                return {"kind": "place", "target": prim.target_label,
                        "destination": prim.destination_label,
                        "success": False, "reason": "place verification failed",
                        "attempts": attempts}
            # Recover: the payload is somewhere on the bench — re-grasp and retry.
            outcome = self.recovery.grasp_with_retry(prim.target_label, hook=hook)
            if not outcome.success:
                return {"kind": "place", "target": prim.target_label,
                        "destination": prim.destination_label,
                        "success": False, "reason": "re-grasp for place retry failed",
                        "attempts": attempts}
            self._held = outcome

    def run(self, graph: TaskGraph, hook=None) -> ExecutionResult:
        results: list[dict[str, Any]] = []
        overall = True
        self.audit.log("protocol", instruction=graph.instruction, source=graph.source,
                       graph=graph.to_dict())

        for step in graph.steps:
            for prim in step.primitives:
                if prim.kind == "pick":
                    if self.mobility is not None:
                        a = self.mobility.approach(prim.target_label, holding=False, hook=hook)
                        results.append(a)
                        if not a["success"]:
                            overall = False
                            continue
                    outcome = self.recovery.grasp_with_retry(prim.target_label, hook=hook)
                    self._held = outcome if outcome.success else None
                    results.append({"kind": "pick", "target": prim.target_label,
                                    "success": outcome.success, "attempts": outcome.attempts})
                    overall = overall and outcome.success
                    if outcome.success and self.mobility is not None:
                        self.mobility.on_grasped(outcome.body, hook=hook)

                elif prim.kind == "place":
                    held_body = self._held.body if self._held is not None else None
                    if (self.mobility is not None and held_body is not None
                            and prim.destination_label):
                        a = self.mobility.approach(prim.destination_label, holding=True,
                                                   hook=hook)
                        results.append(a)
                        if not a["success"]:
                            overall = False
                            continue
                    r = self._run_place(prim, hook=hook)
                    results.append(r)
                    overall = overall and r["success"]
                    if self.mobility is not None:
                        self.mobility.on_released(held_body)

                elif prim.kind == "navigate":
                    if self.mobility is None:
                        r = {"kind": "navigate", "success": False,
                             "reason": "no mobile base"}
                    else:
                        r = self.mobility.goto_station(prim.destination_label, hook=hook)
                    results.append(r)
                    overall = overall and r["success"]

                elif prim.kind in ("home", "move"):
                    self.planner.go_home(self.world, hook=hook)
                    results.append({"kind": prim.kind, "success": True})

        self.audit.log("protocol_complete", success=overall)
        return ExecutionResult(success=overall, primitives=results)
