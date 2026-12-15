# Room-scale mobile manipulation (PyBullet)

Goal: a robot that moves freely around the lab and runs experiments. This is
the first slice that actually *moves*: an omnidirectional base carrying the
Franka Panda drives across the 18 m x 14 m lab room under physics, finds
labware with its own camera, and moves it between stations.

```
python -m biospatial_os.app.run_mobile_demo --headless --no-claude
python -m biospatial_os.app.run_mobile_demo --task "go to the imaging bench" --no-claude
python experiments/run_mobile_bench.py --seeds 0-19 --workers 4 --out <json>
```

## What the robot knows / does not know

| Known a priori | Found by the robot |
|---|---|
| room geometry (occupancy grid built from the sim's AABBs) | exact labware pose (mast camera -> perception -> ICP) |
| which *station* an item lives on (inventory record) | where on that station it is (survey along the bench edges) |
| station names (`config.STATION_NAMES`) | dock pose (sampled around the observed target) |

Ground-truth poses are read **only after the run**, to score it.

## Pipeline

`instruction -> TaskGraph -> Orchestrator`, where the orchestrator has an
optional `mobility` hook (`nav.mobile_manipulation.MobileWorkcell`):

1. **pick X**: `mobility.approach(X)` — look up X's station, survey it from
   points along both long edges with the mast camera until X is perceived,
   compute dock candidates (`nav.docking`), drive there, re-perceive from the
   docked pose. Then the existing `RecoveryAgent` grasps (with retries).
2. **after grasp**: the arm goes to the tuck pose (`PANDA_TUCK`), the carried
   body is added to the robot's own-body set and excluded from the map.
3. **place on Y**: same approach for Y while holding, then the existing
   `planner.execute_place` + verification by fresh perception
   (`allow_cached=False`).
4. **navigate to station**: new `navigate` primitive (parser + schema).

## Navigation stack (`biospatial_os/nav/`)

| Module | Role |
|---|---|
| `occupancy.py` | grid from AABBs in a z band (0.05–1.90 m), inflation by robot radius, chamfer distance field |
| `global_planner.py` | 8-connected A* with clearance cost, no corner cutting, line-of-sight shortcut |
| `docking.py` | dock poses facing the target at 0.30–0.70 m reach from the arm mount, ranked by reach preference and clearance |
| `controller.py` | holonomic pure pursuit, accel-limited, 1.5 cm / 1.5° goal tolerance |
| `navigator.py` | executes plans; stall (<3 cm in 2 s) -> rebuild map + replan (max 3); **any contact with non-floor bodies fails the leg** |

The base (`sim/mobile_base.py`) is a box driven through a force-limited world
constraint, so walls and benches physically stop it — it never teleports
(`tests/test_mobile_manipulation.py::test_base_is_physically_blocked_by_wall`).

## Failure modes found and fixed while benchmarking

| Symptom | Cause | Fix |
|---|---|---|
| Runs hung for hours inside `getCameraImage` | A horizontal face exactly on the camera plane (clip-space w = 0) makes TinyRenderer loop forever; a partition 6.8 m away topped out at 1.10 m = nominal eye height | `RobotMastCamera.eye_height()` nudges the eye off every AABB face plane in the room (2 mm; 1e-5 m already suffices), and ducks under overhead shelves; the benchmark kills seeds past a wall limit and records them as failures |
| Contacts with bench equipment when docked | Old tuck put the hand 0.46 m ahead of the base centre (0.24 m past the bumper, over the bench) | New IK-derived tuck keeps every link within the nav radius, hand over the base (`test_tuck_pose_stays_inside_nav_footprint`) |
| Plate knocked a standing pipette while stowing | Pick retreat height (bench + 0.18 m) is below tall neighbours; the joint-space stow swept the payload through them | `MobilePlanner.lift_clear` raises the payload above everything within 0.30 m of the hand (under any shelf) before folding |
| Objects drifted into the aisles with the robot standing still (kimwipe dispenser 3.2 m, tube rack 3.0 m in 30 s) and the base hit them later | Instrument parts (buckets, slides, waste bins) spawned 10–38 cm inside their chassis' solid proxy box, and power/data cords (static colliders) ran through the chassis; the solver ejected them and the debris knocked bench items over | Parts and cords no longer collide with their own chassis (`instrument_parts._add`, `dress_instrument_cabling(chassis=)`); max drift over 30 s now 0.13 m (a welded part against a *neighbouring* instrument — layout overlap, still open) |
| `no_dock_pose` for a plate 0.43 m deep on the bench | Dock feasibility used the 0.35 m circle, keeping the base centre 0.41 m from the bench edge (reach 0.72 m needed) | Oriented-rectangle footprint for docking (`docking.footprint_free`); path ends at a circle-free pre-dock pose, last cm driven straight at constant heading |
| Base corner scraped the bench when leaving a dock | Turning toward the travel direction while still inside the circle band | `go_to` first backs straight out of the band at constant heading |
| The same seed passed in one run and failed in another | A fridge-door seed came from `hash(iid)`, salted per process (`PYTHONHASHSEED`), so the room differed between processes | `zlib.crc32` (`test_room_build_independent_of_python_hash_seed`) |
| Crash `IndexError` in the controller | Single-point path when already at the goal | `_carrot` handles it (`test_controller_single_point_path_only_turns`) |
| Lift check used ground truth when the camera lost the payload | Fallback in `RecoveryAgent._observe_lift_height` | Falls back to the gripper's object-detected flag instead (WP0 smoke still 20/20) |

## Results (2026-11-18, `mobile_bench_v5.json`, seeds 0–19, one code version)

| Metric | Value |
|---|---|
| Success (orchestrator OK **and** plate on centrifuge by GT **and** 0 nav contacts) | **16/20 = 0.80** (Wilson 95%: 0.58–0.92) |
| Runs with any contact while driving | 0/20 |
| Failures | 3 timeouts at 900 s (seeds 3, 4, 10 — cause not yet diagnosed), 1 "lost after docking" (seed 16) |
| Whole-run contacts | 16 runs touch the centrifuge itself during place (gripper/plate set-down); 1 run touches a neighbouring evaporator |

History: v1 hung (renderer), v3 12/20 before the docking/scene-stability fixes.

## Metrics

See the "Results" section below. Multi-seed bench records are kept in the private working copy.

## Known gaps (honest list)

* **Grasp is a fixed constraint.** The attach gate in `motion/planner.py`
  still checks the object's ground-truth position; a sensor-plausible check
  (finger gap + F/T) is not yet in place. The 80 mm Panda gripper is narrower
  than an 85.5 mm SBS plate footprint — the sim grasps across the short side.
* **Perception masks come from the simulator's segmentation buffer** (oracle
  detection); pose is estimated from depth + ICP, but detection is not learned.
* **Arm motion while docked is not collision-checked** against the bench and
  neighbours; it is only *monitored* (whole-run contact counter). The
  post-grasp lift-clear and the compact tuck remove the failures seen so
  far, but there is no motion planner (no RRT / swept-volume check).
* **No instrument operation**: the plate is placed *on* the centrifuge, the
  lid is not opened, nothing is loaded into a rotor.
* The occupancy map is built from simulator AABBs, not from a sensor (no
  SLAM / lidar yet).
