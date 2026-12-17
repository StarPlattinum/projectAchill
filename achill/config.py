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
class FollowConfig:
    distance_m: float = 1.5
    gimbal_pitch_deg: float = 10.0
    max_forward_speed: float = 0.3
    max_yaw_speed: float = 60.0

    def validate(self):
        _range("follow.distance_m", self.distance_m, 0.5, 5.0)
        _range("follow.gimbal_pitch_deg", self.gimbal_pitch_deg, -20.0, 35.0)
        _range("follow.max_forward_speed", self.max_forward_speed, 0.0, 1.0)
        _range("follow.max_yaw_speed", self.max_yaw_speed, 0.0, 180.0)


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
