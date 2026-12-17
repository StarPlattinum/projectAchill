import csv
import tempfile
import unittest
from pathlib import Path

import cv2
import numpy as np

from achill.perception.detector import Detection
from achill.runlog import RunLog
from achill.sources import ReplaySource, SourceError

FIXTURE = Path(__file__).parent / "fixtures" / "s1_frame_legs.jpg"


class ReplaySourceTest(unittest.TestCase):
    def test_image_is_returned_once(self):
        src = ReplaySource(FIXTURE)
        self.assertEqual(src.read().shape, (720, 1280, 3))
        self.assertIsNone(src.read())
        src.close()

    def test_video_frames(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "clip.avi"
            w = cv2.VideoWriter(str(path), cv2.VideoWriter_fourcc(*"MJPG"), 10, (64, 48))
            for i in range(3):
                w.write(np.full((48, 64, 3), i * 50, np.uint8))
            w.release()
            src = ReplaySource(path)
            frames = []
            while (img := src.read()) is not None:
                frames.append(img)
            src.close()
            self.assertEqual(len(frames), 3)

    def test_missing_file(self):
        with self.assertRaisesRegex(SourceError, "not found"):
            ReplaySource("nope.mp4")

    def test_unsupported_type(self):
        with tempfile.NamedTemporaryFile(suffix=".txt", delete=False) as f:
            path = f.name
        try:
            with self.assertRaisesRegex(SourceError, "Unsupported"):
                ReplaySource(path)
        finally:
            Path(path).unlink()


class SdkConnTypeTest(unittest.TestCase):
    def test_returns_sdk_constant_object(self):
        # regression: the SDK uses `is`, a config string must be mapped to its object
        from robomaster import conn as rm_conn
        from achill.sources import sdk_conn_type
        from_config = "".join(["s", "ta"])  # a non-interned "sta", like tomllib produces
        self.assertIsNot(from_config, rm_conn.CONNECTION_WIFI_STA)
        self.assertIs(sdk_conn_type(from_config), rm_conn.CONNECTION_WIFI_STA)
        self.assertIs(sdk_conn_type("ap"), rm_conn.CONNECTION_WIFI_AP)


class RunLogTest(unittest.TestCase):
    def test_writes_rows_and_summary(self):
        with tempfile.TemporaryDirectory() as d:
            log = RunLog(d, "test")
            log.log(0, 8.0, [Detection(0, 0, 10, 20, 0.9)])
            log.log(1, 10.0, [])
            s = log.close()
            self.assertEqual(s["frames"], 2)
            self.assertEqual(s["infer_ms_median"], 9.0)
            with open(s["log"], newline="") as f:
                rows = list(csv.DictReader(f))
            self.assertEqual([r["persons"] for r in rows], ["1", "0"])
            self.assertEqual(rows[0]["top_score"], "0.900")


if __name__ == "__main__":
    unittest.main()
