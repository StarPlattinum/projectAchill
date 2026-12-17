"""Spike 2: speed of the YOLOX-nano person detector on this laptop's CPU.

    python spikes/detector_bench.py --source frame.jpg      (image, no hardware)
    python spikes/detector_bench.py --source webcam         (laptop webcam)
    python spikes/detector_bench.py --source s1             (S1 stream, robot does not move)
    python spikes/detector_bench.py --source clip.mp4       (video file)

Reports inference time (model only) and loop rate (read + detect + draw).
'q' ends early.
"""
import argparse
import time
from pathlib import Path

import cv2
import numpy as np

from detector import PersonDetector, draw
from s1 import add_conn_arg, connect


def frame_source(args):
    """Yield frames; clean up afterwards."""
    if args.source == "s1":
        ep = connect(args.conn)
        ep.camera.start_video_stream(display=False, resolution="720p")
        try:
            while True:
                yield ep.camera.read_cv2_image(timeout=5, strategy="newest")
        finally:
            ep.camera.stop_video_stream()
            ep.close()
    elif args.source == "webcam" or Path(args.source).suffix.lower() in (".mp4", ".avi", ".mov", ".mkv"):
        cap = cv2.VideoCapture(args.webcam_index if args.source == "webcam" else args.source)
        if not cap.isOpened():
            raise SystemExit(f"Cannot open {args.source}")
        try:
            while True:
                ok, img = cap.read()
                if not ok:
                    return
                yield img
        finally:
            cap.release()
    else:
        img = cv2.imread(args.source)
        if img is None:
            raise SystemExit(f"Cannot read image {args.source}")
        while True:
            yield img.copy()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--source", default="frame.jpg", help="webcam | s1 | image | video file")
    ap.add_argument("--webcam-index", type=int, default=0)
    add_conn_arg(ap)
    ap.add_argument("--frames", type=int, default=200)
    ap.add_argument("--threads", type=int, default=None, help="onnxruntime intra-op threads")
    ap.add_argument("--score", type=float, default=0.4)
    ap.add_argument("--no-window", action="store_true")
    args = ap.parse_args()

    det = PersonDetector(score_thr=args.score, threads=args.threads)
    infer_ms, loop_t, counts = [], [], []
    frames = frame_source(args)
    try:
        for i, img in enumerate(frames):
            if i >= args.frames:
                break
            t0 = time.perf_counter()
            persons = det.detect(img)
            infer_ms.append((time.perf_counter() - t0) * 1000)
            loop_t.append(time.perf_counter())
            counts.append(len(persons))
            if not args.no_window:
                cv2.imshow("detector", draw(img, persons))
                if cv2.waitKey(1) & 0xFF == ord("q"):
                    break
    finally:
        frames.close()
        cv2.destroyAllWindows()

    warm = infer_ms[5:] or infer_ms  # skip warm-up
    print("\n--- Result ---")
    print(f"Source:           {args.source}, {len(infer_ms)} frames")
    print(f"Inference:        median {np.median(warm):.1f} ms, p95 {np.percentile(warm, 95):.1f} ms")
    print(f"Model-only rate:  {1000 / np.median(warm):.0f} fps")
    if len(loop_t) > 1:
        print(f"Loop rate:        {(len(loop_t) - 1) / (loop_t[-1] - loop_t[0]):.1f} fps "
              f"(includes reading{' and display' if not args.no_window else ''})")
    print(f"Persons/frame:    mean {np.mean(counts):.2f}, max {max(counts)}")


if __name__ == "__main__":
    main()
