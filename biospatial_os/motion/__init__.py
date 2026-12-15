"""Motion layer: IK-based pick & place. Swap point for MoveIt 2 (OMPL/STOMP).

Backends (same public surface; inject via ``planner_mod=`` or
``biospatial_os.motion.planner_registry.resolve_planner``):

* ``planner`` — default closed-loop IK + approach/retreat waypoints
* ``isaac_planner`` — Lula IK on Isaac Sim
* ``sampling_collision_planner`` — E3' SamplingCollisionPlanner (PyBullet
  closest-points queries + sampling; no MoveIt/ROS2)
"""
