"""Higher-level wetlab pipette protocols on LabArmSim / PipetteArmStation."""
from __future__ import annotations

from typing import Any

from biospatial_os.labrules.pipette import Technique, WellState
from biospatial_os.sim_mujoco.lab_arm import LabArmSim
from biospatial_os.sim_mujoco.pipette_arm_station import PipetteArmStation


def multi_aliquot_ik(
    sim: LabArmSim,
    *,
    source: str = "well_A1",
    dests: list[str] | None = None,
    aliquot_ul: float = 50.0,
    fresh_tip_each: bool = True,
) -> dict[str, Any]:
    """Dispense ``aliquot_ul`` into each dest well with optional fresh tips."""
    from biospatial_os.sim_mujoco.pipette_inventory import TipInventory

    from biospatial_os.sim_mujoco.pipette_plate_map import DEST_SITES

    dests = dests or list(DEST_SITES[:3])
    inv = TipInventory.yellow_rack(n_tips=4)
    results = []
    tip_i = 0
    for i, dst in enumerate(dests):
        last = i == len(dests) - 1
        if fresh_tip_each or i == 0:
            tip_i = inv.claim_next()
            if tip_i is None:
                return {
                    "ok": False,
                    "error": "tips_exhausted",
                    "inventory": inv.as_dict(),
                    "results": results,
                }
            pick = True
        else:
            pick = False
        out = sim.transfer_wells_ik(
            source,
            dst,
            aliquot_ul,
            tip_index=tip_i,
            pick_tip=pick,
            blowout=True,
            # Keep tip on for reuse path until the final dest.
            eject=bool(fresh_tip_each or last),
        )
        results.append(
            {
                "dest": dst,
                "tip_index": tip_i,
                "ok": out.get("ok"),
                "dest_ul": out.get("dest_ul"),
            }
        )
        if not out.get("ok"):
            return {
                "ok": False,
                "stopped_at": i,
                "results": results,
                "inventory": inv.as_dict(),
            }
    return {
        "ok": True,
        "results": results,
        "n_dests": len(dests),
        "fresh_tip_each": fresh_tip_each,
        "inventory": inv.as_dict(),
    }


def serial_dilution_ik(
    sim: LabArmSim,
    *,
    stock: str = "well_A1",
    chain: list[str] | None = None,
    transfer_ul: float = 50.0,
) -> dict[str, Any]:
    """1:1 serial dilution along well sites with a fresh tip each hop."""
    from biospatial_os.sim_mujoco.pipette_plate_map import well_id_from_site

    chain = chain or ["well_B1", "well_B2", "well_B3"]
    wells: dict[str, WellState] = {
        stock: WellState(
            well_id_from_site(stock),
            volume_ul=500.0,
            capacity_ul=2000.0,
            contents_id="stock",
        )
    }
    for s in chain:
        wells[s] = WellState(
            well_id_from_site(s),
            volume_ul=transfer_ul,
            capacity_ul=500.0,
            contents_id="empty",
        )
    log = []
    prev = stock
    for i, nxt in enumerate(chain):
        # Physical posing + analytic liquid on shared states.
        pick = sim.pick_tip_p200_ik(i % 4)
        if not pick.get("ok"):
            return {"ok": False, "phase": "pick", "step": i, "pick": pick}
        sim.pipette_set_volume(transfer_ul)
        tech = Technique(immersion_m=0.003, prewet=True)
        app = sim.approach_well_ik(prev, immerse_m=0.003)
        if not app.get("ok"):
            return {"ok": False, "phase": "approach_src", "step": i, "approach": app}
        a = sim.pipette_aspirate(wells[prev], technique=tech)
        app_d = sim.approach_well_ik(nxt, immerse_m=0.002)
        if not app_d.get("ok"):
            return {"ok": False, "phase": "approach_dst", "step": i}
        d = sim.pipette_dispense(wells[nxt], technique=tech)
        # Mix in dest
        sim.approach_well_ik(nxt, immerse_m=0.003)
        sim.pipette_set_volume(min(transfer_ul, wells[nxt].volume_ul * 0.5))
        sim.pipette_aspirate(wells[nxt], technique=tech)
        sim.pipette_dispense(wells[nxt], technique=tech)
        sim.eject_tip_p200(i % 4)
        wells[nxt].contents_id = f"dilution_{i+1}"
        log.append(
            {
                "from": prev,
                "to": nxt,
                "aspirate_ul": a.transferred_ul,
                "dispense_ul": d.transferred_ul,
                "dest_ul": wells[nxt].volume_ul,
            }
        )
        prev = nxt
    return {
        "ok": True,
        "steps": log,
        "volumes_ul": {k: w.volume_ul for k, w in wells.items()},
    }


