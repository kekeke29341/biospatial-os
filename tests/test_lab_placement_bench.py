"""L1 Lab Placement Bench — unit gates on a small n."""
from __future__ import annotations

from biospatial_os.labbench.placement import LabPlacementBench, run_ablation


def test_single_seed_reproducible():
    bench = LabPlacementBench()
    a = bench.run(0, "lab_policy")
    b = bench.run(0, "lab_policy")
    assert a.detail["assignments"] == b.detail["assignments"]
    assert a.steps == b.steps


def test_refuse_available_on_lab_policy():
    bench = LabPlacementBench()
    # Search a handful of seeds for at least one refuse — mass_balanced_refuse
    # declines when the batch cannot pair under 30 g.
    refused = False
    for seed in range(40):
        ep = bench.run(seed, "lab_policy")
        if ep.detail.get("deferred"):
            refused = True
            break
    assert refused


def test_ablation_lab_beats_nearest():
    result = run_ablation(n=40, seed0=10)
    on = result["policies"]["lab_policy"]["completion_rate"]
    off = result["policies"]["nearest"]["completion_rate"]
    assert on > off
    assert on >= 0.7  # soft floor on small-n; full gate is n=100 in the experiment
