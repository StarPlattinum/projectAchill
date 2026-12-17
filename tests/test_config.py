import unittest

from achill import config


class ConfigTest(unittest.TestCase):
    def test_repo_config_loads(self):
        cfg = config.load()
        self.assertIn(cfg.robot.conn, ("sta", "ap"))
        self.assertEqual(cfg.detector.model, "yolox_nano")

    def test_defaults_when_empty(self):
        cfg = config.from_dict({})
        self.assertEqual(cfg.robot.conn, "sta")
        self.assertEqual(cfg.follow.distance_m, 1.5)

    def test_int_accepted_for_float(self):
        cfg = config.from_dict({"follow": {"distance_m": 2}})
        self.assertEqual(cfg.follow.distance_m, 2.0)
        self.assertIsInstance(cfg.follow.distance_m, float)

    def test_unknown_key_rejected(self):
        with self.assertRaisesRegex(config.ConfigError, "robot.speed"):
            config.from_dict({"robot": {"speed": 1}})

    def test_unknown_section_rejected(self):
        with self.assertRaisesRegex(config.ConfigError, "camera"):
            config.from_dict({"camera": {}})

    def test_invalid_choice_rejected(self):
        with self.assertRaisesRegex(config.ConfigError, "robot.conn"):
            config.from_dict({"robot": {"conn": "wifi"}})

    def test_wrong_type_rejected(self):
        with self.assertRaisesRegex(config.ConfigError, "webcam.index"):
            config.from_dict({"webcam": {"index": "0"}})

    def test_out_of_range_rejected(self):
        with self.assertRaisesRegex(config.ConfigError, "score_threshold"):
            config.from_dict({"detector": {"score_threshold": 1.5}})

    def test_no_time_limit_by_default(self):
        self.assertEqual(config.load().follow.max_runtime_s, 0.0)
        self.assertEqual(config.from_dict({}).follow.max_runtime_s, 0.0)

    def test_missing_file(self):
        with self.assertRaisesRegex(config.ConfigError, "not found"):
            config.load("does_not_exist.toml")


if __name__ == "__main__":
    unittest.main()
