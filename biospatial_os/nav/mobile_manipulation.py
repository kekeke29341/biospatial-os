"""Mobile manipulation glue: find things in the room, drive there, get in reach.

``MobileWorkcell`` is the optional ``mobility`` hook of the ``Orchestrator``.
Before a pick it locates the target (memory → otherwise survey the station the
inventory names, with the robot's own camera), docks the base so the target is
in arm reach, and re-perceives from the docked pose. After a grasp it stows the
arm in a carry posture and treats the payload as part of the robot for mapping.

Ground truth is never used for decisions here: poses come from perception
(``SpatialPerception`` → /tf); the inventory only names a station.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

import numpy as np

from ..interfaces.messages import LabwarePose
from .navigator import Navigator


class MobilePlanner:
    """``motion.planner`` with the look posture replaced for a mobile base.

    The bench planner's ``go_park`` swings the arm ~166° about its base so it
    leaves a ceiling camera's view. On the robot the camera rides on a mast
    and looks ahead of the arm, so that sweep is unnecessary — and on a docked
    base it swings the arm through neighbouring bench equipment. Here "park"
    means folding into the carry/tuck posture over the base footprint.
    """

    MAX_LIFT_Z = 1.10   # world z; Panda on a 0.30 m base top

    def __init__(self, base_planner, tuck_q: list[float]):
        self._p = base_planner
        self._tuck = list(tuck_q)

    def __getattr__(self, name):
        return getattr(self._p, name)

    def go_park(self, world, hook=None):
        self._p._goto_joints(world, self._tuck, hook=hook)

    def lift_clear(self, world, robot, hook=None) -> float:
        """Raise the tool straight up (orientation kept) until a held payload's
        underside clears everything within reach of the hand, staying under
        any overhead shelf. Run before folding into the carry posture: the
        pick's own retreat height (bench + 0.18 m) is below tall neighbours
        such as pipettes standing in a stand, which the payload would sweep
        through on the way to the tuck."""
        import pybullet as p
        pos, orn = p.getLinkState(world.robot, world.ee_link)[:2]
        ee_z = float(pos[2])
        drop = 0.05
        if robot.carried:
            drop = max(drop, ee_z - min(p.getAABB(b)[0][2] for b in robot.carried))
        z_clear, z_ceiling = robot.clear_height(pos[:2])
        target = max(ee_z, z_clear + drop)
        target = min(target, z_ceiling - 0.12,      # hand stays under the shelf
                     self.MAX_LIFT_Z)               # and within a sane reach
        if target > ee_z + 0.005:
            self._p.move_to(world, (pos[0], pos[1], target), orn, hook=hook)
        return target


@dataclass
class MobileWorkcell:
    navigator: Navigator
    perception: Any            # SpatialPerception
    camera: Any                # RobotMastCamera
    planner: Any               # motion.planner module
    world: Any
    stations: dict             # name -> Station (with .survey_points())
    inventory: dict[str, str]  # label -> station name
    audit: Any = None
    carry_q: list[float] | None = None
    log: list[dict] = field(default_factory=list)

    # ---- perception ---------------------------------------------------------
    def _look(self, label: str, holding: bool, hook=None) -> LabwarePose | None:
        if holding:
            self._stow(hook)          # never swing a payload out to park
        else:
            self.planner.go_park(self.world, hook=hook)
        for pose in self.perception.perceive(self.camera.snap()):
            if pose.label == label:
                return pose
        return None

    def _stow(self, hook=None) -> None:
        if self.carry_q is not None:
            self.planner._goto_joints(self.world, self.carry_q, hook=hook)

    # ---- public API ---------------------------------------------------------
    def locate(self, label: str, holding: bool = False, hook=None) -> LabwarePose | None:
        """Find ``label`` with the on-board camera: last known pose first, else
        survey the inventory station point by point."""
        known = self.perception.tf.lookup(label)
        if known is not None:
            r = self.navigator.dock_at(np.asarray(known.translation[:2]), hook=hook)
            if r.success:
                pose = self._look(label, holding, hook)
                if pose is not None:
                    return pose
        station = self.stations.get(self.inventory.get(label, ""))
        if station is None:
            self._log("locate", label=label, found=False, reason="no inventory station")
            return None
        for i, pt in enumerate(station.survey_points()):
            r = self.navigator.dock_at(pt, hook=hook)
            if not r.success:
                continue
            pose = self._look(label, holding, hook)
            if pose is not None:
                self._log("locate", label=label, found=True, station=station.name,
                          views=i + 1, xyz=[float(v) for v in pose.translation])
                return pose
        self._log("locate", label=label, found=False, station=station.name,
                  reason="not seen on survey")
        return None

    def approach(self, label: str, holding: bool = False, hook=None) -> dict:
        """Locate ``label`` and dock so it is in reach; refresh its pose from
        the docked view (published to /tf for the motion layer)."""
        pose = self.locate(label, holding=holding, hook=hook)
        if pose is None:
            return {"kind": "approach", "target": label, "success": False,
                    "reason": "not found"}
        r = self.navigator.dock_at(np.asarray(pose.translation[:2]), hook=hook)
        if not r.success:
            return {"kind": "approach", "target": label, "success": False,
                    "reason": f"dock failed: {r.reason}", "nav": _brief(r)}
        refreshed = self._look(label, holding, hook)
        ok = refreshed is not None
        out = {"kind": "approach", "target": label, "success": ok, "nav": _brief(r)}
        if not ok:
            out["reason"] = "lost after docking"
        self._log("approach", **out)
        return out

    def goto_station(self, name: str, hook=None) -> dict:
        st = self.stations.get(name)
        if st is None:
            return {"kind": "navigate", "destination": name, "success": False,
                    "reason": "unknown station"}
        r = self.navigator.dock_at(st.center_xy, hook=hook)
        return {"kind": "navigate", "destination": name, "success": r.success,
                "nav": _brief(r), **({} if r.success else {"reason": r.reason})}

    def on_grasped(self, body: int, hook=None) -> None:
        """Payload is now part of the robot: stow, and drop it from the map."""
        self.navigator.extra_exclude.add(int(body))
        self.navigator.robot.carried.add(int(body))
        if hasattr(self.planner, "lift_clear"):
            z = self.planner.lift_clear(self.world, self.navigator.robot, hook=hook)
            self._log("lift_clear", ee_z=round(float(z), 3))
        self._stow(hook)
        self.navigator.rebuild_map()

    def on_released(self, body: int | None) -> None:
        if body is None:
            return
        self.navigator.extra_exclude.discard(int(body))
        self.navigator.robot.carried.discard(int(body))
        self.navigator.rebuild_map()

    def _log(self, event: str, **fields) -> None:
        self.log.append({"event": event, **fields})
        if self.audit is not None:
            self.audit.log(f"mobile_{event}", **fields)


def _brief(r) -> dict:
    return {"path_m": round(r.path_length_m, 3), "time_s": round(r.sim_time_s, 2),
            "err_xy_m": round(r.final_err_xy_m, 4), "contacts": r.collision_steps,
            "replans": r.replans, "min_clearance_m": round(r.min_clearance_m, 3)}
