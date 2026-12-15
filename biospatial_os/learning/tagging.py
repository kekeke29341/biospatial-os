"""Failure tagging for the flywheel (L5 skeleton).

Tags are deterministic heuristics over episode scores so the cycle can run
offline without a human in the loop. Human agreement gates stay in the roadmap;
this module is the automated baseline those gates will be measured against.
"""
from __future__ import annotations

from .types import FailureTag


def tag_lab_episode(*, instrument_ok: bool, pose_ok: bool, refused: bool) -> FailureTag:
    if refused and not instrument_ok:
        # Declined a load that would have failed the instrument — correct refuse.
        return FailureTag.REFUSED
    if refused:
        return FailureTag.REFUSED
    if pose_ok and not instrument_ok:
        return FailureTag.POSE_PASS_PHYSICS_FAIL
    if not instrument_ok:
        return FailureTag.RULE_VIOLATION
    return FailureTag.OK


def tag_mfg_episode(*, fixture_ok: bool, pose_ok: bool, refused: bool) -> FailureTag:
    if refused and not fixture_ok:
        return FailureTag.REFUSED
    if refused:
        return FailureTag.REFUSED
    if pose_ok and not fixture_ok:
        return FailureTag.POSE_PASS_PHYSICS_FAIL
    if not pose_ok:
        return FailureTag.TOLERANCE_MISS
    if not fixture_ok:
        return FailureTag.RULE_VIOLATION
    return FailureTag.OK
