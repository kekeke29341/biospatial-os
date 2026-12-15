"""Optional electric-pipette MJCF fragments for the wetlab arm cell.

Default ``lab_arm`` stays L0 (90-day centrifuge path). With
``electric_pipette=True``, P200 gains plunger/ejector slides + a free tip and
inactive tip weld. That changes ``nq``, so callers must not load ``wetlab_home``.
"""
from __future__ import annotations


from biospatial_os.labrules.pipette_geometry import ARM, ARM_DECK_TUBES, ARM_TIP_ORIGINS


def _mj(value: float) -> str:
    return format(float(value), ".10g")


def electric_p200_body_xml(*, pos: str | None = None) -> str:
    """Replace the L0 ``pipette_p200`` cylinder with a mechanism body."""
    g = ARM
    if pos is None:
        pos = " ".join(_mj(v) for v in g.shaft_pos)
    ejector = " ".join(_mj(v) for v in g.ejector_pos)
    ejector_size = " ".join(_mj(v) for v in g.ejector_size_m)
    return f"""
    <body name="pipette_p200" pos="{pos}">
      <freejoint name="pipette_p200_free"/>
      <inertial pos="0 0 0" mass="{_mj(g.shaft_mass_kg)}" diaginertia="0.00015 0.00015 0.00004"/>
      <geom type="cylinder" size="{_mj(g.shaft_radius_m)} {_mj(g.shaft_half_height_m)}" rgba="0.85 0.25 0.20 1" mass="{_mj(g.shaft_mass_kg)}"
            friction="1.2 0.1 0.01"/>
      <geom name="p200_nozzle" type="cylinder" size="{_mj(g.nozzle_radius_m)} {_mj(g.nozzle_half_height_m)}" pos="0 0 {_mj(g.nozzle_geom_z_m)}"
            rgba="0.75 0.20 0.15 1" friction="0.8 0.1 0.01"/>
      <site name="pipette_p200_grasp" pos="0 0 {_mj(g.grasp_z_m)}" size="0.006" rgba="1 0 0 1"/>
      <site name="pipette_p200_nozzle" pos="0 0 {_mj(g.nozzle_site_z_m)}" size="0.002" rgba="1 0.5 0 1"/>
      <body name="p200_plunger" pos="0 0 {_mj(g.plunger_z_m)}">
        <inertial pos="0 0 0" mass="{_mj(g.plunger_mass_kg)}" diaginertia="1e-6 1e-6 1e-6"/>
        <joint name="p200_plunger_slide" type="slide" axis="0 0 -1"
               limited="true" range="0 {_mj(g.plunger_travel_m)}" stiffness="40" damping="0.5"/>
        <geom type="cylinder" size="{_mj(g.plunger_radius_m)} {_mj(g.plunger_half_height_m)}" rgba="0.15 0.15 0.18 1"
              contype="0" conaffinity="0"/>
      </body>
      <body name="p200_ejector" pos="{ejector}">
        <inertial pos="0 0 0" mass="{_mj(g.ejector_mass_kg)}" diaginertia="1e-6 1e-6 1e-6"/>
        <joint name="p200_ejector_slide" type="slide" axis="0 0 -1"
               limited="true" range="0 {_mj(g.ejector_travel_m)}" stiffness="80" damping="0.8"/>
        <geom type="box" size="{ejector_size}" rgba="0.55 0.55 0.58 1"
              contype="0" conaffinity="0"/>
      </body>
    </body>
"""


