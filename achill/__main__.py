"""Run Achill: follow the first person the robot sees.

    python -m achill --source s1                 follow with the S1 (asks before moving)
    python -m achill --source s1 --dry-run       S1 stream + computed commands, robot does not move
    python -m achill --source webcam             laptop webcam, commands only shown
    python -m achill --source clip.mp4           replay a video or a single image

A run has no time limit: it ends with 'q' in the window (headless: Ctrl+C).
SPACE = emergency stop. Safety stops (motion guard, watchdog) still apply.
"""
import argparse
import faulthandler
import sys
import time

import cv2

from achill import config, models, preflight
from achill.actuators import NullActuator, S1Actuator
from achill.perception.detector import PersonDetector
from achill.perception.tracker import Tracker
from achill.runlog import RunLog
from achill.safety import MotionGuard
from achill.sources import SourceError, open_source
from achill.system1.follower import Follower, State

WINDOW = "achill ('q' quit, SPACE emergency stop)"
STARTUP_TIMEOUT_S = 30  # connect + robot setup; on timeout: thread dump, then exit
STATE_COLORS = {State.WAIT: (200, 200, 200), State.FOLLOW: (0, 255, 0), State.LOST: (0, 165, 255)}


def parse_args(argv):
    ap = argparse.ArgumentParser(prog="python -m achill",
                                 description="System-1 person following on the RoboMaster S1.")
    ap.add_argument("--source", default="s1", help="s1 | webcam | path to a video or image")
    ap.add_argument("--config", default=str(config.DEFAULT_PATH))
    ap.add_argument("--dry-run", action="store_true",
                    help="compute commands but never move the robot")
    ap.add_argument("--yes", action="store_true", help="skip the 'robot will move' confirmation")
    ap.add_argument("--no-window", action="store_true", help="no live view (headless)")
    ap.add_argument("--frames", type=int, default=0, help="stop after N frames (0 = no limit)")
    return ap.parse_args(argv)


def draw_overlay(img, tracks, tracker, step, fps, infer_ms, moves):
    for t in tracks:
        if not t.visible:
            continue
        b = t.box
        is_target = t.id == step.target_id
        color = STATE_COLORS[step.state] if is_target else (160, 160, 160)
        cv2.rectangle(img, (int(b.x1), int(b.y1)), (int(b.x2), int(b.y2)), color, 3 if is_target else 1)
        label = f"#{t.id}" + ("" if tracker.confirmed(t) else "?")
        cv2.putText(img, label, (int(b.x1) + 4, int(b.y1) + 22), cv2.FONT_HERSHEY_SIMPLEX, 0.7, color, 2)
    dist = step.info.get("distance_m")
    lines = [
        f"{step.state.value.upper()}  target {step.target_id or '-'}  "
        f"dist {'-' if dist is None else f'{dist:.2f} m'}",
        f"gimbal {step.command.yaw_speed:+5.1f} deg/s @ {step.info.get('gimbal_rel_yaw', 0):+4.0f} deg  "
        f"chassis {step.command.chassis_yaw_speed:+5.1f} deg/s  fwd {step.command.forward_speed:.2f} m/s"
        + ("" if moves else "  (NOT SENT)"),
        f"{fps:4.1f} fps  detector {infer_ms:4.1f} ms",
    ]
    for i, text in enumerate(lines):
        cv2.putText(img, text, (10, 30 + 28 * i), cv2.FONT_HERSHEY_SIMPLEX, 0.75,
                    STATE_COLORS[step.state], 2)
    return img


def confirm_motion(cfg):
    print(f"\nThe ROBOT WILL MOVE: it follows the first person it sees "
          f"(max {cfg.follow.max_forward_speed} m/s, gimbal {cfg.follow.max_yaw_speed} deg/s, "
          f"chassis {cfg.follow.max_chassis_yaw_speed} deg/s"
          + (f", stops after {cfg.follow.max_runtime_s:.0f} s" if cfg.follow.max_runtime_s else "")
          + ").")
    print("It runs until you press 'q' in the window. SPACE = emergency stop. Clear the area.")
    try:
        input("Press Enter to start, Ctrl+C to abort ... ")
    except (KeyboardInterrupt, EOFError):
        print("Aborted.")
        return False
    return True


