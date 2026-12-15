"""OSS interface layer (analogous to `biospatial-ros2-interfaces`).

Message dataclasses and a world-frame pose store that mirror the ROS 2 message
definitions and `/tf` tree used in the target architecture. Keeping these
provider-agnostic lets the ROS 2 nodes, the PyBullet MVP, and future backends
speak the same vocabulary.
"""
