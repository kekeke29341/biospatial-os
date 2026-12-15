# MuJoCo 4 / Studio integration

2026-11-10. MuJoCo is the third instrument-adjudication engine after the
analytic models and Isaac PhysX. It does **not** yet replace the Franka
pick/place backends (`sim/`, `sim_isaac/`).

## Why MuJoCo here

- MuJoCo 4.0 (2026-11-06) ships Studio (Filament + Dear ImGui + browser),
  speculative contacts, and `mujoco-menagerie`.
- IIV / manufacturing gates need a CPU-cheap physics twin that does not
  occupy the Isaac box.
- Cross-engine agreement (analytic ↔ PhysX ↔ MuJoCo) hardens the claim that
  the 30 g / press-fit rules are physics, not rubrics.

## Layout

| Path | Role |
|---|---|
| `biospatial_os/sim_mujoco/rotor_rig.py` | Centrifuge housing shake (G1) |
| `biospatial_os/sim_mujoco/press_rig.py` | Push-fit press (M1.0) |
| `biospatial_os/sim_mujoco/reference_wetlab.py` | Photo-gap inventory + full room MJCF |
| `assets/mujoco/rotor_demo.xml` | Studio-openable unbalanced rotor |
| `assets/mujoco/reference_wetlab.xml` | Clinical / teaching / culture room scene |
| `experiments/mujoco_rotor_rig.py` | G1 sweep CLI |
| `experiments/mujoco_press_rig.py` | M1.0 sweep CLI |
| `experiments/render_reference_wetlab_mujoco.py` | Compile + overview render of reference room |
| `scripts/install_mujoco_wsl_home.sh` | WSL venv bootstrap |
| `scripts/run_mujoco_wsl.sh` | Runner / Studio launcher |

## Windows constraint

Smart App Control blocks unsigned MuJoCo wheel DLLs in the native venvs
(same class of failure as torch in `.venv`). Use WSL2:

```bash
wsl -d Ubuntu -- bash scripts/install_mujoco_wsl_home.sh
wsl -d Ubuntu -- bash scripts/run_mujoco_wsl.sh experiments/mujoco_rotor_rig.py
wsl -d Ubuntu -- bash scripts/run_mujoco_wsl.sh studio assets/mujoco/rotor_demo.xml
```

## Gates (mirrors of existing specs)

| Gate | Criterion | MuJoCo result 2026-11-10 |
|---|---|---|
| G1 | Pearson r ≥ 0.95, slope ±25% of theory | r=1.0000, ratio=1.002 |
| M1.0 | soft-agree ≥ 85% vs `press_analytic` | 24/24 |

## Non-goals (for now)

- Full Franka RGB-D backend swap (Frame contract) — Isaac/PyBullet cover it.
- Spider / exotic embodiment demos — explicitly out of roadmap §8.
- Replacing Isaac Lab for CL1.2 policy learning.