def mix_wells_ik(
    sim: LabArmSim,
    *,
    well: str = "well_B1",
    volume_ul: float = 40.0,
    cycles: int = 3,
    tip_index: int = 0,
    pick_tip: bool = True,
) -> dict[str, Any]:
    """Pick tip (optional) then mix in place at ``well``."""
    if pick_tip or not (sim.pipette_state and sim.pipette_state.tip.attached):
        pick = sim.pick_tip_p200_ik(tip_index, tip_kind="yellow")
        if not pick.get("ok"):
            return {"ok": False, "phase": "pick_tip", "pick": pick}
    else:
        pick = {"ok": True, "skipped": True}
    mix = sim.mix_in_well_ik(well, volume_ul=volume_ul, cycles=cycles)
    ej = sim.eject_tip_p200(tip_index)
    return {
        "ok": bool(mix.get("ok") and ej.get("ok")),
        "pick": pick,
        "mix": mix,
        "eject": ej,
    }


def reverse_aliquot_ik(
    sim: LabArmSim,
    *,
    source: str = "well_A1",
    dest: str = "well_B1",
    volume_ul: float = 80.0,
    tip_index: int = 0,
    prewet_cycles: int = 1,
) -> dict[str, Any]:
    """Reverse-mode transfer: over-aspirate, dispense set volume, waste residual."""
    return sim.transfer_wells_ik(
        source,
        dest,
        volume_ul,
        tip_index=tip_index,
        pick_tip=True,
        reverse=True,
        reverse_overage_ul=max(8.0, 0.1 * volume_ul),
        prewet_cycles=prewet_cycles,
        touch_off=True,
        blowout=False,
    )


def station_multi_aliquot(
    *,
    n_dest: int = 3,
    aliquot_ul: float = 50.0,
) -> dict[str, Any]:
    st = PipetteArmStation.create(load_mujoco=True)
    assert st.sim is not None
    dests = [f"well_B{i}" for i in range(1, n_dest + 1)]
    return multi_aliquot_ik(
        st.sim, dests=dests, aliquot_ul=aliquot_ul, fresh_tip_each=True
    )


def protocol_catalog() -> dict[str, Any]:
    """Named IK / station protocols available on the electric wetlab path."""
    names = (
        "multi_aliquot_ik",
        "serial_dilution_ik",
        "mix_wells_ik",
        "reverse_aliquot_ik",
        "station_multi_aliquot",
    )
    return {"n": len(names), "protocols": list(names)}


def has_protocol(name: str) -> bool:
    """True if ``name`` is a catalogued wetlab pipette protocol."""
    return str(name) in protocol_catalog()["protocols"]


def protocol_names() -> tuple[str, ...]:
    """Ordered protocol name tuple from ``protocol_catalog``."""
    return tuple(protocol_catalog()["protocols"])


def protocol_count() -> int:
    """How many named protocols are in the electric wetlab catalog."""
    return int(protocol_catalog()["n"])


def electric_protocol_catalog() -> dict[str, Any]:
    """Analytic (non-IK) electric pipette helpers usable without MuJoCo."""
    names = (
        "multi_dispense",
        "serial_dilution",
        "aliquot_protocol",
        "prewet",
    )
    return {"n": len(names), "protocols": list(names)}


def electric_protocol_names() -> tuple[str, ...]:
    """Ordered analytic electric protocol names."""
    return tuple(electric_protocol_catalog()["protocols"])


def has_electric_protocol(name: str) -> bool:
    """True if ``name`` is an analytic electric pipette helper."""
    return str(name) in electric_protocol_catalog()["protocols"]


def all_protocol_catalog() -> dict[str, Any]:
    """Combined IK + analytic electric protocol catalogs."""
    ik = protocol_catalog()
    elec = electric_protocol_catalog()
    return {
        "n": int(ik["n"]) + int(elec["n"]),
        "n_ik": int(ik["n"]),
        "n_electric": int(elec["n"]),
        "ik": list(ik["protocols"]),
        "electric": list(elec["protocols"]),
        "all": list(ik["protocols"]) + list(elec["protocols"]),
    }


def all_protocol_count() -> int:
    """Total named protocols across IK + analytic electric catalogs."""
    return int(all_protocol_catalog()["n"])


def has_any_protocol(name: str) -> bool:
    """True if ``name`` is in either the IK or analytic electric catalog."""
    return has_protocol(name) or has_electric_protocol(name)


def all_protocol_names() -> tuple[str, ...]:
    """Ordered union of IK + analytic electric protocol names."""
    return tuple(all_protocol_catalog()["all"])


