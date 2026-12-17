"""Spike 1: frame rate and latency of the S1 video stream. The robot does not move.

    python spikes/s1_stream_bench.py --resolution 720p --seconds 20

Frame rate and frame-to-frame jitter are measured automatically.

Latency (glass to glass) is read manually: the window shows a large clock at the
top and the live S1 image below it. Point the S1 camera at the screen and press
's' to save a snapshot. Latency = clock time at the top of the snapshot minus the
clock time the camera sees inside the image. Take 3-5 snapshots.
'q' ends early.
"""
import argparse
import time

import cv2
import numpy as np

from s1 import add_conn_arg, connect, out_path


def clock_panel(width, now_ms):
    panel = np.zeros((120, width, 3), np.uint8)
    cv2.putText(panel, f"{now_ms % 100000:05d} ms", (20, 95),
                cv2.FONT_HERSHEY_SIMPLEX, 3, (255, 255, 255), 6)
    return panel


def main():
    ap = argparse.ArgumentParser()
    add_conn_arg(ap)
    ap.add_argument("--resolution", choices=["360p", "540p", "720p"], default="720p")
    ap.add_argument("--seconds", type=float, default=20)
    ap.add_argument("--no-window", action="store_true")
    args = ap.parse_args()

    ep = connect(args.conn)
    cam = ep.camera
    cam.start_video_stream(display=False, resolution=args.resolution)
    stamps, shape, snaps = [], None, 0
    try:
        t_end = time.time() + args.seconds
        while time.time() < t_end:
            img = cam.read_cv2_image(timeout=5, strategy="newest")
            stamps.append(time.perf_counter())
            shape = img.shape
            if args.no_window:
                continue
            view = cv2.resize(img, (960, int(960 * img.shape[0] / img.shape[1])))
            view = np.vstack([clock_panel(view.shape[1], int(time.time() * 1000)), view])
            cv2.imshow("s1 stream", view)
            key = cv2.waitKey(1) & 0xFF
            if key == ord("s"):
                snaps += 1
                p = out_path(f"latency_{snaps}.jpg")
                cv2.imwrite(str(p), view)
                print(f"Snapshot: {p}")
            elif key == ord("q"):
                break
    finally:
        cam.stop_video_stream()
        cv2.destroyAllWindows()
        ep.close()

    if len(stamps) < 2:
        print("Too few frames received.")
        return
    dt = np.diff(stamps) * 1000
    print("\n--- Result ---")
    print(f"Resolution:       {args.resolution} (frame {shape[1]}x{shape[0]})")
    print(f"Frames:           {len(stamps)} in {stamps[-1] - stamps[0]:.1f} s")
    print(f"Frame rate:       {(len(stamps) - 1) / (stamps[-1] - stamps[0]):.1f} fps")
    print(f"Frame interval:   median {np.median(dt):.0f} ms, p95 {np.percentile(dt, 95):.0f} ms, "
          f"max {dt.max():.0f} ms")
    if not args.no_window:
        print("Latency: read off the saved snapshots (see docstring).")
    print("Note: with a window open, frame rate includes display time; "
          "run again with --no-window for the pure stream rate.")


if __name__ == "__main__":
    main()
