"""Plausibility checks on the measured gimbal angle. A fault ends the run.

Why: on 2026-12-17 a wrong chassis direction sign turned the chassis away from
the gimbal; the gimbal hit its mechanical stop, its angle reading froze at an
implausible +269 deg, and the chassis kept turning. Limiting the gimbal motor
alone did not help, because the chassis also changes the relative angle.

1. Range guard:    |gimbal angle| > gimbal_yaw_limit_deg  -> fault.
2. Rotation check: the relative angle changes by (gimbal speed - chassis speed).
   Over each window of WINDOW_S, compare the measured change of |angle| with
   the change expected from the commands sent. If it grew by more than
   MARGIN_DEG beyond what the commands explain -> fault (wrong direction,
   gimbal at its stop, bad reading - whatever the cause).
"""
import math
import time

WINDOW_S = 1.0
MARGIN_DEG = 15.0


class MotionGuard:
    def __init__(self, cfg, clock=time.monotonic):
        self.cfg = cfg
        self.clock = clock
        self._start = None      # (time, |angle|) at the start of the window
        self._expected = 0.0    # expected change of |angle| in this window
        self._last = None       # (time, command, sign of angle) of the previous check

    def check(self, gimbal_rel_yaw, command):
        """Call once per frame with the angle just measured and the command about
        to be sent. Returns a fault message, or None."""
        now = self.clock()
        if abs(gimbal_rel_yaw) > self.cfg.gimbal_yaw_limit_deg:
            return (f"gimbal angle {gimbal_rel_yaw:+.0f} deg outside "
                    f"+-{self.cfg.gimbal_yaw_limit_deg:.0f} deg - stopped")

        # integrate the expected change of |angle| caused by the previous command
        if self._last is not None:
            t0, prev_cmd, side = self._last
            outward = side * (prev_cmd.yaw_speed - prev_cmd.chassis_yaw_speed)
            self._expected += outward * (now - t0)
        side = math.copysign(1.0, gimbal_rel_yaw) if gimbal_rel_yaw else 0.0
        self._last = (now, command, side)

        if self._start is None:
            self._start = (now, abs(gimbal_rel_yaw))
            self._expected = 0.0
            return None
        t_start, abs_start = self._start
        if now - t_start < WINDOW_S:
            return None
        grown = abs(gimbal_rel_yaw) - abs_start
        excess = grown - self._expected
        self._start, self._expected = (now, abs(gimbal_rel_yaw)), 0.0
        if excess > MARGIN_DEG:
            return (f"gimbal angle grew {grown:+.0f} deg in {now - t_start:.1f} s, commands "
                    f"explain {self._expected_text(grown - excess)} - chassis turning the "
                    f"wrong way or gimbal at its stop - stopped")
        return None

    @staticmethod
    def _expected_text(v):
        return f"{v:+.0f} deg"
