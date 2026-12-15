"""In-process /tf store (TFTree) tests."""
from biospatial_os.interfaces.messages import LabwarePose
from biospatial_os.interfaces.tf_frames import TFTree


def _pose(label, x):
    return LabwarePose(label=label, translation=(x, 0.0, 0.3), key=label)


def test_publish_and_lookup():
    tf = TFTree()
    assert tf.lookup("96-well plate") is None
    tf.publish(_pose("96-well plate", 0.4))
    got = tf.lookup("96-well plate")
    assert got is not None
    assert got.translation[0] == 0.4


def test_publish_overwrites_latest():
    tf = TFTree()
    tf.publish(_pose("centrifuge", 0.1))
    tf.publish(_pose("centrifuge", 0.5))  # a newer /tf broadcast
    assert tf.lookup("centrifuge").translation[0] == 0.5
    assert tf.labels() == ["centrifuge"]


def test_publish_all_and_clear():
    tf = TFTree()
    tf.publish_all([_pose("a", 0.1), _pose("b", 0.2)])
    assert set(tf.labels()) == {"a", "b"}
    tf.clear()
    assert tf.labels() == []
    assert tf.lookup("a") is None