def main(argv=None):
    args = parse_args(argv)
    try:
        cfg = config.load(args.config)
    except config.ConfigError as e:
        print(f"Config error: {e}")
        return 1

    print("Preflight:")
    if not preflight.report(preflight.run_checks(cfg, robot=args.source == "s1")):
        print("Fix the failed checks above, then start again.")
        return 1

    det = PersonDetector(models.get(cfg.detector.model).path,
                         cfg.detector.score_threshold, cfg.detector.nms_threshold,
                         cfg.detector.threads)
    tracker = Tracker(cfg.tracker.iou_threshold, cfg.tracker.confirm_hits,
                      cfg.tracker.max_missed, cfg.tracker.center_gate)
    follower = Follower(cfg.follow, tracker)

    real = args.source == "s1" and not args.dry_run
    if real and not args.yes and not confirm_motion(cfg):
        return 1
    # If connecting or the robot setup hangs, print where every thread is stuck and exit.
    faulthandler.dump_traceback_later(STARTUP_TIMEOUT_S, exit=True)
    try:
        src = open_source(args.source, cfg)
    except SourceError as e:
        faulthandler.cancel_dump_traceback_later()
        print(f"Source error: {e}")
        return 1

    act = S1Actuator(src.robot, cfg.follow) if real else NullActuator()
    guard = MotionGuard(cfg.follow)
    log = RunLog(cfg.logging.path, src.name + ("" if real else "-dry"))
    frame, fps, t_last = 0, 0.0, time.perf_counter()
    t_start = time.monotonic()
    reason = "end of input"
    try:
        act.setup()
        faulthandler.cancel_dump_traceback_later()
        print(f"Running on {src.name}" + ("" if act.moves else " - commands are NOT sent") + ".",
              flush=True)
        while True:
            if args.frames and frame >= args.frames:
                reason = f"frame limit {args.frames} reached"
                break
            if cfg.follow.max_runtime_s and time.monotonic() - t_start > cfg.follow.max_runtime_s:
                reason = f"max runtime {cfg.follow.max_runtime_s:.0f} s reached"
                break
            img = src.read()
            if img is None:
                break
            h, w = img.shape[:2]
            t0 = time.perf_counter()
            dets = det.detect(img)
            infer_ms = (time.perf_counter() - t0) * 1000
            tracks = tracker.update(dets, frame_w=w)
            rel_yaw = act.gimbal_rel_yaw
            step = follower.step(tracks, w, h, rel_yaw)
            fault = guard.check(rel_yaw, step.command)
            if fault:
                act.stop()
                log.log(frame, infer_ms, dets, step)
                reason = f"SAFETY STOP: {fault}"
                break
            act.send(step.command)
            log.log(frame, infer_ms, dets, step)
            frame += 1
            if not args.no_window:
                now = time.perf_counter()
                fps = 0.9 * fps + 0.1 / max(now - t_last, 1e-6)
                t_last = now
                cv2.imshow(WINDOW, draw_overlay(img, tracks, tracker, step, fps, infer_ms, act.moves))
                key = cv2.waitKey(1) & 0xFF
                if key == ord(" "):
                    act.stop()
                    reason = "EMERGENCY STOP (space)"
                    break
                if key == ord("q"):
                    reason = "quit"
                    break
    except SourceError as e:
        reason = f"source error: {e}"
    except KeyboardInterrupt:
        reason = "Ctrl+C"
    finally:
        faulthandler.cancel_dump_traceback_later()
        try:
            act.close()
        finally:
            src.close()
            cv2.destroyAllWindows()
            s = log.close()

    print(f"\nStopped: {reason}")
    print(f"Frames: {s['frames']}"
          + (f", {s['fps']:.1f} fps" if s["fps"] else "")
          + (f", detector median {s['infer_ms_median']:.1f} ms" if s["infer_ms_median"] else ""))
    print(f"Log: {s['log']}")
    return 2 if reason.startswith("SAFETY STOP") else 0


if __name__ == "__main__":
    sys.exit(main())
