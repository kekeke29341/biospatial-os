"""Lab-correctness rules that a general-purpose manipulation stack does not carry.

`perception/` answers *where is it*; `motion/` answers *can I put it there*.
This package answers **should it go there** — the layer the tech strategy calls
the lab brain (B5). Adjudicators that a simulator can decide from physics or a
closed-form instrument model: centrifuge rotor balance, air-displacement pipette
tip seat + liquid µL / contamination.
"""
from .rotor import (
    A_4_62_MTP,
    BucketLoad,
    ImbalanceReport,
    RotorSpec,
    bucket_direction,
    imbalance,
    imbalance_from_bucket_masses,
    seat,
)
from .pipette import (
    P20,
    P200,
    P1000,
    PIPETTE_SPECS,
    ElectricPipetteState,
    PipetteSpec,
    Technique,
    TipSeatReport,
    TransferReport,
    WellState,
    aspirate,
    attach_tip,
    blowout,
    detect_violations,
    dispense,
    eject_tip,
    seat_tip,
    set_volume,
    tip_tilt_leak,
    load_calibration,
    calibration_gain,
    check_tip_compat,
    TIP_COMPAT,
)
from .pipette_geometry import ARM, ARM_DECK_TUBES, ARM_TIP_ORIGINS, L1, tip_pose_error
from .pipette_gates import (
    adjudicate_tip_pose,
    sample_l1_cases,
    score_l1_attach,
)
from .pipette_station import STATION_METHODS, PipetteStation, station_method_gaps
from .pipette_calibrate import (
    GravimetricPoint,
    fit_synthetic,
    protocol_template_p20,
    protocol_template_p200,
    protocol_template_p1000,
    write_protocol_worksheet,
)
from .payloads import PLATE_TYPES, PlateType, sample_batch
from .policy import (
    Assignment,
    POLICIES,
    generic_nearest,
    geom_balanced,
    mass_balanced,
)

__all__ = [
    "A_4_62_MTP", "BucketLoad", "ImbalanceReport", "RotorSpec",
    "bucket_direction", "imbalance", "imbalance_from_bucket_masses", "seat",
    "P20", "P200", "P1000", "PIPETTE_SPECS",
    "ElectricPipetteState", "PipetteSpec", "Technique", "TipSeatReport",
    "TransferReport", "WellState",
    "aspirate", "attach_tip", "blowout", "detect_violations", "dispense",
    "eject_tip", "seat_tip", "set_volume", "tip_tilt_leak",
    "load_calibration", "calibration_gain",
    "check_tip_compat", "TIP_COMPAT",
    "L1", "ARM", "ARM_DECK_TUBES", "ARM_TIP_ORIGINS", "tip_pose_error",
    "adjudicate_tip_pose", "sample_l1_cases", "score_l1_attach",
    "STATION_METHODS", "PipetteStation", "station_method_gaps",
    "GravimetricPoint", "fit_synthetic",
    "protocol_template_p20", "protocol_template_p200", "protocol_template_p1000",
    "write_protocol_worksheet",
    "PLATE_TYPES", "PlateType", "sample_batch",
    "Assignment", "POLICIES", "generic_nearest", "geom_balanced", "mass_balanced",
]
