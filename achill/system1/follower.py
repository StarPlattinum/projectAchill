"""Follow state machine: WAIT -> FOLLOW -> LOST -> (FOLLOW | WAIT).

WAIT    no target: stand still, lock on to the first confirmed person.
FOLLOW  target visible: controller output.
LOST    target not visible: stop driving. If it was at the side of the image
        when lost, turn the gimbal that way for lost_search_s; if it was
        centred (a detection glitch, not someone leaving) hold still. Then
        give up (WAIT).
Step 2 has no re-identification: after giving up, the next person is taken.
"""
import enum
import math
import time
from dataclasses import dataclass, field

from achill.system1.controller import (STOP, Command, FollowController,
                                       chassis_catch_up, limit_gimbal)


class State(enum.Enum):
    WAIT = "wait"
    FOLLOW = "follow"
    LOST = "lost"


@dataclass
class Step:
    state: State
    target_id: int | None
    command: Command
    info: dict = field(default_factory=dict)


class Follower:
    def __init__(self, cfg, tracker, clock=time.monotonic):
        self.cfg = cfg
        self.tracker = tracker
        self.controller = FollowController(cfg)
        self.clock = clock
        self.state = State.WAIT
        self.target_id = None
        self._lost_since = None
        self._last_err = 0.0   # most recent horizontal offset of the target
        self._last_side = 0.0  # sign of the last offset outside the deadzone

    def step(self, tracks, frame_w, frame_h, gimbal_rel_yaw=0.0):
        target = next((t for t in tracks if t.id == self.target_id), None)

        if self.target_id is None:
            # S1 run 2026-12-17 15:41: a flickering 0.40 detection became the target
            # and the robot drove towards it; real people score 0.8-0.9
            candidates = [t for t in tracks if t.visible and self.tracker.confirmed(t)
                          and t.box.score >= self.cfg.lock_min_score]
            if not candidates:
                return Step(State.WAIT, None, STOP, {"gimbal_rel_yaw": gimbal_rel_yaw})
            target = min(candidates, key=lambda t: t.id)  # first one seen
            self.target_id = target.id
            self.controller.reset()
            self._last_err, self._last_side = 0.0, 0.0

        if target is not None and target.visible:
            self.state, self._lost_since = State.FOLLOW, None
            cmd, info = self.controller.compute(target.box, frame_w, frame_h, gimbal_rel_yaw)
            self._last_err = info["err_x"]
            if abs(self._last_err) > self.cfg.yaw_deadzone:
                self._last_side = math.copysign(1.0, self._last_err)
            return Step(State.FOLLOW, self.target_id, cmd, info)

        # target not visible
        now = self.clock()
        if self._lost_since is None:
            self._lost_since = now
        info = {"gimbal_rel_yaw": gimbal_rel_yaw}
        if now - self._lost_since < self.cfg.lost_search_s:
            self.state = State.LOST
            centred = abs(self._last_err) <= self.cfg.yaw_deadzone
            yaw = 0.0 if centred else self._last_side * self.cfg.search_yaw_speed
            yaw = limit_gimbal(yaw, gimbal_rel_yaw, self.cfg)
            return Step(State.LOST, self.target_id,
                        Command(yaw_speed=yaw,
                                chassis_yaw_speed=chassis_catch_up(gimbal_rel_yaw, self.cfg)),
                        info)
        self.state, self.target_id, self._lost_since = State.WAIT, None, None
        self.controller.reset()
        return Step(State.WAIT, None, STOP, info)
