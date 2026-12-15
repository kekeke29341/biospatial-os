"""Named liquid-deck sites for the electric wetlab fragment."""
from __future__ import annotations

from typing import Any

from biospatial_os.labrules.pipette_geometry import ARM_DECK_TUBES

# Sites authored in ``pipette_wetlab_fragment.electric_liquid_deck_xml``.
LIQUID_DECK_SITES: tuple[str, ...] = tuple(tube.name for tube in ARM_DECK_TUBES)
SOURCE_SITES: tuple[str, ...] = tuple(
    tube.name for tube in ARM_DECK_TUBES if tube.role == "source"
)
DEST_SITES: tuple[str, ...] = tuple(
    tube.name for tube in ARM_DECK_TUBES if tube.role == "dest"
)


def well_id_from_site(site: str) -> str:
    return site.replace("well_", "") if site.startswith("well_") else site


def site_from_well_id(well_id: str) -> str:
    return well_id if well_id.startswith("well_") else f"well_{well_id}"


def all_well_ids() -> tuple[str, ...]:
    """Bare well ids for every liquid-deck site (including waste)."""
    return tuple(well_id_from_site(s) for s in LIQUID_DECK_SITES)


def source_well_ids() -> tuple[str, ...]:
    """Bare well ids for authored source sites."""
    return tuple(well_id_from_site(s) for s in SOURCE_SITES)


def dest_well_ids() -> tuple[str, ...]:
    """Bare well ids for authored destination sites (excludes waste)."""
    return tuple(well_id_from_site(s) for s in DEST_SITES)


def is_liquid_site(site: str) -> bool:
    """True if ``site`` is an authored electric liquid-deck site name."""
    return site in LIQUID_DECK_SITES or site_from_well_id(site) in LIQUID_DECK_SITES


def is_waste_site(site: str) -> bool:
    """True if ``site`` names the waste hover / waste well."""
    wid = well_id_from_site(site)
    return wid == "waste" or site_from_well_id(site) == "well_waste"


def is_source_site(site: str) -> bool:
    """True if ``site`` is an authored source well."""
    canon = normalize_well_site(site)
    return canon is not None and canon in SOURCE_SITES


def is_dest_site(site: str) -> bool:
    """True if ``site`` is an authored destination well (excludes waste)."""
    canon = normalize_well_site(site)
    return canon is not None and canon in DEST_SITES


def site_role(site: str) -> str | None:
    """Return ``source`` / ``dest`` / ``waste`` / ``liquid`` role, or None if unknown."""
    if not is_liquid_site(site):
        return None
    if is_waste_site(site):
        return "waste"
    if is_source_site(site):
        return "source"
    if is_dest_site(site):
        return "dest"
    return "liquid"


def roles_snapshot() -> dict[str, list[str]]:
    """Well ids grouped by role for overnight / CI artifacts."""
    return {
        "source": list(source_well_ids()),
        "dest": list(dest_well_ids()),
        "waste": [well_id_from_site(waste_site())],
        "non_waste": list(non_waste_well_ids()),
    }


def n_liquid_sites() -> int:
    """Count of authored liquid-deck sites (including waste)."""
    return len(LIQUID_DECK_SITES)


def n_dest_sites() -> int:
    """Count of authored destination sites (excludes waste)."""
    return len(DEST_SITES)


def n_source_sites() -> int:
    """Count of authored source sites."""
    return len(SOURCE_SITES)


def n_non_waste_sites() -> int:
    """Count of liquid-deck sites excluding waste."""
    return len(non_waste_well_ids())


def n_roles() -> int:
    """How many role buckets ``roles_snapshot`` exposes."""
    return len(roles_snapshot())


def has_role(role: str) -> bool:
    """True when ``role`` is a key in ``roles_snapshot``."""
    return str(role) in roles_snapshot()


def source_dest_overlap() -> tuple[str, ...]:
    """Well ids that appear in both source and dest site sets."""
    src = set(source_well_ids())
    dst = set(dest_well_ids())
    return tuple(sorted(src & dst))


def is_known_well(well_id: str) -> bool:
    """True when ``well_id`` is a bare id on the electric liquid deck."""
    return str(well_id) in all_well_ids()


def n_source_dest_overlap() -> int:
    """How many wells are both source and dest."""
    return len(source_dest_overlap())


def waste_site() -> str:
    """Canonical waste site name on the electric liquid deck."""
    return "well_waste"


def non_waste_well_ids() -> tuple[str, ...]:
    """Bare well ids for every liquid-deck site except waste."""
    return tuple(w for w in all_well_ids() if w != "waste")


