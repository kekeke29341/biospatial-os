# Isaac Sim integration contract

This MVP runs on PyBullet, but every simulator-facing dependency goes through a
small set of swap points. An Isaac Sim backend replaces the `sim/` package and
nothing else — perception, motion, recovery, compliance, and the task-graph
parser consume only the contracts below.

> **Status (2026-09-05): implemented.** `sim_isaac/` (world, cameras, GL-exact
> matrices), `motion/isaac_planner.py` (Lula-IK closed-loop motion, fixed-joint
> grasp with contact suspension), `app/run_demo_isaac.py`, and
> `app/benchmark_isaac.py` target Isaac Sim 6.0 (pip, Python 3.12, RTX):
>
> ```powershell
> py -3.12 -m venv .venv-isaac
> .venv-isaac\Scripts\python.exe -m pip install "isaacsim[all,extscache]==6.0.1.0" `
>     --extra-index-url https://pypi.nvidia.com
> .venv-isaac\Scripts\python.exe scripts\isaac_probe.py          # verify APIs
> .venv-isaac\Scripts\python.exe -m biospatial_os.app.run_demo_isaac --headless --no-claude
> .venv-isaac\Scripts\python.exe -m biospatial_os.app.benchmark_isaac --episodes 10
> ```
>
> The simulator-independent layers take the backend by injection
> (`RecoveryAgent(..., planner_mod=...)`, `Orchestrator(..., planner_mod=...)`),
> and `interfaces/frame.py` + `motion/types.py` + `app/scoring.py` hold the
> shared contracts, so neither backend imports the other's physics engine.
>
> **Validated** on Isaac Sim 6.0.1 / RTX 4090 (2026-09-05): full stack 20/20
> randomized episodes, first-place success 20/20, pose error 1.75 mm XY /
> 0.2 mm z, ~8 s/episode; baseline reproduces the occlusion bias at 42.9 mm.
> Port lessons (annotator staleness, USD transform lag, PhysX stiffness) are
> recorded in `docs/findings.md` §9 — read them before touching the camera
> capture or grasp-attach code.

## 1. The `Frame` contract (`sim/cameras.py`)

Perception consumes `Frame` objects:

| field | type | semantics |
|---|---|---|
| `rgb` | `(H, W, 3) uint8` | color image |
| `depth` | `(H, W) float` | **non-linear OpenGL depth buffer in [0, 1]** (near/far mapped) |
| `seg` | `(H, W) int32` | per-pixel body id (instance segmentation) |
| `view_matrix` | flat 16 tuple | column-major world→camera (OpenGL convention) |
| `proj_matrix` | flat 16 tuple | column-major projection (OpenGL convention) |
| `width`, `height` | int | image size |

`perception/pointcloud.py` deprojects by inverting `proj @ view` from NDC, so an
Isaac `Camera` / replicator annotator adapter must either export matching
OpenGL-convention matrices or convert. If the Isaac camera exports *linear*
depth, convert with `perception.depth.linear_to_buffer(z, near, far)` before
filling `Frame.depth`.

`SimMaskDetector` interprets `seg & 0xFFFFFF` as the body id (PyBullet packing).
An Isaac adapter can subclass `Detector` directly instead and emit
`DetectedObject(label, mask, key, score)` from its own instance-id semantics —
that's the intended swap for Grounding DINO + SAM 2 anyway.

## 2. The `World` contract (`sim/world.py`)

Downstream layers use only:

- `world.bodies: dict[str, int]` — labware key → sim body id
- `world.body_to_labware: dict[int, tuple[str, str]]` — body id → (key, label)
- `world.specs: dict[str, LabwareSpec]` — geometry registry (`config.LABWARE`)
- `world.robot`, `world.arm_joints`, `world.finger_joints`, `world.ee_link`
- `world.step(n)`, `world.disconnect()`

## 3. Motion (`motion/planner.py`)

The planner calls PyBullet IK + joint position control. For Isaac, either:

- implement the same functions (`move_to`, `set_fingers`, `go_home`, `go_park`,
  `execute_pick`, `execute_place`, `ee_position`) against Isaac's articulation
  APIs (Lula/RMPflow or joint drives), or
- keep the waypoint scheme and swap only `_ik` / `_goto_joints`.

Two behaviors are load-bearing and must be preserved:

1. **`go_park`** must move the arm fully out of the perception camera's
   frustum-to-bench corridor. The pipeline's accuracy claims assume unoccluded
   snaps (look-then-move); see `experiments/` for the measured effect.
2. **`move_to` is closed-loop**: re-solve IK from the settled configuration
   until the EE is within `settle_tol` (5 mm default). Single-shot IK left
   up to 52 mm of steady-state error in PyBullet; Isaac controllers differ but
   the verify-and-refine loop should stay.

The grasp in PyBullet is a fixed constraint once aligned (`_attach`); on Isaac
use a rigid joint / surface gripper, or real finger friction if the asset
supports it. `GRASP_XY_TOLERANCE` (30 mm) is the alignment gate.

## 4. Labware (`sim/labware.py`)

`spawn_labware(spec, position, yaw)` creates one body from a `LabwareSpec`
(primitive box/cylinder, or `spec.mesh` if set — Isaac should load USD/OBJ
here). `sample_model_points(spec, n)` must keep returning an object-frame
surface cloud — BioPose-6D registers observations against it; it is simulator
independent (numpy only).

## 5. What must NOT leak simulator types

`perception/`, `recovery/`, `motion/execute.py`, `protocol/`, `compliance/`
import PyBullet only via the modules above (plus `p.getBasePositionAndOrientation`
ground-truth reads in `recovery/agent.py`'s fallback and `app/benchmark.py`'s
scoring — both take body ids from `world.bodies` and need an Isaac equivalent
for ground truth, e.g. `get_world_pose()` on the prim).

## 7. Wet-lab arm cell

The MuJoCo station in `sim_mujoco/lab_arm.py` has an Isaac twin at
`sim_isaac/wetlab_cell.py`: Franka base at the origin, the deck, centrifuge,
plate hotel, four well plates, racks, consumables, the welded pipette stand
(P20 / P200 / P1000 held fixed), loose tools, the reagent shelf, four P200
tips, and the liquid-deck tubes. Dynamic bodies that the MJCF places inside
each other are separated by 2 mm before PhysX starts, then the reach gate
checks that the four plates stayed put.

```powershell
.venv-isaac\Scripts\python.exe experiments\isaac_wetlab_reach.py
python experiments\isaac_wetlab_mlops.py
```

`isaac_wetlab_mlops.py` is the unattended pass: it boots the reach, scores
the report, and writes PROMOTE or HOLD under `artifacts/registry/runs/lab/`.
The process exit code is not the decision. Separation refuses a push that
would bury a body or step into another neighbor; a body wider than the gap
moves to the nearest free spot on the deck. On 2026-11-16 the cycle
`isaac-wetlab-20261116T134009Z` promoted: floor +0.60 cm, 46 bodies, plate
drift 0.001 cm, loose-body drift 0.03 cm (marker), reaches 1.79 / 1.12 /
0.10 / 0.06 cm.

Gates: bodies stay above the floor, the four plates and every other body
drift less than 2 cm in XY from that separated spawn, and the TCP comes
within 2 cm of the P200 grasp, a point 6 cm above `well_plate_0` and
`well_plate_2`, and a point 5 cm above `tip_p200_0`. The reference room,
plunger and ejector slides, and press-fit tip welds are still MuJoCo-only.

## 6. Validation

Port done = these pass unchanged:

```bash
pytest -q                                    # simulator-free unit tests
python -m biospatial_os.app.run_demo --headless --no-claude              # succeeds
python -m biospatial_os.app.run_demo --headless --no-claude --demo-retry # recovers
python -m biospatial_os.app.benchmark --episodes 10 --variant full       # ~100% success
python -m biospatial_os.app.benchmark --episodes 10 --variant baseline   # shows the occlusion failure
```
