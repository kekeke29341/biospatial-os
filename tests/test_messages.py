"""Rotation-conversion and LabwarePose message tests."""
import math

import numpy as np

from biospatial_os.interfaces.messages import (
    LabwarePose,
    MotionPrimitive,
    TaskGraph,
    TaskStep,
    matrix_to_quaternion,
    quaternion_to_matrix,
    quaternion_to_euler,
)


def _rot_z(yaw):
    c, s = math.cos(yaw), math.sin(yaw)
    return np.array([[c, -s, 0], [s, c, 0], [0, 0, 1.0]])


def _rot_x(roll):
    c, s = math.cos(roll), math.sin(roll)
    return np.array([[1, 0, 0], [0, c, -s], [0, s, c]], dtype=float)


def test_matrix_quaternion_roundtrip_identity():
    q = matrix_to_quaternion(np.eye(3))
    assert np.allclose(quaternion_to_matrix(q), np.eye(3), atol=1e-9)


def test_matrix_quaternion_roundtrip_general():
    R = _rot_z(0.7) @ _rot_x(0.3)
    q = matrix_to_quaternion(R)
    # quaternion is unit-norm
    assert math.isclose(np.linalg.norm(q), 1.0, abs_tol=1e-9)
    assert np.allclose(quaternion_to_matrix(q), R, atol=1e-9)


def test_matrix_quaternion_roundtrip_negative_trace():
    # rotation by pi about x: trace = -1, exercises the argmax/else branch
    R = _rot_x(math.pi)
    q = matrix_to_quaternion(R)
    assert np.allclose(quaternion_to_matrix(q), R, atol=1e-9)


def test_quaternion_to_euler_recovers_yaw():
    R = _rot_z(0.5)
    roll, pitch, yaw = quaternion_to_euler(matrix_to_quaternion(R))
    assert abs(roll) < 1e-9
    assert abs(pitch) < 1e-9
    assert math.isclose(yaw, 0.5, abs_tol=1e-9)


def test_quaternion_to_matrix_handles_zero_quaternion():
    assert np.allclose(quaternion_to_matrix((0.0, 0.0, 0.0, 0.0)), np.eye(3))


def test_labware_pose_from_matrix_and_accessors():
    R = _rot_z(0.5)
    t = np.array([0.4, -0.05, 0.31])
    pose = LabwarePose.from_matrix("96-well plate", R=R, t=t, key="well_plate",
                                   confidence=0.8)
    assert pose.label == "96-well plate"
    assert pose.key == "well_plate"
    assert np.allclose(pose.position, t, atol=1e-9)
    assert np.allclose(pose.rotation_matrix, R, atol=1e-9)
    _, _, yaw = pose.euler
    assert math.isclose(yaw, 0.5, abs_tol=1e-6)


def test_task_graph_to_dict_roundtrips_shape():
    graph = TaskGraph(
        instruction="move it",
        source="fallback",
        steps=[TaskStep(intent="Move plate", primitives=[
            MotionPrimitive(kind="pick", target_label="96-well plate"),
            MotionPrimitive(kind="place", target_label="96-well plate",
                            destination_label="centrifuge"),
        ])],
    )
    d = graph.to_dict()
    assert d["instruction"] == "move it"
    assert d["source"] == "fallback"
    assert len(d["steps"]) == 1
    prims = d["steps"][0]["primitives"]
    assert prims[0]["kind"] == "pick"
    assert prims[1]["destination_label"] == "centrifuge"
    assert prims[0]["params"] == {}
