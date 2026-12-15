"""Isaac Sim backend for BioSpatial OS (see docs/isaac-integration.md).

Import order matters: create the SimulationApp via `sim_isaac.app.boot()`
before importing `world` / `cameras` (they pull in isaacsim.core and pxr,
which only exist inside a running Kit app).
"""
