# sim_provisional — pipeline smoke only

**These 24 pairs are NOT counted for the P0 capture gate or B2 decisions.**

- Purpose: exercise RGB→mask directory contracts and WP7 eval/P2b scaffolding
  while RealSense D405 + real translucent labware are still on order.
- Provenance: `python experiments/render_p0_sim_pairs.py --pairs 24`
- Label any numbers derived from this folder **PROVISIONAL**.
- Real P0 / P1 holdout requires `datasets/p0_capture/raw/` + GT masks per
  `docs/benchmarks/2026-11-12/p0_capture_protocol.md`.

Do not cite mean IoU or depth-bias from this folder as a gate PASS.
