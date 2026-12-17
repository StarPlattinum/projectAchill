import tempfile
import unittest
from dataclasses import replace
from pathlib import Path
from unittest import mock

from achill import models


class ModelsTest(unittest.TestCase):
    def test_known_model(self):
        spec = models.get("yolox_nano")
        self.assertEqual(spec.path.parent, models.MODEL_DIR)
        self.assertEqual(len(spec.sha256), 64)

    def test_unknown_model(self):
        with self.assertRaises(KeyError):
            models.get("nope")

    def test_checksum_detects_damage(self):
        with tempfile.TemporaryDirectory() as d:
            with mock.patch.object(models, "MODEL_DIR", Path(d)):
                spec = replace(models.get("yolox_nano"), filename="fake.onnx")
                self.assertFalse(models.is_valid(spec))          # missing
                spec.path.write_bytes(b"not a model")
                self.assertFalse(models.is_valid(spec))          # wrong content


if __name__ == "__main__":
    unittest.main()
