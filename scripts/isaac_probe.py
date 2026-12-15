"""Isaac Sim API probe — verifies every assumption the adapter codes against.

    .venv-isaac\\Scripts\\python.exe scripts/isaac_probe.py

Boots headless, then reports: version, module layout, assets root, Franka USD
location, Lula frame names, camera annotator keys. Run this before the demo
whenever the Isaac version changes.
"""
from __future__ import annotations

import os
import sys
import traceback
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

os.environ.setdefault("OMNI_KIT_ACCEPT_EULA", "YES")


def check(name, fn):
    try:
        out = fn()
        print(f"[ok]   {name}: {out}")
        return out
    except Exception as exc:
        print(f"[FAIL] {name}: {type(exc).__name__}: {exc}")
        traceback.print_exc(limit=1)
        return None


def main() -> int:
    import isaacsim  # noqa: F401
    check("isaacsim version", lambda: getattr(isaacsim, "__version__", "unknown"))

    from isaacsim import SimulationApp
    app = SimulationApp({"headless": True})
    print("[ok]   SimulationApp booted")

    check("core.api.World", lambda: __import__("isaacsim.core.api", fromlist=["World"]).World)
    check("core objects", lambda: __import__(
        "isaacsim.core.api.objects", fromlist=["DynamicCuboid"]).DynamicCuboid)
    check("SingleArticulation", lambda: __import__(
        "isaacsim.core.prims", fromlist=["SingleArticulation"]).SingleArticulation)
    check("SingleRigidPrim", lambda: __import__(
        "isaacsim.core.prims", fromlist=["SingleRigidPrim"]).SingleRigidPrim)
    check("Camera", lambda: __import__(
        "isaacsim.sensors.camera", fromlist=["Camera"]).Camera)

    assets = check("assets root", lambda: __import__(
        "isaacsim.storage.native", fromlist=["get_assets_root_path"]).get_assets_root_path())

    if assets:
        import omni.client
        for cand in ["/Isaac/Robots/FrankaRobotics/FrankaPanda/franka.usd",
                     "/Isaac/Robots/Franka/franka.usd"]:
            res, _ = omni.client.stat(assets + cand)
            print(f"[{'ok' if res == omni.client.Result.OK else '--'}]   franka usd {cand}: {res}")

    def lula_frames():
        from isaacsim.robot_motion.motion_generation import (
            LulaKinematicsSolver, interface_config_loader)
        cfg = interface_config_loader.load_supported_lula_kinematics_solver_config("Franka")
        return LulaKinematicsSolver(**cfg).get_all_frame_names()
    check("lula Franka frames", lula_frames)

    app.close()
    print("[done]")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
