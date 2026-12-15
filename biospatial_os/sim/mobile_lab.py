"""Wet-lab suite set up for the mobile manipulator.

Builds the multi-bay ``lab_room`` (walls, corridors, benches, instruments as
obstacles) without the bench-mounted Franka, places the canonical task labware,
and spawns the mobile manipulator in the main corridor.

What the robot is given up front (``MobileLab.inventory``) is only *which
station* each item lives on — the kind of record a lab inventory/LIMS holds.
Exact poses are not given: the robot searches the station with its own mast
camera and docks against what it perceives.
"""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
import pybullet as p

from ..config import LABWARE, WORKSPACE
from .lab_room import LabRoom, build_lab_room
from .labware import spawn_labware
from .mobile_base import MobileManipulator, spawn_mobile_manipulator

ROOM_BOUNDS = (0.0, 18.0, 0.0, 14.0)
START_POSE = (2.0, 2.9, 0.0)   # main corridor, facing +x

# bench body key in room_bodies -> human station name
STATION_BENCHES = {
    "prep_bench": "prep bench",
    "instr_bench": "instrument bench",
    "imaging_bench": "imaging bench",
    "support_bench": "support bench",
}


@dataclass
class Station:
    name: str
    body: int
    lo: tuple[float, float, float]
    hi: tuple[float, float, float]

    @property
    def center_xy(self) -> np.ndarray:
        return np.array([(self.lo[0] + self.hi[0]) / 2, (self.lo[1] + self.hi[1]) / 2])

    def survey_points(self, spacing: float = 0.8, inset: float = 0.30,
                      edge_inset: float = 0.20) -> list[np.ndarray]:
        """Look-at points along both long edges of the bench top (``edge_inset``
        in from each edge). Points on a side the base cannot reach (wall, shelf)
        simply have no dock pose and are skipped by the caller."""
        lx, ly = self.hi[0] - self.lo[0], self.hi[1] - self.lo[1]
        if lx >= ly:
            xs = np.arange(self.lo[0] + inset, self.hi[0] - inset + 1e-9, spacing)
            rows = (self.lo[1] + edge_inset, self.hi[1] - edge_inset)
            return [np.array([x, y]) for y in rows for x in xs]
        ys = np.arange(self.lo[1] + inset, self.hi[1] - inset + 1e-9, spacing)
        cols = (self.lo[0] + edge_inset, self.hi[0] - edge_inset)
        return [np.array([x, y]) for x in cols for y in ys]


@dataclass
class MobileLab:
    world: LabRoom
    robot: MobileManipulator
    stations: dict[str, Station]
    inventory: dict[str, str]                 # labware label -> station name
    floor_ids: set[int] = field(default_factory=set)


def _free_spot_on(station: Station, half_xy, rng, tries: int = 200,
                  margin: float = 0.05) -> np.ndarray | None:
    """Random xy on the bench top whose footprint overlaps no other body."""
    top = station.hi[2]
    for _ in range(tries):
        x = rng.uniform(station.lo[0] + half_xy[0] + 0.3, station.hi[0] - half_xy[0] - 0.3)
        y = rng.uniform(station.lo[1] + half_xy[1] + 0.12, station.lo[1] + 0.45)
        lo = [x - half_xy[0] - margin, y - half_xy[1] - margin, top + 0.005]
        hi = [x + half_xy[0] + margin, y + half_xy[1] + margin, top + 0.30]
        hits = [b for b, _ in (p.getOverlappingObjects(lo, hi) or []) if b != station.body]
        if not hits:
            return np.array([x, y])
    return None


def build_mobile_lab(seed: int = 7, gui: bool = False, *, instruments: bool = True,
                     bench_clutter: bool = False,
                     payloads: tuple[str, ...] = ("well_plate", "tube_rack"),
                     start_pose=START_POSE) -> MobileLab:
    w = build_lab_room(gui=gui, seed=seed, movable_keys=list(payloads),
                       place_instruments=instruments, fixed_arm=False,
                       bench_clutter=bench_clutter)
    rng = np.random.default_rng(seed + 1000)
    stations: dict[str, Station] = {}
    for key, name in STATION_BENCHES.items():
        body = w.room_bodies.get(key)
        if body is None:
            continue
        lo, hi = p.getAABB(body)
        stations[name] = Station(name, body, tuple(lo), tuple(hi))

    # Canonical (task-gated) centrifuge on the instrument bench. The catalog
    # instrument alias is dropped so perception/geometry use one spec.
    if "centrifuge" in w.bodies:
        old = w.bodies.pop("centrifuge")
        if w.body_to_labware.get(old, ("",))[0] == "centrifuge":
            iid = "centrifuge_benchtop_4bucket"
            w.body_to_labware[old] = (iid, w.specs.get(iid).label if iid in w.specs else iid)
        w.specs.pop("centrifuge", None)
    spec = LABWARE["centrifuge"]
    st = stations["instrument bench"]
    xy = _free_spot_on(st, (spec.size[0] / 2, spec.size[1] / 2), rng)
    if xy is None:
        raise RuntimeError("no free spot for the centrifuge on the instrument bench")
    z = WORKSPACE.table_height + spec.size[2] / 2 + 0.001
    body = spawn_labware(spec, (float(xy[0]), float(xy[1]), z), yaw=0.0)
    w.bodies["centrifuge"] = body
    w.body_to_labware[body] = ("centrifuge", spec.label)
    w.specs["centrifuge"] = spec

    floor_ids = {w.plane}
    if "floor" in w.room_bodies:
        floor_ids.add(w.room_bodies["floor"])
    robot = spawn_mobile_manipulator(start_pose[:2], start_pose[2], floor_ids=floor_ids)
    w.robot = robot.arm
    for _ in range(120):
        p.stepSimulation()

    inventory = {LABWARE[k].label: "prep bench" for k in payloads}
    inventory[spec.label] = "instrument bench"
    return MobileLab(world=w, robot=robot, stations=stations, inventory=inventory,
                     floor_ids=floor_ids)
