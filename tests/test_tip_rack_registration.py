import numpy as np

from biospatial_os.sim_mujoco.tip_rack_registration import (
    MM, ErrorModel, RackSpec, kabsch, rot, tip_errors,
)


def test_kabsch_recovers_pose():
    fid = RackSpec().fiducial_points()
    R = rot(0.01, -0.02, 0.15)
    t = np.array([0.01, -0.005, 0.002])
    R_e, t_e = kabsch(fid, (R @ fid.T).T + t)
    assert np.allclose(R_e, R, atol=1e-9) and np.allclose(t_e, t, atol=1e-9)


def test_zero_noise_gives_zero_tip_error():
    em = ErrorModel(sigma_marker=0.0, sigma_seat=0.0, sigma_robot=0.0, sigma_robot_deg=0.0)
    e = tip_errors(np.random.default_rng(0), em=em)
    assert e["lateral"].shape == (96,)
    assert e["lateral"].max() < 1e-9 and np.abs(e["along"]).max() < 1e-9
    assert e["tilt_deg"].max() < 1e-6


def test_marker_noise_grows_tip_error():
    rng = np.random.default_rng(1)
    small = np.mean([tip_errors(rng, em=ErrorModel(sigma_marker=0.25 * MM))["lateral"].mean()
                     for _ in range(20)])
    big = np.mean([tip_errors(rng, em=ErrorModel(sigma_marker=2.0 * MM))["lateral"].mean()
                   for _ in range(20)])
    assert big > 2 * small
