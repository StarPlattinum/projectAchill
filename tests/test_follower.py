import unittest

from achill.config import FollowConfig
from achill.perception.detector import Detection
from achill.perception.tracker import Tracker
from achill.system1.controller import STOP
from achill.system1.follower import Follower, State

W, H = 1280, 720


def person(x, y=100, score=0.9):
    return Detection(x, y, x + 120, y + 300, score)


class FakeClock:
    def __init__(self):
        self.t = 0.0

    def __call__(self):
        return self.t


class FollowerTest(unittest.TestCase):
    def setUp(self):
        self.clock = FakeClock()
        self.tracker = Tracker(confirm_hits=3, max_missed=2)
        self.cfg = FollowConfig(lost_search_s=1.5, search_yaw_speed=30.0)
        self.f = Follower(self.cfg, self.tracker, clock=self.clock)

    def feed(self, dets):
        return self.f.step(self.tracker.update(dets), W, H)

    def test_waits_until_person_confirmed(self):
        self.assertEqual(self.feed([person(600)]).state, State.WAIT)
        self.assertEqual(self.feed([person(600)]).state, State.WAIT)
        s = self.feed([person(600)])
        self.assertEqual(s.state, State.FOLLOW)
        self.assertEqual(s.target_id, 1)

    def test_weak_detection_does_not_become_target(self):
        # regression, S1 run 2026-12-17 15:41: a 0.40 detection was locked on
        for _ in range(5):
            s = self.feed([person(600, score=0.40)])
        self.assertEqual((s.state, s.target_id, s.command), (State.WAIT, None, STOP))

    def test_strong_person_chosen_over_older_weak_one(self):
        for _ in range(3):
            self.feed([person(100, score=0.40)])                    # track 1, weak
        for _ in range(3):
            s = self.feed([person(100, score=0.40), person(900, score=0.88)])
        self.assertEqual((s.state, s.target_id), (State.FOLLOW, 2))

    def test_locked_target_kept_when_score_dips(self):
        for _ in range(3):
            self.feed([person(600, score=0.9)])
        s = self.feed([person(602, score=0.45)])
        self.assertEqual((s.state, s.target_id), (State.FOLLOW, 1))

    def test_nobody_means_stop(self):
        s = self.feed([])
        self.assertEqual((s.state, s.command), (State.WAIT, STOP))

    def test_keeps_first_person_when_second_appears(self):
        for _ in range(3):
            self.feed([person(300)])
        for _ in range(5):
            s = self.feed([person(300), person(900)])
        self.assertEqual(s.target_id, 1)

    def test_lost_searches_towards_last_side_then_gives_up(self):
        for _ in range(3):
            self.feed([person(1000)])            # target right of centre
        s = self.feed([])
        self.assertEqual(s.state, State.LOST)
        self.assertEqual(s.command.forward_speed, 0.0)
        self.assertEqual(s.command.yaw_speed, 30.0)
        self.clock.t = 1.0
        self.assertEqual(self.feed([]).state, State.LOST)
        self.clock.t = 2.0
        s = self.feed([])
        self.assertEqual((s.state, s.target_id, s.command), (State.WAIT, None, STOP))

    def test_lost_left_searches_left(self):
        for _ in range(3):
            self.feed([person(100)])
        self.assertEqual(self.feed([]).command.yaw_speed, -30.0)

    def test_lost_while_centred_holds_still(self):
        # regression, S1 run 2026-12-17: target lost while centred (err +0.003)
        # -> robot searched right at 30 deg/s away from the person
        for _ in range(3):
            self.feed([person(580)])            # centre 640 -> err 0.0
        s = self.feed([])
        self.assertEqual(s.state, State.LOST)
        self.assertEqual(s.command.yaw_speed, 0.0)

    def test_search_uses_last_clear_side(self):
        for _ in range(3):
            self.feed([person(1000)])           # clearly right
        self.feed([person(990)])
        s = self.feed([person(940)])            # err > deadzone still -> side right
        self.assertEqual(self.feed([]).command.yaw_speed, 30.0)

    def test_lost_keeps_gimbal_in_free_range(self):
        for _ in range(3):
            self.feed([person(1000)])
        s = self.f.step(self.tracker.update([]), W, H, gimbal_rel_yaw=60.0)
        self.assertEqual(s.state, State.LOST)
        self.assertGreater(s.command.chassis_yaw_speed, 0)

    def test_reacquires_same_track(self):
        for _ in range(3):
            self.feed([person(600)])
        self.assertEqual(self.feed([]).state, State.LOST)
        s = self.feed([person(605)])
        self.assertEqual((s.state, s.target_id), (State.FOLLOW, 1))

    def test_takes_next_person_after_giving_up(self):
        for _ in range(3):
            self.feed([person(300)])
        self.feed([])
        self.clock.t = 2.0
        self.feed([])                               # gives up -> WAIT
        for _ in range(3):
            s = self.feed([person(900)])
        self.assertEqual(s.state, State.FOLLOW)
        self.assertNotEqual(s.target_id, 1)


if __name__ == "__main__":
    unittest.main()
