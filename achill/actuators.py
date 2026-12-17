"""Send follow commands to the S1 - or nowhere (dry run, webcam, replay).

S1Actuator runs the robot in FREE mode (gimbal and chassis independent) and
reads the gimbal angle relative to the chassis for the controller.

Safety:
- every command is clamped again to the configured limits
- a watchdog thread zeroes the motors if no command arrived for watchdog_ms
  (chassis.drive_speed has a robot-side timeout, gimbal.drive_speed does not)
- close() stops the motors and recenters the gimbal
"""
import threading
import time

from achill.system1.controller import STOP, Command, clamp

CHASSIS_TIMEOUT_S = 0.5  # robot-side stop if the chassis gets no new command
ANGLE_RATE_HZ = 20       # gimbal angle subscription
# chassis.drive_speed(z=+) turns the chassis the same way as gimbal yaw + (right).
# Measured on the S1, run 2026-12-17 15:30: with z = -cmd the gimbal angle grew
# in both directions (-52 -> -66 deg with z=+10..30, +47 -> +81 deg with z=-3..-30),
# i.e. the chassis turned away from the gimbal. Note: chassis.move(z=+) in the
# step-0 spike turned the other way - move() and drive_speed() differ in sign.
CHASSIS_Z_SIGN = 1.0


class NullActuator:
    """Moves nothing; remembers the last command for display."""
    moves = False
    gimbal_rel_yaw = 0.0

    def __init__(self):
        self.last = STOP

    def setup(self):
        pass

    def send(self, cmd):
        self.last = cmd

    def stop(self):
        self.last = STOP

    def close(self):
        self.stop()


class S1Actuator:
    moves = True

    def __init__(self, ep, cfg, clock=time.monotonic):
        self._ep = ep
        self._cfg = cfg
        self._clock = clock
        self._lock = threading.Lock()
        self._last_cmd_t = clock()
        self._chassis_active = False   # chassis currently commanded to move
        self._idle = True              # motors known to be at zero
        self._stop_event = threading.Event()
        self._watchdog = None
        self._subscribed = False
        self.gimbal_rel_yaw = 0.0      # deg, + = gimbal looks right of chassis front
        self.last = STOP

    def _on_angle(self, info):
        # (pitch_angle, yaw_angle, pitch_ground_angle, yaw_ground_angle);
        # yaw_angle is relative to the chassis
        self.gimbal_rel_yaw = float(info[1])

    def setup(self):
        from robomaster import robot
        self._ep.set_robot_mode(mode=robot.FREE)
        self._ep.gimbal.sub_angle(freq=ANGLE_RATE_HZ, callback=self._on_angle)
        self._subscribed = True
        self._ep.gimbal.recenter().wait_for_completed(timeout=5)
        self._ep.gimbal.moveto(pitch=self._cfg.gimbal_pitch_deg, yaw=0,
                               pitch_speed=30, yaw_speed=30).wait_for_completed(timeout=5)
        self._last_cmd_t = self._clock()
        self._watchdog = threading.Thread(target=self._watch, name="watchdog", daemon=True)
        self._watchdog.start()

    def send(self, cmd):
        c = self._cfg
        cmd = Command(clamp(cmd.yaw_speed, -c.max_yaw_speed, c.max_yaw_speed),
                      clamp(cmd.forward_speed, 0.0, c.max_forward_speed),
                      clamp(cmd.chassis_yaw_speed, -c.max_chassis_yaw_speed,
                            c.max_chassis_yaw_speed))
        with self._lock:
            self._ep.gimbal.drive_speed(pitch_speed=0, yaw_speed=cmd.yaw_speed)
            # the chassis is only commanded while it moves, plus one stop afterwards
            if cmd.forward_speed > 0 or cmd.chassis_yaw_speed != 0:
                self._ep.chassis.drive_speed(x=cmd.forward_speed, y=0,
                                             z=CHASSIS_Z_SIGN * cmd.chassis_yaw_speed,
                                             timeout=CHASSIS_TIMEOUT_S)
                self._chassis_active = True
            elif self._chassis_active:
                self._ep.chassis.drive_speed(x=0, y=0, z=0)
                self._chassis_active = False
            self._last_cmd_t = self._clock()
            self._idle = cmd == STOP
            self.last = cmd

    def stop(self):
        with self._lock:
            self._zero()

    def _zero(self):
        self._ep.gimbal.drive_speed(pitch_speed=0, yaw_speed=0)
        self._ep.chassis.drive_speed(x=0, y=0, z=0)
        self._chassis_active = False
        self._idle = True
        self.last = STOP

    def check_watchdog(self):
        """Zero the motors if commands stopped coming. Returns True if it fired."""
        with self._lock:
            stale = self._clock() - self._last_cmd_t > self._cfg.watchdog_ms / 1000
            if stale and not self._idle:
                self._zero()
                return True
        return False

    def _watch(self):
        while not self._stop_event.wait(0.05):
            if self.check_watchdog():
                print("Watchdog: no command for "
                      f"{self._cfg.watchdog_ms} ms - motors stopped.")

    def close(self):
        self._stop_event.set()
        if self._watchdog:
            self._watchdog.join(timeout=1)
        try:
            self.stop()
            if self._subscribed:
                self._ep.gimbal.unsub_angle()
        finally:
            self._ep.gimbal.recenter().wait_for_completed(timeout=5)