def electric_tip_bodies_xml() -> str:
    """Free tips near the yellow tip box (press-fit via equality weld)."""
    tips = []
    g = ARM
    for i, (x, y, z) in enumerate(ARM_TIP_ORIGINS):
        tips.append(
            f"""
    <body name="tip_p200_{i}" pos="{x} {y} {z}">
      <freejoint name="tip_p200_{i}_free"/>
      <inertial pos="0 0 0" mass="{_mj(g.tip_mass_kg)}" diaginertia="2e-8 2e-8 1e-8"/>
      <geom name="tip_p200_{i}_geom" type="cylinder" size="{_mj(g.tip_radius_m)} {_mj(g.tip_half_height_m)}"
            rgba="0.92 0.92 0.88 1" friction="0.8 0.1 0.01"
            solref="0.004 1" solimp="0.9 0.95 0.001"/>
      <site name="tip_p200_{i}_mouth" pos="0 0 {_mj(g.tip_half_height_m)}" size="0.002" rgba="0 1 0 1"/>
    </body>
"""
        )
    return "".join(tips)


def electric_tip_welds_xml() -> str:
    """Inactive tip welds — enable at runtime after seat_tip passes."""
    lines = []
    for i in range(len(ARM_TIP_ORIGINS)):
        lines.append(
            f'    <weld name="weld_tip_p200_{i}" body1="pipette_p200" body2="tip_p200_{i}" '
            f'anchor="0 0 -0.15" active="false"/>'
        )
    return "\n".join(lines) + "\n"


def electric_actuators_xml() -> str:
    """Empty: panda.xml already owns ``<actuator>``; drive slides via qpos instead."""
    return ""


def electric_liquid_deck_xml() -> str:
    """Source + dest tubes with immersion sites for IK pipette work."""
    g = ARM
    plate = " ".join(_mj(v) for v in g.deck_plate_pos)
    plate_size = " ".join(_mj(v) for v in g.deck_plate_half_m)
    parts = [
        '    <body name="pipette_liquid_deck" pos="0 0 0">',
        f'      <geom type="box" size="{plate_size}" pos="{plate}"',
        '            rgba="0.35 0.38 0.40 1" contype="0" conaffinity="0"/>',
    ]
    for tube in ARM_DECK_TUBES:
        parts.append(
            f"""
      <body name="{tube.name}_tube" pos="{_mj(tube.x)} {_mj(tube.y)} {_mj(tube.z)}">
        <geom type="cylinder" size="{_mj(g.tube_radius_m)} {_mj(g.tube_half_height_m)}" rgba="{tube.rgba}"
              friction="1.2 0.1 0.01" contype="0" conaffinity="0"/>
        <site name="{tube.name}" pos="0 0 {_mj(g.tube_mouth_z_m)}" size="0.004" rgba="0.2 0.9 0.4 1"/>
        <site name="{tube.name}_bottom" pos="0 0 {_mj(g.tube_bottom_z_m)}" size="0.003" rgba="0.2 0.6 0.9 1"/>
      </body>
"""
        )
    parts.append("    </body>")
    return "\n".join(parts)


# Nominal rack XYZ for tip resets (shared with LabArmSim). Source: labrules geometry.
TIP_P200_ORIGINS = ARM_TIP_ORIGINS

# Planned blue-box rack south of yellow P200 (clears centrifuge keep-out Y≥0.17).
TIP_P1000_ORIGINS_PLANNED: tuple[tuple[float, float, float], ...] = (
    (0.53, 0.02, 0.08),
    (0.57, 0.02, 0.08),
    (0.53, 0.06, 0.08),
    (0.57, 0.06, 0.08),
)

# Live P1000 tip origins (MuJoCo free bodies + inactive welds on electric cell).
TIP_P1000_ORIGINS: tuple[tuple[float, float, float], ...] = TIP_P1000_ORIGINS_PLANNED


def n_p200_tips() -> int:
    """Count of authored P200 tip origins on the electric tip rack."""
    return len(TIP_P200_ORIGINS)


def n_p1000_tips() -> int:
    """Count of live (or planned-as-live) P1000 tip origins."""
    return len(TIP_P1000_ORIGINS)


