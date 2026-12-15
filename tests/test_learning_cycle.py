"""Shared learning registry + dual-domain cycle smoke tests."""
from __future__ import annotations

from pathlib import Path

from biospatial_os.learning import LocalRegistry, lab_plugin, mfg_plugin, run_cycle
from biospatial_os.learning.envs.lab_placement import LabPlacementEnv, rollout_heuristic
from biospatial_os.learning.envs.mfg_insert import MfgInsertEnv, rollout_heuristic as mfg_roll
from biospatial_os.learning.trainer import TabularRewardPolicy, train_from_episodes
from biospatial_os.learning.types import Domain, FailureTag


def test_lab_episode_records_transitions(tmp_path: Path):
    env = LabPlacementEnv()
    ep = rollout_heuristic(env, seed=0, policy_name="mass_balanced")
    assert ep.domain == Domain.LAB
    assert len(ep.transitions) == env.n_plates
    assert ep.tag in set(FailureTag)


def test_mfg_episode_records_transitions():
    env = MfgInsertEnv()
    ep = mfg_roll(env, seed=1, policy_name="clearance_aware")
    assert ep.domain == Domain.MFG
    assert len(ep.transitions) == env.n_parts


def test_registry_roundtrip(tmp_path: Path):
    reg = LocalRegistry(tmp_path / "reg")
    env = LabPlacementEnv()
    eps = [rollout_heuristic(env, i, "generic_nearest") for i in range(5)]
    ref = reg.save_episodes(Domain.LAB, eps, dataset_id="t0")
    rows = reg.load_episodes(ref.uri)
    assert len(rows) == 5
    model = train_from_episodes(rows, action_id_fn=lambda a: str(a["bucket"]))
    mref = reg.save_model(Domain.LAB, model.to_dict(), model_id="m0")
    loaded = TabularRewardPolicy.from_dict(reg.load_model(mref.uri))
    assert loaded.min_count == model.min_count


def test_lab_cycle_smoke(tmp_path: Path):
    reg = LocalRegistry(tmp_path / "reg")
    report = run_cycle(
        lab_plugin(), reg, n_collect=40, n_eval=30, seed0=0, cycle_id="lab-smoke",
    )
    assert report.domain == Domain.LAB
    assert report.n_collect == 40
    assert len(report.gates) >= 2
    assert (tmp_path / "reg" / "runs" / "lab" / "lab-smoke" / "report.json").exists()


def test_mfg_cycle_smoke(tmp_path: Path):
    reg = LocalRegistry(tmp_path / "reg")
    report = run_cycle(
        mfg_plugin(), reg, n_collect=40, n_eval=30, seed0=0, cycle_id="mfg-smoke",
    )
    assert report.domain == Domain.MFG
    assert report.artifact_uri is not None
