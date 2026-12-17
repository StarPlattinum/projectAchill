"""Spike 4: distance calibration from the person box. The chassis does not move;
only the gimbal tilts if --pitch is set.

    python spikes/distance_calib.py               (gimbal level)
    python spikes/distance_calib.py --pitch 15    (gimbal tilted up 15 deg)

One person stands at measured distances (e.g. 1, 1.5, 2, 3 m) facing the robot.
Press 'c' in the window, then type the distance in metres in the console.
Press 'q' to finish: prints the fitted constant for
    distance ~= k / box_height   and   distance ~= k / box_width
(box sizes as a fraction of the image), and how far each fit is off.
Boxes cut off at the top or bottom of the image are marked: there the
height-based estimate is not valid.

Output: spikes/out/distance_calib_pitch<P>.csv
"""
import argparse
import csv

import cv2
import numpy as np

from detector import PersonDetector, draw
from s1 import add_conn_arg, connect, out_path


def fit(rows, key):
    if not rows:
        return None
    k = float(np.median([r["distance_m"] * r[key] for r in rows]))
    errs = [abs(k / r[key] - r["distance_m"]) for r in rows]
    return k, float(np.mean(errs)), float(max(errs))


def main():
    ap = argparse.ArgumentParser()
    add_conn_arg(ap)
    ap.add_argument("--pitch", type=float, default=0, help="gimbal pitch in degrees (up = positive)")
    args = ap.parse_args()

    det = PersonDetector()
    ep = connect(args.conn)
    ep.camera.start_video_stream(display=False, resolution="720p")
    ep.gimbal.moveto(pitch=args.pitch, yaw=0, pitch_speed=30, yaw_speed=30).wait_for_completed(timeout=5)
    rows = []
    try:
        while True:
            img = ep.camera.read_cv2_image(timeout=5, strategy="newest")
            h, w = img.shape[:2]
            persons = det.detect(img)
            best = max(persons, key=lambda p: (p[2] - p[0]) * (p[3] - p[1]), default=None)
            view = draw(img.copy(), persons)
            if best:
                x1, y1, x2, y2, s = best
                info = {"h_norm": (y2 - y1) / h, "w_norm": (x2 - x1) / w,
                        "cut_top": y1 <= 2, "cut_bottom": y2 >= h - 2, "score": s}
                txt = (f"h={info['h_norm']:.3f} w={info['w_norm']:.3f}"
                       f"{' CUT-TOP' if info['cut_top'] else ''}{' CUT-BOTTOM' if info['cut_bottom'] else ''}")
            else:
                info, txt = None, "no person"
            cv2.putText(view, txt, (20, 40), cv2.FONT_HERSHEY_SIMPLEX, 1.0, (0, 0, 255), 2)
            cv2.imshow("distance calib ('c' capture, 'q' quit)", view)
            key = cv2.waitKey(1) & 0xFF
            if key == ord("q"):
                break
            if key == ord("c"):
                if not info:
                    print("No person in view, nothing captured.")
                    continue
                try:
                    d = float(input("Distance in metres: ").replace(",", "."))
                except ValueError:
                    print("Not a number, skipped.")
                    continue
                rows.append({"distance_m": d, "pitch": args.pitch, **info})
                print(f"Captured: {rows[-1]}")
    finally:
        ep.gimbal.recenter().wait_for_completed(timeout=5)
        ep.camera.stop_video_stream()
        cv2.destroyAllWindows()
        ep.close()

    if not rows:
        return
    path = out_path(f"distance_calib_pitch{args.pitch:g}.csv")
    with open(path, "w", newline="") as f:
        wr = csv.DictWriter(f, fieldnames=rows[0].keys())
        wr.writeheader()
        wr.writerows(rows)
    print(f"\nLog: {path}")
    full = [r for r in rows if not (r["cut_top"] or r["cut_bottom"])]
    print(f"{len(full)} of {len(rows)} captures show the full body.")
    for key, subset in (("h_norm", full), ("w_norm", rows)):
        res = fit(subset, key)
        if res:
            k, mean_err, max_err = res
            print(f"distance ~= {k:.3f} / {key}:  mean error {mean_err:.2f} m, max {max_err:.2f} m")


if __name__ == "__main__":
    main()
