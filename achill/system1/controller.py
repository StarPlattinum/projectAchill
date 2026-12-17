"""Follow controller: target box + gimbal angle -> gimbal, chassis and forward speeds.

Runs in the S1's FREE mode: gimbal and chassis move independently.
- The gimbal keeps the person centred in the image (P-control).
- The gimbal may turn freely up to gimbal_free_yaw_deg left/right of the chassis
  front; beyond that the chassis turns after it, proportional to the excess
  and limited to max_chassis_yaw_speed.
- Forward driving only when the gimbal looks within drive_align_deg of the
  chassis front. Whenever the person is too far, the chassis turns to face
  them - also inside the free range - so it can drive.
Sign convention for all yaw values here: positive = turn right (clockwise seen
from above), same as gimbal yaw_speed. Angles: gimbal_rel_yaw > 0 = gimbal
looks right of the chassis front.
"""
import math
from dataclasses import dataclass

CUT_MARGIN = 0.02      # box top within 2 % of the frame height = person cut off (too close);
                       # detector boxes rarely end exactly at 0 (S1 fixture: y1 = 3 px)
TURN_FIRST = 0.25      # no forward driving while the target is this far off centre in the image


@dataclass(frozen=True)
class Command:
    yaw_speed: float = 0.0          # deg/s, gimbal, + = right
    forward_speed: float = 0.0      # m/s, chassis, along the chassis front
    chassis_yaw_speed: float = 0.0  # deg/s, chassis, + = right


STOP = Command()


def clamp(v, lo, hi):
    return max(lo, min(hi, v))


def chassis_catch_up(gimbal_rel_yaw, cfg):
    """Chassis turn speed so the gimbal stays within the free range (0 inside it).

    The chassis only starts once the gimbal is chassis_tolerance_deg beyond the
    free range: S1 run 2026-12-17 16:00 ended with the gimbal parked at 45.2 deg
    and the chassis commanded at 0.3 deg/s on every frame."""
    excess = abs(gimbal_rel_yaw) - cfg.gimbal_free_yaw_deg
    if excess <= cfg.chassis_tolerance_deg:
        return 0.0
    return math.copysign(min(cfg.max_chassis_yaw_speed, cfg.chassis_yaw_gain * excess),
                         gimbal_rel_yaw)


def limit_gimbal(yaw_speed, gimbal_rel_yaw, cfg):
    """Never turn the gimbal further out than gimbal_yaw_limit_deg."""
    if abs(gimbal_rel_yaw) >= cfg.gimbal_yaw_limit_deg and yaw_speed * gimbal_rel_yaw > 0:
        return 0.0
    return yaw_speed


class FollowController:
    def __init__(self, cfg):
        self.cfg = cfg
        self.distance = None  # smoothed estimate in metres

    def reset(self):
        self.distance = None

    def compute(self, box, frame_w, frame_h, gimbal_rel_yaw=0.0):
        """Return (Command, info) for the target box in a frame of the given size."""
        c = self.cfg
        err_x = (box.x1 + box.x2) / 2 / frame_w - 0.5
        yaw = 0.0 if abs(err_x) < c.yaw_deadzone else clamp(
            c.yaw_gain * err_x, -c.max_yaw_speed, c.max_yaw_speed)
        yaw = limit_gimbal(yaw, gimbal_rel_yaw, c)

        cut_top = box.y1 <= CUT_MARGIN * frame_h
        forward = 0.0
        wants_drive = False
        if cut_top:
            # only legs visible: the person is close - never drive closer
            self.distance = None
        else:
            raw = c.distance_k / max(box.height / frame_h, 1e-3)
            a = c.distance_smoothing
            self.distance = raw if self.distance is None else a * raw + (1 - a) * self.distance
            gap = self.distance - c.distance_m
            wants_drive = gap > c.distance_tolerance_m
            if (wants_drive and abs(err_x) < TURN_FIRST
                    and abs(gimbal_rel_yaw) < c.drive_align_deg):
                forward = clamp(c.forward_gain * gap, 0.0, c.max_forward_speed)

        chassis = chassis_catch_up(gimbal_rel_yaw, c)
        if wants_drive:
            # too far: turn the chassis to face where the gimbal looks - also inside
            # the free range, otherwise the robot stands still between drive_align_deg
            # and gimbal_free_yaw_deg (S1 run 2026-12-17 15:41, 8-14 s at +20..22 deg)
            align = clamp(c.chassis_yaw_gain * gimbal_rel_yaw,
                          -c.max_chassis_yaw_speed, c.max_chassis_yaw_speed)
            if abs(align) > abs(chassis):
                chassis = align

        info = {"err_x": err_x, "distance_m": self.distance, "cut_top": cut_top,
                "gimbal_rel_yaw": gimbal_rel_yaw}
        return Command(yaw, forward, chassis), info
