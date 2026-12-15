"""Unattended-experiment layer: protocol, state, devices, schedule, run, decide.

`motion/` moves one plate and `labrules/` adjudicates one instrument. This
package is what sits above them when nobody is in the room: a parameterised
experiment protocol, a pre-flight that refuses runs which cannot finish, a
scheduler, an executor with bounded retry / pause / checkpoint / resume, and
acceptance criteria that end a run with accept, repeat or escalate.

Everything here runs against simulated devices (`devices.Sim*`). It does not
drive real hardware.
"""
from .devices import (
    DEFAULT_CELL, DeviceError, Devices, FaultPlan, SimClock, make_sim_devices, plan_buckets,
)
from .protocol import (
    LABWARE_TYPES, Protocol, ProtocolError, Step, choose_pipette, load_protocol,
    load_protocol_file,
)
from .qc import evaluate
from .runner import ExperimentRunner, PreflightReport, ResumeError, RunResult
from .schedule import Schedule, Slot, build_schedule
from .state import LabState

__all__ = [
    "DEFAULT_CELL", "DeviceError", "Devices", "FaultPlan", "SimClock", "make_sim_devices",
    "plan_buckets", "LABWARE_TYPES", "Protocol", "ProtocolError", "Step", "choose_pipette",
    "load_protocol", "load_protocol_file", "evaluate", "ExperimentRunner",
    "PreflightReport", "ResumeError", "RunResult", "Schedule", "Slot", "build_schedule",
    "LabState",
]
