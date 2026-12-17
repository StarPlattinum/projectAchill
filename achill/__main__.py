"""Run Achill.

    python -m achill --source s1                 live view from the S1 (robot does not move)
    python -m achill --source webcam             laptop webcam, no robot needed
    python -m achill --source clip.mp4           replay a video or a single image

Step 1: System-1 perception only (person detection + run log). 'q' or Ctrl+C ends.
"""
import argparse
import sys
import time

import cv2

from achill import config, models, preflight
from achill.perception.detector import PersonDetector, draw
from achill.runlog import RunLog
from achill.sources import SourceError, open_source

WINDOW = "achill ('q' to quit)"


def parse_args(argv):
    ap = argparse.ArgumentParser(prog="python -m achill",
                                 description="System-1 person perception on the RoboMaster S1.")
    ap.add_argument("--source", default="s1", help="s1 | webcam | path to a video or image")
    ap.add_argument("--config", default=str(config.DEFAULT_PATH))
    ap.add_argument("--no-window", action="store_true", help="no live view (headless)")
    ap.add_argument("--frames", type=int, default=0, help="stop after N frames (0 = no limit)")
    return ap.parse_args(argv)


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
    try:
        src = open_source(args.source, cfg)
    except SourceError as e:
        print(f"Source error: {e}")
        return 1

    log = RunLog(cfg.logging.path, src.name)
    print(f"Running on {src.name}. " + ("Ctrl+C to stop." if args.no_window else "'q' to stop."))
    frame = 0
    t_last, fps = time.perf_counter(), 0.0
    try:
        while not args.frames or frame < args.frames:
            img = src.read()
            if img is None:
                break
            t0 = time.perf_counter()
            dets = det.detect(img)
            infer_ms = (time.perf_counter() - t0) * 1000
            log.log(frame, infer_ms, dets)
            frame += 1
            if not args.no_window:
                now = time.perf_counter()
                fps = 0.9 * fps + 0.1 / max(now - t_last, 1e-6)
                t_last = now
                draw(img, dets)
                cv2.putText(img, f"{fps:4.1f} fps  {infer_ms:4.1f} ms  persons: {len(dets)}",
                            (10, 30), cv2.FONT_HERSHEY_SIMPLEX, 0.8, (0, 0, 255), 2)
                cv2.imshow(WINDOW, img)
                if cv2.waitKey(1) & 0xFF == ord("q"):
                    break
    except SourceError as e:
        print(f"Source error: {e}")
    except KeyboardInterrupt:
        print("Stopped.")
    finally:
        src.close()
        cv2.destroyAllWindows()
        s = log.close()

    print(f"\nFrames: {s['frames']}"
          + (f", {s['fps']:.1f} fps" if s["fps"] else "")
          + (f", detector median {s['infer_ms_median']:.1f} ms" if s["infer_ms_median"] else ""))
    print(f"Log: {s['log']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
