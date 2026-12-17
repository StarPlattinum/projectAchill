import unittest

from achill.config import FollowConfig
from achill.perception.detector import Detection
from achill.system1.controller import FollowController

W, H = 1280, 720


def centered(cx=0.5, height=0.25, top=100):
    """Box at horizontal position cx (0..1) with height as fraction of the frame."""
    bw, bh = 120, height * H
    x = cx * W - bw / 2
    return Detection(x, top, x + bw, top + bh, 0.9)


def ctrl(**over):
    cfg = FollowConfig(distance_k=1.0, distance_m=1.5, distance_smoothing=1.0, **over)
    return FollowController(cfg), cfg


class ControllerTest(unittest.TestCase):
    def test_centered_far_drives_forward_without_turning(self):
        c, cfg = ctrl()
        cmd, info = c.compute(centered(height=0.25), W, H)   # 1/0.25 = 4 m away
        self.assertEqual(cmd.yaw_speed, 0.0)
        self.assertAlmostEqual(info["distance_m"], 4.0)
        self.assertGreater(cmd.forward_speed, 0)
        self.assertLessEqual(cmd.forward_speed, cfg.max_forward_speed)

    def test_target_right_turns_right_left_turns_left(self):
        c, _ = ctrl()
        self.assertGreater(c.compute(centered(cx=0.7), W, H)[0].yaw_speed, 0)
        self.assertLess(c.compute(centered(cx=0.3), W, H)[0].yaw_speed, 0)

    def test_deadzone(self):
        c, cfg = ctrl()
        cmd, _ = c.compute(centered(cx=0.5 + cfg.yaw_deadzone / 2), W, H)
        self.assertEqual(cmd.yaw_speed, 0.0)

    def test_yaw_is_clamped(self):
        c, cfg = ctrl(yaw_gain=1000.0)
        cmd, _ = c.compute(centered(cx=0.95), W, H)
        self.assertEqual(cmd.yaw_speed, cfg.max_yaw_speed)

    def test_no_forward_at_target_distance(self):
        c, _ = ctrl()
        cmd, info = c.compute(centered(height=1 / 1.5 - 0.01), W, H)  # ~1.5 m
        self.assertEqual(cmd.forward_speed, 0.0)

    def test_no_forward_when_closer_than_target(self):
        c, _ = ctrl()
        self.assertEqual(c.compute(centered(height=0.9), W, H)[0].forward_speed, 0.0)

    def test_cut_off_at_top_never_drives(self):
        c, _ = ctrl()
        cmd, info = c.compute(centered(height=0.3, top=0), W, H)
        self.assertTrue(info["cut_top"])
        self.assertIsNone(info["distance_m"])
        self.assertEqual(cmd.forward_speed, 0.0)

    def test_real_s1_legs_frame_counts_as_cut_off(self):
        # detector box on tests/fixtures/s1_frame_legs.jpg starts at y1 = 3 px
        c, _ = ctrl()
        legs = Detection(0, 3, 485, 584, 0.86)
        cmd, info = c.compute(legs, W, H)
        self.assertTrue(info["cut_top"])
        self.assertEqual(cmd.forward_speed, 0.0)
        self.assertLess(cmd.yaw_speed, 0)          # legs are on the left

    def test_turn_first_when_far_off_centre(self):
        c, _ = ctrl()
        cmd, _ = c.compute(centered(cx=0.9, height=0.25), W, H)
        self.assertEqual(cmd.forward_speed, 0.0)
        self.assertGreater(cmd.yaw_speed, 0)

    # --- gimbal free range / chassis catch-up ---

    def test_chassis_still_while_gimbal_within_free_range(self):
        c, _ = ctrl()
        for rel in (-44.0, 0.0, 44.0):
            cmd, _ = c.compute(centered(height=0.9), W, H, gimbal_rel_yaw=rel)
            self.assertEqual(cmd.chassis_yaw_speed, 0.0)

    def test_chassis_follows_beyond_free_range_limited(self):
        c, cfg = ctrl(gimbal_free_yaw_deg=45.0, chassis_yaw_gain=1.5, max_chassis_yaw_speed=30.0)
        near = centered(height=0.9)                                  # no driving
        self.assertAlmostEqual(c.compute(near, W, H, 60.0)[0].chassis_yaw_speed, 22.5)
        self.assertAlmostEqual(c.compute(near, W, H, -60.0)[0].chassis_yaw_speed, -22.5)
        self.assertEqual(c.compute(near, W, H, 100.0)[0].chassis_yaw_speed, 30.0)

    def test_no_chassis_creep_within_tolerance(self):
        # regression, S1 run 2026-12-17 16:00: gimbal parked at 45.2 deg -> 0.3 deg/s forever
        c, _ = ctrl(gimbal_free_yaw_deg=45.0, chassis_tolerance_deg=3.0, chassis_yaw_gain=1.5)
        near = centered(height=0.9)
        for rel in (45.2, -47.9, 48.0):
            self.assertEqual(c.compute(near, W, H, rel)[0].chassis_yaw_speed, 0.0)
        self.assertAlmostEqual(c.compute(near, W, H, 49.0)[0].chassis_yaw_speed, 6.0)
        self.assertAlmostEqual(c.compute(near, W, H, -49.0)[0].chassis_yaw_speed, -6.0)

    def test_no_driving_while_gimbal_looks_sideways(self):
        c, _ = ctrl(drive_align_deg=20.0)
        cmd, _ = c.compute(centered(height=0.25), W, H, gimbal_rel_yaw=30.0)  # 4 m away
        self.assertEqual(cmd.forward_speed, 0.0)

    def test_chassis_aligns_while_driving(self):
        c, _ = ctrl(drive_align_deg=20.0, chassis_yaw_gain=1.5)
        cmd, _ = c.compute(centered(height=0.25), W, H, gimbal_rel_yaw=10.0)
        self.assertGreater(cmd.forward_speed, 0)
        self.assertAlmostEqual(cmd.chassis_yaw_speed, 15.0)

    def test_too_far_in_dead_band_turns_chassis_to_face_person(self):
        # regression, S1 run 2026-12-17 15:41, t = 12.1 s: err 0.033, estimated 2.1 m,
        # gimbal at +21.7 deg (between drive_align 20 and free range 45) -> robot stood still
        c, cfg = ctrl(drive_align_deg=20.0, gimbal_free_yaw_deg=45.0,     # distance_m = 1.5
                      chassis_yaw_gain=1.5, max_chassis_yaw_speed=30.0)
        person = centered(cx=0.533, height=1 / 2.1)                  # 2.1 m away
        cmd, info = c.compute(person, W, H, gimbal_rel_yaw=21.7)
        self.assertAlmostEqual(info["distance_m"], 2.1)
        self.assertEqual(cmd.forward_speed, 0.0)                     # not aligned yet
        self.assertEqual(cmd.chassis_yaw_speed, 30.0)                # turns towards the person

    def test_close_enough_keeps_gimbal_free(self):
        c, _ = ctrl()                                                     # distance_m = 1.5
        cmd, _ = c.compute(centered(height=1 / 1.5), W, H, gimbal_rel_yaw=30.0)
        self.assertEqual(cmd.chassis_yaw_speed, 0.0)

    def test_gimbal_never_turns_past_its_limit(self):
        c, _ = ctrl(gimbal_yaw_limit_deg=120.0)
        self.assertEqual(c.compute(centered(cx=0.8), W, H, 121.0)[0].yaw_speed, 0.0)
        self.assertLess(c.compute(centered(cx=0.2), W, H, 121.0)[0].yaw_speed, 0.0)  # back is ok

    def test_distance_is_smoothed(self):
        c = FollowController(FollowConfig(distance_k=1.0, distance_smoothing=0.5))
        c.compute(centered(height=0.5), W, H)              # 2 m
        _, info = c.compute(centered(height=0.25), W, H)   # 4 m raw
        self.assertAlmostEqual(info["distance_m"], 3.0)


if __name__ == "__main__":
    unittest.main()