def electric_protocol_count() -> int:
    """How many analytic electric protocols are registered."""
    return int(electric_protocol_catalog()["n"])


def protocol_catalog_names_sorted() -> tuple[str, ...]:
    """Alphabetically sorted union of all protocol names."""
    return tuple(sorted(all_protocol_names()))

def ik_protocol_count() -> int:
    """How many IK protocols are registered."""
    return int(protocol_catalog()["n"])

def protocol_split_counts() -> dict[str, int]:
    """Counts of IK vs electric vs all protocols."""
    cat = all_protocol_catalog()
    return {
        "n_ik": int(cat["n_ik"]),
        "n_electric": int(cat["n_electric"]),
        "n_all": int(cat["n"]),
    }

def electric_only_names() -> tuple[str, ...]:
    """Analytic electric protocol names not present in the IK catalog."""
    ik = set(protocol_names())
    return tuple(n for n in electric_protocol_names() if n not in ik)

def ik_only_names() -> tuple[str, ...]:
    """IK protocol names not present in the analytic electric catalog."""
    elec = set(electric_protocol_names())
    return tuple(n for n in protocol_names() if n not in elec)

def protocol_name_set() -> set[str]:
    """Set of all protocol names (IK ∪ electric)."""
    return set(all_protocol_names())

def has_all_protocols(names: list[str] | tuple[str, ...]) -> bool:
    """True when every name in ``names`` is in the combined catalog."""
    s = protocol_name_set()
    return all(str(n) in s for n in names)

def missing_protocols(names: list[str] | tuple[str, ...]) -> tuple[str, ...]:
    """Names from ``names`` that are not in the combined catalog."""
    s = protocol_name_set()
    return tuple(str(n) for n in names if str(n) not in s)

def protocol_coverage(names: list[str] | tuple[str, ...]) -> float:
    """Fraction of ``names`` present in the combined catalog (0–1)."""
    if not names:
        return 1.0
    missing = missing_protocols(names)
    return 1.0 - (len(missing) / float(len(names)))

def protocol_catalog_ok() -> bool:
    """True when IK and electric catalogs are both non-empty."""
    c = protocol_split_counts()
    return c["n_ik"] > 0 and c["n_electric"] > 0 and c["n_all"] == c["n_ik"] + c["n_electric"]

def protocol_union_ok() -> bool:
    """True when combined catalog equals IK ∪ electric without gaps."""
    return protocol_catalog_ok() and electric_protocol_count() + ik_protocol_count() == all_protocol_count()


def protocol_has_ik() -> bool:
    """True when the IK protocol catalog is non-empty."""
    return ik_protocol_count() > 0

def protocol_has_electric() -> bool:
    """True when the electric protocol catalog is non-empty."""
    return electric_protocol_count() > 0


def protocol_n_ik() -> int:
    """Alias for ``ik_protocol_count``."""
    return ik_protocol_count()

def protocol_n_electric() -> int:
    """Alias for ``electric_protocol_count``."""
    return electric_protocol_count()

def protocol_n_split_ik() -> int:
    """IK count from ``protocol_split_counts``."""
    return int(protocol_split_counts()["n_ik"])

def protocol_n_split_electric() -> int:
    """Electric count from ``protocol_split_counts``."""
    return int(protocol_split_counts()["n_electric"])


def protocol_has_both() -> bool:
    """True when both IK and electric catalogs are present."""
    return protocol_has_ik() and protocol_has_electric()


def protocol_coverage_ok(names: list[str] | tuple[str, ...] | None = None) -> bool:
    """True when coverage of ``names`` (or all catalog names) is 1.0."""
    if names is None:
        from biospatial_os.sim_mujoco.pipette_protocols import all_protocol_names
        names = all_protocol_names()
    return abs(protocol_coverage(names) - 1.0) < 1e-12

def protocol_names_nonempty() -> bool:
    """True when all_protocol_names is non-empty."""
    return len(all_protocol_names()) > 0

def protocol_split_consistent() -> bool:
    """True when split counts match n_ik / n_electric accessors."""
    return protocol_n_split_ik() == protocol_n_ik() and protocol_n_split_electric() == protocol_n_electric()


def protocol_ik_electric_nonzero() -> bool:
    """True when both IK and electric counts are positive."""
    return protocol_n_ik() > 0 and protocol_n_electric() > 0


def protocol_split_counts_ok() -> bool:
    """True when protocol_split_counts has n_ik/n_electric/n_all."""
    c = protocol_split_counts()
    return all(k in c for k in ("n_ik", "n_electric", "n_all"))
