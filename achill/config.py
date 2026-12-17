"""Load config.toml into typed dataclasses with readable errors."""
import tomllib
from dataclasses import dataclass, field, fields
from pathlib import Path

from achill import ROOT

DEFAULT_PATH = ROOT / "config.toml"


class ConfigError(Exception):
    pass


@dataclass
class RobotConfig:
    conn: str = "sta"
    resolution: str = "720p"

    def validate(self):
        _choice("robot.conn", self.conn, ("sta", "ap"))
        _choice("robot.resolution", self.resolution, ("360p", "540p", "720p"))


@dataclass
class WebcamConfig:
    index: int = 0


@dataclass
class DetectorConfig:
    model: str = "yolox_nano"
    score_threshold: float = 0.4
    nms_threshold: float = 0.45
    threads: int = 0

    def validate(self):
        _range("detector.score_threshold", self.score_threshold, 0.0, 1.0)
        _range("detector.nms_threshold", self.nms_threshold, 0.0, 1.0)
        _range("detector.threads", self.threads, 0, 64)


@dataclass
class TrackerConfig:
    iou_threshold: float = 0.3
    confirm_hits: int = 3
    max_missed: int = 15
    center_gate: float = 0.15

    def validate(self):
        _range("tracker.iou_threshold", self.iou_threshold, 0.01, 0.99)
        _range("tracker.confirm_hits", self.confirm_hits, 1, 30)
        _range("tracker.max_missed", self.max_missed, 0, 300)
        _range("tracker.center_gate", self.center_gate, 0.0, 0.5)


@dataclass
class FollowConfig:
    distance_m: float = 1.5
    gimbal_pitch_deg: float = 10.0
    max_forward_speed: float = 0.2
    max_yaw_speed: float = 40.0
    gimbal_free_yaw_deg: float = 45.0
    max_chassis_yaw_speed: float = 30.0
    chassis_yaw_gain: float = 1.5
    chassis_tolerance_deg: float = 3.0
    drive_align_deg: float = 20.0
    gimbal_yaw_limit_deg: float = 120.0
    lock_min_score: float = 0.6
    yaw_gain: float = 100.0
    yaw_deadzone: float = 0.06
    forward_gain: float = 0.4
    distance_tolerance_m: float = 0.2
    distance_k: float = 1.0
    distance_smoothing: float = 0.3
    lost_search_s: float = 1.5
    search_yaw_speed: float = 30.0
    max_runtime_s: float = 0.0   # 0 = no limit
    watchdog_ms: int = 300

    def validate(self):
        _range("follow.distance_m", self.distance_m, 0.5, 5.0)
        _range("follow.gimbal_pitch_deg", self.gimbal_pitch_deg, -20.0, 35.0)
        _range("follow.max_forward_speed", self.max_forward_speed, 0.0, 1.0)
        _range("follow.max_yaw_speed", self.max_yaw_speed, 0.0, 180.0)
        _range("follow.gimbal_free_yaw_deg", self.gimbal_free_yaw_deg, 0.0, 90.0)
        _range("follow.max_chassis_yaw_speed", self.max_chassis_yaw_speed, 0.0, 120.0)
        _range("follow.chassis_yaw_gain", self.chassis_yaw_gain, 0.0, 10.0)
        _range("follow.chassis_tolerance_deg", self.chassis_tolerance_deg, 0.0, 20.0)
        _range("follow.drive_align_deg", self.drive_align_deg, 1.0, 90.0)
        _range("follow.gimbal_yaw_limit_deg", self.gimbal_yaw_limit_deg,
               self.gimbal_free_yaw_deg, 240.0)
        _range("follow.lock_min_score", self.lock_min_score, 0.0, 1.0)
        _range("follow.yaw_gain", self.yaw_gain, 0.0, 1000.0)
        _range("follow.yaw_deadzone", self.yaw_deadzone, 0.0, 0.5)
        _range("follow.forward_gain", self.forward_gain, 0.0, 5.0)
        _range("follow.distance_tolerance_m", self.distance_tolerance_m, 0.0, 2.0)
        _range("follow.distance_k", self.distance_k, 0.05, 20.0)
        _range("follow.distance_smoothing", self.distance_smoothing, 0.01, 1.0)
        _range("follow.lost_search_s", self.lost_search_s, 0.0, 10.0)
        _range("follow.search_yaw_speed", self.search_yaw_speed, 0.0, self.max_yaw_speed)
        _range("follow.max_runtime_s", self.max_runtime_s, 0.0, 3600.0)
        _range("follow.watchdog_ms", self.watchdog_ms, 50, 2000)


@dataclass
class LoggingConfig:
    run_dir: str = "runs"

    @property
    def path(self):
        p = Path(self.run_dir)
        return p if p.is_absolute() else ROOT / p


@dataclass
class Config:
    robot: RobotConfig = field(default_factory=RobotConfig)
    webcam: WebcamConfig = field(default_factory=WebcamConfig)
    detector: DetectorConfig = field(default_factory=DetectorConfig)
    tracker: TrackerConfig = field(default_factory=TrackerConfig)
    follow: FollowConfig = field(default_factory=FollowConfig)
    logging: LoggingConfig = field(default_factory=LoggingConfig)


def load(path=DEFAULT_PATH):
    path = Path(path)
    try:
        with open(path, "rb") as f:
            raw = tomllib.load(f)
    except FileNotFoundError:
        raise ConfigError(f"Config file not found: {path}") from None
    except tomllib.TOMLDecodeError as e:
        raise ConfigError(f"{path}: {e}") from None
    return from_dict(raw)


def from_dict(raw):
    cfg = Config()
    sections = {f.name: f for f in fields(Config)}
    for name, values in raw.items():
        if name not in sections:
            raise ConfigError(f"Unknown config section [{name}]")
        if not isinstance(values, dict):
            raise ConfigError(f"[{name}] must be a section")
        setattr(cfg, name, _build(name, sections[name].default_factory, values))
    return cfg


def _build(section, cls, values):
    obj = cls()
    known = {f.name for f in fields(cls)}
    for key, value in values.items():
        if key not in known:
            raise ConfigError(f"Unknown key {section}.{key}")
        default = getattr(obj, key)
        if isinstance(default, float) and isinstance(value, int) and not isinstance(value, bool):
            value = float(value)
        if type(value) is not type(default):
            raise ConfigError(f"{section}.{key} must be {type(default).__name__}, "
                              f"got {value!r}")
        setattr(obj, key, value)
    if hasattr(obj, "validate"):
        obj.validate()
    return obj


def _choice(name, value, allowed):
    if value not in allowed:
        raise ConfigError(f"{name} must be one of {allowed}, got {value!r}")


def _range(name, value, lo, hi):
    if not lo <= value <= hi:
        raise ConfigError(f"{name} must be between {lo} and {hi}, got {value}")
