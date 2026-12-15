"""6DoF pose estimation (PCA) and ICP refinement tests."""
import math

import numpy as np

from biospatial_os.perception.pose import (
    estimate_pose_pca,
    icp_point_to_point,
    refine_pose_with_model,
)


def _box_surface(extents, n=2000, rng=None):
    """Sample points on the surface of an axis-aligned box centred at origin."""
    rng = rng or np.random.default_rng(0)
    hx, hy, hz = np.asarray(extents) / 2.0
    pts = rng.uniform(-1, 1, size=(n, 3)) * np.array([hx, hy, hz])
    # snap each point to its nearest face so the cloud is a hollow box
    axis = rng.integers(0, 3, size=n)
    sign = rng.choice([-1.0, 1.0], size=n)
    half = np.array([hx, hy, hz])
    pts[np.arange(n), axis] = sign * half[axis]
    return pts


def rot_z(yaw):
    c, s = math.cos(yaw), math.sin(yaw)
    return np.array([[c, -s, 0], [s, c, 0], [0, 0, 1.0]])


def test_pca_recovers_yaw_and_translation():
    extents = (0.128, 0.086, 0.022)  # 96-well-plate-ish: lx > ly > lz
    yaw = 0.5
    t = np.array([0.42, -0.05, 0.31])
    pts = _box_surface(extents)
    world = (rot_z(yaw) @ pts.T).T + t

    R, c, ext = estimate_pose_pca(world)

    assert np.allclose(c, t, atol=2e-3)
    recovered_yaw = math.atan2(R[1, 0], R[0, 0])
    assert abs(recovered_yaw - yaw) < 0.1
    # extents recovered in major->minor order
    assert ext[0] > ext[1] > ext[2]
    assert np.allclose(sorted(ext, reverse=True),
                       sorted(extents, reverse=True), atol=5e-3)


def test_icp_refines_small_transform():
    rng = np.random.default_rng(1)
    model = _box_surface((0.10, 0.08, 0.03), n=800, rng=rng)
    yaw = 0.08
    t = np.array([0.01, -0.008, 0.005])
    target = (rot_z(yaw) @ model.T).T + t

    R, tt, rmse = icp_point_to_point(model, target, max_iter=40)
    # residual is bounded by the surface sampling spacing, not zero
    assert rmse < 6e-3
    aligned = (R @ model.T).T + tt
    assert np.mean(np.linalg.norm(aligned - target, axis=1)) < 6e-3


def test_trimmed_icp_tolerates_outliers():
    rng = np.random.default_rng(3)
    model = _box_surface((0.10, 0.08, 0.03), n=600, rng=rng)
    t = np.array([0.008, -0.006, 0.004])
    target = model + t
    # contaminate the source with far-away junk ("flying pixels")
    junk = rng.uniform(-0.5, 0.5, size=(60, 3))
    source = np.concatenate([model, junk])

    _, tt, _ = icp_point_to_point(source, target, max_iter=40, trim=0.85)
    assert np.linalg.norm(tt - t) < 4e-3


def test_model_refinement_recovers_true_centre_from_top_view():
    """The BioPose-6D claim the sim demo relies on: a top-down camera only sees
    an object's top surface, so the visible-cloud centroid sits half a height
    above the true centre — registering the partial view onto the model cloud
    recovers the actual centre (and tightens XY under sensor noise).

    (Deliberately *not* tested: recovering from heavy occlusion. A plate's thin
    side walls cannot anchor in-plane translation for point-to-point ICP, which
    is exactly why the pipeline parks the arm out of view before perceiving
    instead of hoping registration will undo occlusion.)
    """
    rng = np.random.default_rng(6)
    extents = (0.128, 0.086, 0.022)
    t_true = np.array([0.42, -0.05, 0.311])
    model = _box_surface(extents, n=3000, rng=rng)
    world = (rot_z(0.3) @ model.T).T + t_true

    # visible: the top face, with a realistic sprinkle of depth noise
    top = world[world[:, 2] > t_true[2] + 0.008]
    top = top + rng.normal(0.0, 0.0015, size=top.shape)

    R0, c0, _ = estimate_pose_pca(top)
    assert c0[2] - t_true[2] > 0.008  # centroid rides ~height/2 too high

    R, t, rmse = refine_pose_with_model(top, model, R0=R0, t0=c0)
    assert abs(t[2] - t_true[2]) < 0.002          # true centre height recovered
    assert np.linalg.norm(t[:2] - t_true[:2]) < 0.002
    assert rmse < 0.004
