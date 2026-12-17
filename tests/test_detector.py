import unittest
from pathlib import Path

import cv2
import numpy as np

from achill import models
from achill.perception.detector import PersonDetector

FIXTURE = Path(__file__).parent / "fixtures" / "s1_frame_legs.jpg"
SPEC = models.get("yolox_nano")


@unittest.skipUnless(SPEC.path.exists(), "model missing - run: python -m achill.models")
class DetectorTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.det = PersonDetector(SPEC.path)

    def test_finds_person_legs_in_s1_frame(self):
        img = cv2.imread(str(FIXTURE))
        dets = self.det.detect(img)
        self.assertEqual(len(dets), 1)
        d = dets[0]
        self.assertGreater(d.score, 0.7)
        # the legs are in the left part of the frame
        self.assertLess((d.x1 + d.x2) / 2, img.shape[1] / 2)
        self.assertTrue(0 <= d.x1 < d.x2 <= img.shape[1])
        self.assertTrue(0 <= d.y1 < d.y2 <= img.shape[0])

    def test_empty_image_has_no_person(self):
        img = np.full((720, 1280, 3), 128, np.uint8)
        self.assertEqual(self.det.detect(img), [])

    def test_missing_model_file(self):
        with self.assertRaises(FileNotFoundError):
            PersonDetector(Path("missing.onnx"))


if __name__ == "__main__":
    unittest.main()
