"""Manufacturing vertical — fixture-correctness layer for Physical AI cells.

Parallel to `labrules/`: perception/motion answer *where* and *can*; this
package answers **will the fixture accept it**.
"""
from .fixtures import CELL_2X2, PART_CATALOG, FixtureSpec, PartSpec, PocketSpec
from .policy import POLICIES, clearance_aware, generic_nearest
from .press_analytic import PressCase, outcome_code, predict
from .tolerance import InsertAttempt, InsertReport, evaluate_insert

__all__ = [
    "CELL_2X2", "PART_CATALOG", "FixtureSpec", "PartSpec", "PocketSpec",
    "InsertAttempt", "InsertReport", "evaluate_insert",
    "POLICIES", "generic_nearest", "clearance_aware",
    "PressCase", "predict", "outcome_code",
]
