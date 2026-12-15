"""Station surface an Isaac backend implements.

Liquid adjudication stays in ``labrules.pipette``. The station only has to
expose these five calls. ``PipetteArmStation`` is the MuJoCo implementation.
"""
from __future__ import annotations

from typing import Any, Protocol, runtime_checkable


STATION_METHODS: tuple[str, ...] = (
    "attach_tip",
    "pick_tip",
    "run_aliquot_ik",
    "transfer",
    "eject",
)


@runtime_checkable
class PipetteStation(Protocol):
    def attach_tip(
        self,
        tip_index: int = 0,
        *,
        depth_m: float = 0.005,
        tip_kind: str = "yellow",
        **kwargs: Any,
    ) -> dict[str, Any]:
        """Press a tip on. ``depth_m`` is the commanded insert, not a friction sim."""

    def pick_tip(
        self,
        tip_index: int = 0,
        *,
        tip_kind: str = "yellow",
        insert_depth_m: float = 0.005,
        lateral_offset_m: float = 0.0,
        grasp_first: bool = True,
    ) -> dict[str, Any]:
        """Grasp the pipette, approach the tip, press on, then constrain it."""

    def run_aliquot_ik(
        self,
        *,
        volume_ul: float = 80.0,
        tip_index: int = 0,
        source: str = "A1",
        dest: str = "B1",
        prewet_cycles: int = 1,
        reverse: bool = False,
        mix_cycles: int = 0,
    ) -> dict[str, Any]:
        """Pick tip, transfer ``source`` → ``dest``, eject."""

    def transfer(
        self,
        source: str,
        dest: str,
        volume_ul: float,
        *,
        prewet_cycles: int = 0,
        blowout: bool = True,
    ) -> dict[str, Any]:
        """Set volume, optional prewet, aspirate, dispense, optional blowout."""

    def eject(
        self, tip_index: int = 0, *, dump_to_waste: bool = False
    ) -> dict[str, Any]:
        """Release the tip constraint. Optional residual goes to the waste well."""


def station_method_gaps(obj: Any) -> tuple[str, ...]:
    """Names in ``STATION_METHODS`` that ``obj`` does not implement."""
    return tuple(
        name for name in STATION_METHODS if not callable(getattr(obj, name, None))
    )
