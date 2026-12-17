import unittest

from achill.actuators import NullActuator, S1Actuator
from achill.config import FollowConfig
from achill.system1.controller import STOP, Command


class FakeAction:
    def wait_for_completed(self, timeout=None):
        return True


class FakePart:
    def __init__(self, log, name):
        self._log, self._name = log, name

    def __getattr__(self, method):
        def call(*args, **kw):
            self._log.append((self._name, method, kw))
            return FakeAction()
        return call


class FakeRobot:
    def __init__(self):
        self.calls = []
        self.gimbal = FakePart(self.calls, "gimbal")
        self.chassis = FakePart(self.calls, "chassis")

    def set_robot_mode(self, mode):
        self.calls.append(("robot", "set_robot_mode", {"mode": mode}))


class FakeClock:
    def __init__(self):
        self.t = 0.0

    def __call__(self):
        return self.t


class S1ActuatorTest(unittest.TestCase):
    def setUp(self):
        self.ep, self.clock = FakeRobot(), FakeClock()
        self.cfg = FollowConfig(max_forward_speed=0.2, max_yaw_speed=40.0, watchdog_ms=300)
        self.act = S1Actuator(self.ep, self.cfg, clock=self.clock)

    def calls(self, part=None, method=None):
        return [c for c in self.ep.calls
                if (part is None or c[0] == part) and (method is None or c[1] == method)]

    def test_commands_are_clamped(self):
        self.act.send(Command(yaw_speed=500, forward_speed=5))
        self.assertEqual(self.calls("gimbal", "drive_speed")[-1][2]["yaw_speed"], 40.0)
        self.assertEqual(self.calls("chassis", "drive_speed")[-1][2]["x"], 0.2)

    def test_no_reversing(self):
        self.act.send(Command(forward_speed=-1))
        self.assertEqual(self.calls("chassis"), [])

    def test_chassis_only_commanded_while_driving_plus_one_stop(self):
        self.act.send(Command(yaw_speed=10))
        self.assertEqual(self.calls("chassis"), [])
        self.act.send(Command(forward_speed=0.1))
        self.act.send(Command(yaw_speed=10))
        self.act.send(Command(yaw_speed=10))
        xs = [c[2]["x"] for c in self.calls("chassis", "drive_speed")]
        self.assertEqual(xs, [0.1, 0])

    def test_watchdog_stops_stale_motion(self):
        self.act.send(Command(yaw_speed=20, forward_speed=0.1))
        self.clock.t = 0.2
        self.assertFalse(self.act.check_watchdog())
        self.clock.t = 0.4
        self.assertTrue(self.act.check_watchdog())
        self.assertEqual(self.calls("gimbal", "drive_speed")[-1][2]["yaw_speed"], 0)
        self.assertEqual(self.act.last, STOP)
        self.assertFalse(self.act.check_watchdog())   # fires once, not repeatedly

    def test_watchdog_quiet_when_idle(self):
        self.act.send(STOP)
        self.clock.t = 5.0
        self.assertFalse(self.act.check_watchdog())

    def test_chassis_turn_uses_sdk_z_sign_and_is_clamped(self):
        # measured on the S1: drive_speed(z=+) turns right, like gimbal yaw +
        self.act.send(Command(chassis_yaw_speed=10))
        self.assertEqual(self.calls("chassis", "drive_speed")[-1][2]["z"], 10)
        self.act.send(Command(chassis_yaw_speed=-500))
        self.assertEqual(self.calls("chassis", "drive_speed")[-1][2]["z"], -self.cfg.max_chassis_yaw_speed)

    def test_gimbal_angle_callback(self):
        self.act._on_angle((15.0, -37.5, 0.0, 0.0))
        self.assertEqual(self.act.gimbal_rel_yaw, -37.5)

    def test_setup_and_close(self):
        self.act.setup()
        self.assertEqual(self.calls("robot")[0][2]["mode"], "free")
        self.assertEqual(len(self.calls("gimbal", "sub_angle")), 1)
        pitch = self.calls("gimbal", "moveto")[0][2]["pitch"]
        self.assertEqual(pitch, self.cfg.gimbal_pitch_deg)
        self.act.close()
        self.assertEqual(self.calls()[-1][:2], ("gimbal", "recenter"))
        self.assertEqual(self.act.last, STOP)


class NullActuatorTest(unittest.TestCase):
    def test_remembers_last_command(self):
        a = NullActuator()
        a.send(Command(yaw_speed=5))
        self.assertEqual(a.last.yaw_speed, 5)
        self.assertFalse(a.moves)


if __name__ == "__main__":
    unittest.main()