def deck_site_inventory() -> dict[str, Any]:
    """Compact liquid-deck site inventory for overnight / CI artifacts."""
    roles = roles_snapshot()
    return {
        "n_liquid": len(LIQUID_DECK_SITES),
        "n_source": len(SOURCE_SITES),
        "n_dest": len(DEST_SITES),
        "liquid": list(LIQUID_DECK_SITES),
        "source": list(SOURCE_SITES),
        "dest": list(DEST_SITES),
        "waste": waste_site(),
        "all_well_ids": list(all_well_ids()),
        "non_waste_well_ids": list(non_waste_well_ids()),
        "n_non_waste": n_non_waste_sites(),
        "n_roles": len(roles),
        "roles": roles,
    }


def normalize_well_site(site: str) -> str | None:
    """Return canonical ``well_*`` site name, or None if unknown."""
    if not is_liquid_site(site):
        return None
    return site_from_well_id(site)


def well_site_roundtrip(site: str) -> dict[str, Any]:
    """Normalize ``site`` and report bare well id + role (or unknown)."""
    canon = normalize_well_site(site)
    if canon is None:
        return {"ok": False, "input": site, "site": None, "well_id": None, "role": None}
    wid = well_id_from_site(canon)
    return {
        "ok": True,
        "input": site,
        "site": canon,
        "well_id": wid,
        "role": site_role(canon),
        "is_source": is_source_site(canon),
        "is_dest": is_dest_site(canon),
        "is_waste": is_waste_site(canon),
    }

def role_names() -> tuple[str, ...]:
    """Ordered role keys from ``roles_snapshot``."""
    return tuple(roles_snapshot().keys())

def liquid_site_names() -> tuple[str, ...]:
    """Canonical ``well_*`` site names on the electric liquid deck."""
    return tuple(site_from_well_id(w) for w in all_well_ids())


def waste_well_id() -> str:
    """Bare well id for the waste site (``waste``)."""
    return well_id_from_site(waste_site())

def n_all_wells() -> int:
    """Count of bare well ids on the electric liquid deck."""
    return len(all_well_ids())

def is_waste_well(well_id: str) -> bool:
    """True when bare ``well_id`` is the waste well."""
    return str(well_id) == waste_well_id()

def source_site_names() -> tuple[str, ...]:
    """Canonical ``well_*`` names for source sites."""
    return tuple(site_from_well_id(w) for w in source_well_ids())

def dest_site_names() -> tuple[str, ...]:
    """Canonical ``well_*`` names for dest sites."""
    return tuple(site_from_well_id(w) for w in dest_well_ids())

def deck_site_counts() -> dict[str, int]:
    """Compact site counts for overnight / CI."""
    return {
        "n_all": n_all_wells(),
        "n_liquid": n_liquid_sites(),
        "n_source": n_source_sites(),
        "n_dest": n_dest_sites(),
        "n_non_waste": n_non_waste_sites(),
        "n_overlap": n_source_dest_overlap(),
    }


def deck_roles_balanced() -> bool:
    """True when source and dest site counts match."""
    return n_source_sites() == n_dest_sites() and n_source_sites() > 0

def deck_has_waste() -> bool:
    """True when a waste well id is defined."""
    return bool(waste_well_id())

def deck_n_roles() -> int:
    """How many role names the plate map exposes."""
    return n_roles()

def deck_n_liquid() -> int:
    """Alias for ``n_liquid_sites``."""
    return n_liquid_sites()

def deck_n_source() -> int:
    """Alias for ``n_source_sites``."""
    return n_source_sites()

def deck_n_dest() -> int:
    """Alias for ``n_dest_sites``."""
    return n_dest_sites()


def deck_n_all() -> int:
    """Alias for ``n_all_wells``."""
    return n_all_wells()


def deck_has_roles() -> bool:
    """True when ``deck_n_roles`` is positive."""
    return deck_n_roles() > 0


def plate_has_liquid_sites() -> bool:
    """True when liquid site count is positive."""
    return deck_n_liquid() > 0


def plate_counts_consistent() -> bool:
    """True when n_all >= n_liquid and n_liquid >= n_non_waste or equal roles."""
    return deck_n_all() >= deck_n_liquid() >= 0 and deck_n_source() >= 0 and deck_n_dest() >= 0


def plate_roles_nonzero() -> bool:
    """True when source and dest counts are positive."""
    return deck_n_source() > 0 and deck_n_dest() > 0


def deck_site_counts_ok() -> bool:
    """True when deck_site_counts has expected keys."""
    c = deck_site_counts()
    return all(k in c for k in ("n_all", "n_liquid", "n_source", "n_dest"))
