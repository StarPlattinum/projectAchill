"""Spike 3: 360-degree scan in steps. THE ROBOT TURNS ON THE SPOT.

    python spikes/gimbal_lead_test.py                  (gimbal-lead mode, 8 x 45 deg)
    python spikes/gimbal_lead_test.py --method chassis (turn the chassis instead)

Clear about 1 m around the robot. It only rotates, it does not drive.
At each stop it saves a frame and counts persons, and logs the measured
angles so we can check that 8 steps really add up to 360 degrees.
Ctrl+C stops the robot.

Output: spikes/out/scan_<method>.csv and spikes/out/scan_<method>_<i>.jpg
"""
import argparse
import csv
import time

import cv2

from detector import PersonDetector, draw
from s1 import add_conn_arg, connect, out_path

MAX_YAW_SPEED = 90  # deg/s, hard cap for this test


def main():
    ap = argparse.ArgumentParser()
    add_conn_arg(ap)
    ap.add_argument("--method", choices=["gimbal", "chassis"], default="gimbal")
    ap.add_argument("--step", type=float, default=45)
    ap.add_argument("--steps", type=int, default=8)
    ap.add_argument("--yaw-speed", type=float, default=60)
    ap.add_argument("--settle", type=float, default=0.5, help="seconds to wait before grabbing a frame")
    args = ap.parse_args()
    speed = min(args.yaw_speed, MAX_YAW_SPEED)

    input(f"The robot will turn {args.step * args.steps:.0f} deg on the spot "
          f"({args.method} method, {speed:.0f} deg/s). Clear the area, then press Enter... ")

    det = PersonDetector()
    ep = connect(args.conn)
    from robomaster import robot

    angles = {"chassis_yaw": None, "gimbal_yaw_rel": None, "gimbal_yaw_ground": None}

    def on_attitude(info):
        angles["chassis_yaw"] = info[0]

    def on_gimbal(info):
        angles["gimbal_yaw_rel"], angles["gimbal_yaw_ground"] = info[1], info[3]

    ep.chassis.sub_attitude(freq=10, callback=on_attitude)
    ep.gimbal.sub_angle(freq=10, callback=on_gimbal)
    ep.camera.start_video_stream(display=False, resolution="720p")
    rows = []
    try:
        ok = ep.set_robot_mode(mode=robot.GIMBAL_LEAD if args.method == "gimbal" else robot.CHASSIS_LEAD)
        print(f"set_robot_mode -> {ok}")
        ep.gimbal.recenter().wait_for_completed(timeout=5)
        time.sleep(args.settle)
        start = dict(angles)
        print(f"Start angles: {start}")

        for i in range(args.steps + 1):
            if i > 0:
                t0 = time.perf_counter()
                if args.method == "gimbal":
                    action = ep.gimbal.move(pitch=0, yaw=args.step, yaw_speed=speed)
                else:
                    action = ep.chassis.move(x=0, y=0, z=args.step, z_speed=speed)
                done = action.wait_for_completed(timeout=10)
                move_s = time.perf_counter() - t0
            else:
                done, move_s = True, 0.0
            time.sleep(args.settle)
            img = ep.camera.read_cv2_image(timeout=5, strategy="newest")
            persons = det.detect(img)
            cv2.imwrite(str(out_path(f"scan_{args.method}_{i}.jpg")), draw(img, persons))
            row = {"step": i, "commanded_total": i * args.step, "completed": done,
                   "move_s": round(move_s, 2), "persons": len(persons), **angles}
            rows.append(row)
            print(row)
    except KeyboardInterrupt:
        print("Interrupted.")
    finally:
        ep.chassis.drive_speed(x=0, y=0, z=0)
        ep.gimbal.drive_speed(pitch_speed=0, yaw_speed=0)
        ep.chassis.unsub_attitude()
        ep.gimbal.unsub_angle()
        ep.camera.stop_video_stream()
        ep.close()

    if rows:
        path = out_path(f"scan_{args.method}.csv")
        with open(path, "w", newline="") as f:
            w = csv.DictWriter(f, fieldnames=rows[0].keys())
            w.writeheader()
            w.writerows(rows)
        print(f"\nLog: {path}")
        print("Check: does chassis_yaw / gimbal_yaw_ground change by ~step per row, "
              "and does the last image look like the first one?")


if __name__ == "__main__":
    main()
