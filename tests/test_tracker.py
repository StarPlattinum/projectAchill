import unittest

from achill.perception.detector import Detection
from achill.perception.tracker import Tracker, iou


def box(x, y=100, w=100, h=300):
    return Detection(x, y, x + w, y + h, 0.9)


class IouTest(unittest.TestCase):
    def test_identical_and_disjoint(self):
        self.assertAlmostEqual(iou(box(0), box(0)), 1.0)
        self.assertEqual(iou(box(0), box(500)), 0.0)

    def test_half_overlap(self):
        self.assertAlmostEqual(iou(box(0), box(50)), 1 / 3)


class TrackerTest(unittest.TestCase):
    def test_moving_person_keeps_id(self):
        tr = Tracker(confirm_hits=3, max_missed=5)
        ids = {tr.update([box(100 + 5 * i)])[0].id for i in range(20)}
        self.assertEqual(ids, {1})

    def test_confirmed_after_hits(self):
        tr = Tracker(confirm_hits=3)
        t = tr.update([box(100)])[0]
        self.assertFalse(tr.confirmed(t))
        tr.update([box(100)])
        t = tr.update([box(100)])[0]
        self.assertTrue(tr.confirmed(t))

    def test_track_survives_short_gap_then_dropped(self):
        tr = Tracker(max_missed=3)
        tr.update([box(100)])
        for _ in range(3):
            tracks = tr.update([])
            self.assertEqual(len(tracks), 1)
            self.assertFalse(tracks[0].visible)
        self.assertEqual(tr.update([]), [])

    def test_reappearing_within_gap_keeps_id(self):
        tr = Tracker(max_missed=3)
        tr.update([box(100)])
        tr.update([])
        self.assertEqual(tr.update([box(102)])[0].id, 1)

    def test_two_people_get_two_ids(self):
        tr = Tracker()
        for i in range(5):
            tracks = tr.update([box(100 + i), box(800 - i)])
        self.assertEqual(sorted(t.id for t in tracks), [1, 2])
        self.assertTrue(all(t.visible for t in tracks))

    def test_box_changing_shape_in_place_keeps_id(self):
        # regression, S1 run 2026-12-17: the box of a standing person jumped
        # shape (IoU < 0.3) and the tracker started a new track -> false LOST
        tr = Tracker(iou_threshold=0.3, center_gate=0.15)
        old = Detection(100, 100, 220, 400, 0.9)
        new = Detection(40, 280, 280, 440, 0.9)
        self.assertLess(iou(old, new), 0.3)
        tr.update([old], frame_w=1280)
        tracks = tr.update([new], frame_w=1280)
        self.assertEqual([(t.id, t.visible) for t in tracks], [(1, True)])

    def test_without_frame_width_only_iou_is_used(self):
        tr = Tracker(iou_threshold=0.3)
        tr.update([Detection(100, 100, 220, 400, 0.9)])
        tracks = tr.update([Detection(40, 280, 280, 440, 0.9)])
        self.assertEqual(sorted(t.id for t in tracks), [1, 2])

    def test_center_gate_rejects_far_boxes(self):
        tr = Tracker(center_gate=0.15, max_missed=5)
        tr.update([box(100)], frame_w=1280)
        tracks = tr.update([box(500)], frame_w=1280)     # 400 px > 192 px gate
        self.assertEqual(sorted(t.id for t in tracks), [1, 2])

    def test_far_jump_is_a_new_track(self):
        tr = Tracker(max_missed=0)
        tr.update([box(100)])
        tracks = tr.update([box(900)])
        self.assertEqual([t.id for t in tracks], [2])


if __name__ == "__main__":
    unittest.main()
