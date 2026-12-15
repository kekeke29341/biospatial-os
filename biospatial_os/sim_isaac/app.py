"""SimulationApp bootstrap (must run before any other isaacsim import)."""
from __future__ import annotations

import os

_app = None
_headless = True


def boot(headless: bool = True):
    """Create (once) and return the Isaac Sim application."""
    global _app, _headless
    if _app is not None:
        return _app
    os.environ.setdefault("OMNI_KIT_ACCEPT_EULA", "YES")
    from isaacsim import SimulationApp
    _headless = headless
    _app = SimulationApp({"headless": headless})
    return _app


def is_gui() -> bool:
    return _app is not None and not _headless


def get_app():
    if _app is None:
        raise RuntimeError("call sim_isaac.app.boot() first")
    return _app


def update(n: int = 1) -> None:
    """Pump the Kit update loop (renders and flushes annotators)."""
    for _ in range(n):
        get_app().update()