def tip_rack_inventory_snapshot() -> dict[str, object]:
    """Compact tip-rack counts for overnight / CI artifacts."""
    return {
        "n_p200": n_p200_tips(),
        "n_p1000": n_p1000_tips(),
        "n_p1000_planned": len(TIP_P1000_ORIGINS_PLANNED),
        "p1000_live_matches_planned": TIP_P1000_ORIGINS == TIP_P1000_ORIGINS_PLANNED,
        "n_tips_total": n_p200_tips() + n_p1000_tips(),
        "p200_origins": [list(p) for p in TIP_P200_ORIGINS],
        "p1000_origins": [list(p) for p in TIP_P1000_ORIGINS],
    }


def n_tips_total() -> int:
    """P200 + P1000 tip origins currently authored on the electric cell."""
    return n_p200_tips() + n_p1000_tips()


# Blue P1000 tip geom (slightly larger than yellow P200).
_P1000_TIP_RADIUS_M = 0.005
_P1000_TIP_HALF_HEIGHT_M = 0.028
_P1000_TIP_MASS_KG = 0.0015


def electric_p1000_tip_bodies_xml() -> str:
    """Free blue-box P1000 tips south of the yellow P200 rack."""
    tips = []
    for i, (x, y, z) in enumerate(TIP_P1000_ORIGINS):
        tips.append(
            f"""
    <body name="tip_p1000_{i}" pos="{x} {y} {z}">
      <freejoint name="tip_p1000_{i}_free"/>
      <inertial pos="0 0 0" mass="{_mj(_P1000_TIP_MASS_KG)}" diaginertia="3e-8 3e-8 1.5e-8"/>
      <geom name="tip_p1000_{i}_geom" type="cylinder" size="{_mj(_P1000_TIP_RADIUS_M)} {_mj(_P1000_TIP_HALF_HEIGHT_M)}"
            rgba="0.25 0.45 0.85 1" friction="0.8 0.1 0.01"
            solref="0.004 1" solimp="0.9 0.95 0.001"/>
      <site name="tip_p1000_{i}_mouth" pos="0 0 {_mj(_P1000_TIP_HALF_HEIGHT_M)}" size="0.002" rgba="0 0.6 1 1"/>
    </body>
"""
        )
    return "".join(tips)


def electric_p1000_tip_welds_xml() -> str:
    """Inactive tip welds to ``pipette_p1000`` — enable after seat_tip passes."""
    lines = []
    for i in range(len(TIP_P1000_ORIGINS)):
        lines.append(
            f'    <weld name="weld_tip_p1000_{i}" body1="pipette_p1000" body2="tip_p1000_{i}" '
            f'anchor="0 0 -0.18" active="false"/>'
        )
    return ("\n".join(lines) + "\n") if lines else ""

def p1000_live_matches_planned() -> bool:
    """True when live P1000 origins equal the planned rack layout."""
    return TIP_P1000_ORIGINS == TIP_P1000_ORIGINS_PLANNED

def tip_origins_by_kind() -> dict[str, list[list[float]]]:
    """Tip origin lists keyed by rack kind."""
    return {
        "yellow": [list(p) for p in TIP_P200_ORIGINS],
        "blue": [list(p) for p in TIP_P1000_ORIGINS],
    }

def tip_rack_kinds() -> tuple[str, ...]:
    """Rack kind labels present on the electric tip deck."""
    return ("yellow", "blue")

def n_tip_rack_kinds() -> int:
    """How many tip rack kinds the electric deck exposes."""
    return len(tip_rack_kinds())

def tip_origin_count(kind: str) -> int:
    """Tip origin count for ``yellow``/``blue`` (0 if unknown kind)."""
    d = tip_origins_by_kind()
    return len(d.get(str(kind), []))

def tip_rack_balanced() -> bool:
    """True when P200 and P1000 tip counts match."""
    return n_p200_tips() == n_p1000_tips()

def tip_deck_summary() -> dict[str, object]:
    """Compact tip-deck summary for overnight / CI."""
    return {
        "n_kinds": n_tip_rack_kinds(),
        "kinds": list(tip_rack_kinds()),
        "n_total": n_tips_total(),
        "balanced": tip_rack_balanced(),
        "p1000_matches_planned": p1000_live_matches_planned(),
    }

