import unittest

from achill.config import FollowConfig
from achill.safety import MotionGuard
from achill.system1.controller import Command

# Real S1 log, run 2026-12-17 15:30, t = 4.60 .. 6.13 s, while the chassis
# direction sign was wrong: (t_s, gimbal_rel_yaw, gimbal yaw cmd, chassis yaw cmd).
# The chassis was told to bring the angle back (+30 deg/s) but the angle grew.
WRONG_SIGN_RUN = [
    (4.603, 46.9, 0.0, 2.8), (4.628, 50.1, 0.0, 7.7), (4.661, 50.1, 0.0, 7.7),
    (4.693, 52.0, 0.0, 10.5), (4.724, 55.1, 0.0, 15.2), (4.761, 57.4, 0.0, 18.6),
    (4.795, 57.4, 0.0, 18.6), (4.827, 62.4, 0.0, 26.1), (4.862, 62.4, 0.0, 26.1),
    (4.894, 65.9, 0.0, 30.0), (4.928, 71.1, 0.0, 30.0), (4.953, 71.1, 0.0, 30.0),
    (4.995, 71.1, 0.0, 30.0), (5.03, 75.5, 0.0, 30.0), (5.062, 77.3, 0.0, 30.0),
    (5.094, 77.3, 0.0, 30.0), (5.128, 79.5, 0.0, 30.0), (5.161, 80.6, 0.0, 30.0),
    (5.196, 80.6, 0.0, 30.0), (5.256, 80.0, 0.0, 30.0), (5.271, 78.4, 0.0, 30.0),
    (5.297, 74.6, 0.0, 30.0), (5.34, 74.6, 0.0, 30.0), (5.363, 72.5, 0.0, 30.0),
    (5.394, 72.5, 0.0, 30.0), (5.424, 70.6, 0.0, 30.0), (5.463, 68.9, 0.0, 30.0),
    (5.492, 68.9, 0.0, 30.0), (5.526, 67.1, 0.0, 0.0), (5.563, 68.3, 25.8, 30.0),
    (5.597, 68.3, 25.7, 30.0), (5.618, 70.1, 25.6, 30.0), (5.66, 72.6, 25.3, 30.0),
    (5.691, 72.6, 24.5, 30.0), (5.731, 79.7, 23.2, 30.0), (5.753, 85.2, 21.4, 30.0),
    (5.785, 85.2, 18.5, 30.0), (5.831, 93.6, 14.7, 30.0), (5.854, 93.6, 7.0, 30.0),
    (5.883, 101.4, 0.0, 30.0), (5.931, 110.8, 0.0, 30.0), (5.964, 110.8, -7.4, 30.0),
    (5.996, 114.1, -8.1, 30.0), (6.024, 115.8, -8.4, 30.0), (6.052, 115.8, -13.5, 30.0),
    (6.097, 112.6, -13.9, 30.0), (6.127, 112.6, 0.0, 30.0),
]


class Clock:
    t = 0.0

    def __call__(self):
        return self.t


def replay(rows, cfg=None):
    clock = Clock()
    guard = MotionGuard(cfg or FollowConfig(), clock=clock)
    for t, rel, yaw, chassis in rows:
        clock.t = t
        fault = guard.check(rel, Command(yaw_speed=yaw, chassis_yaw_speed=chassis))
        if fault:
            return t, fault
    return None, None


def simulate(seconds, rel0, yaw, chassis, actual_chassis=None, hz=30):
    """Angle evolves by gimbal speed minus the chassis speed actually turned."""
    actual = chassis if actual_chassis is None else actual_chassis
    rows, rel = [], rel0
    for i in range(int(seconds * hz)):
        rows.append((i / hz, rel, yaw, chassis))
        rel += (yaw - actual) / hz
    return rows


class MotionGuardTest(unittest.TestCase):
    def test_real_wrong_sign_run_is_stopped_before_the_range_limit(self):
        t, fault = replay(WRONG_SIGN_RUN)
        self.assertIsNotNone(fault)
        self.assertIn("wrong way", fault)
        self.assertLess(t, 5.9)      # angle still < 100 deg, range guard (120) not needed

    def test_chassis_turning_the_wrong_way_is_detected(self):
        rows = simulate(3.0, 50.0, yaw=0.0, chassis=30.0, actual_chassis=-30.0)
        t, fault = replay(rows)
        self.assertIsNotNone(fault)
        self.assertLessEqual(t, 1.1)

    def test_correct_catch_up_is_fine(self):
        rows = simulate(3.0, 80.0, yaw=0.0, chassis=30.0)          # angle comes back
        self.assertEqual(replay(rows), (None, None))

    def test_person_outrunning_the_chassis_is_fine(self):
        # gimbal tracks outward at 40 deg/s, chassis only 30 -> angle grows 10 deg/s, as expected
        rows = simulate(5.0, 50.0, yaw=40.0, chassis=30.0)
        self.assertEqual(replay(rows), (None, None))

    def test_angle_outside_range(self):
        cfg = FollowConfig(gimbal_yaw_limit_deg=120.0)
        t, fault = replay([(0.0, 121.0, 0.0, 0.0)], cfg)
        self.assertIn("outside", fault)
        t, fault = replay([(0.0, 269.0, 0.0, 30.0)], cfg)       # frozen reading at the stop
        self.assertIn("outside", fault)

    def test_standing_still_is_fine(self):
        self.assertEqual(replay(simulate(3.0, 10.0, 0.0, 0.0)), (None, None))


if __name__ == "__main__":
    unittest.main()
