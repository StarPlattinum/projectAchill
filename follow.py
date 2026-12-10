import time
import cv2
import numpy as np
import av
import queue
from robomaster import robot
from robomaster import camera
from robomaster import media
from julia import load_model


# ---- Julia laden ----
engine = load_model("Julia-1", device="cpu",
                    strict_encoding=True, max_length=512, head_length=256)

questions = {
    "position": {"type": "choice", "instructions": "Where is the target in the image?",
        "criteria": {"left": "the target is on the left side",
                     "center": "the target is in the center",
                     "right": "the target is on the right side"}},
    "distance": {"type": "choice", "instructions": "How far is the target from the robot?",
        "criteria": {"far": "the target is far away from the robot",
                     "medium": "the target is at medium distance from the robot",
                     "close": "the target is very close to the robot"}},
    "obstacle": {"type": "choice", "instructions": "Is there an obstacle in front of the robot?",
        "criteria": {"no": "the path ahead is free",
                     "yes": "there is an obstacle in front of the robot"}},
}

# ---- Farbe / Erkennung ----
LOWER = np.array([100, 110, 50])
UPPER = np.array([130, 255, 255])
MIN_AREA = 500
IGNORE_BOTTOM = 0.18

# ---- Regelung ----
DRIVE_FORWARD = False
KP = 110                  # Gimbal-Verstaerkung
YAW_MAX = 60              # max. Gimbal-Drehgeschwindigkeit deg/s (hoeher = faengt schnelleres ein)
DEADZONE = 0.06
FWD_SPEED = 0.3
JULIA_PERIOD = 0.4        # Julia hoechstens alle 0.4 s fragen (entkoppelt vom Zielen)
SEARCH_SPEED = 35         # Suchdrehung, wenn Ziel verloren
SEARCH_TIME = 1.5         # so lange suchen, dann aufhoeren
SHOW_WINDOW = True

def _safe_decode(self, data):
    """Wie das Original, aber kaputte H.264-Pakete werden übersprungen."""
    frames = []
    for packet in self._codec.parse(data):
        try:
            decoded = self._codec.decode(packet)
        except av.error.InvalidDataError:
            continue                      # kaputtes Paket ignorieren
        for frame in decoded:
            image = frame.to_ndarray(format="bgr24")
            h, w = image.shape[:2]
            frames.append((image.tobytes(), w, h, image.strides[0]))
    return frames

media._PyAVH264Decoder.decode = _safe_decode

def detect_target(img):
    h, w = img.shape[:2]
    roi_h = int(h * (1 - IGNORE_BOTTOM))
    hsv = cv2.cvtColor(img[:roi_h], cv2.COLOR_BGR2HSV)
    mask = cv2.inRange(hsv, LOWER, UPPER)
    cnts, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    if not cnts:
        return None
    c = max(cnts, key=cv2.contourArea)
    if cv2.contourArea(c) < MIN_AREA:
        return None
    bx, by, bw, bh = cv2.boundingRect(c)
    x = (bx + bw / 2) / w
    size = (bw * bh) / (w * h)
    return x, size, (bx, by, bw, bh)

def describe(x, size, obs):
    pos = ("on the left side" if x < 0.35 else
           "on the right side" if x > 0.65 else "in the center")
    dist = ("very close to the robot" if size > 0.35 else
            "far away from the robot" if size < 0.15 else
            "at medium distance from the robot")
    o = ("There is an obstacle right in front of the robot." if obs
         else "The path ahead is free.")
    return f"The target bottle is {pos} of the camera image and {dist}. {o}"

def main():
    ep = robot.Robot()
    ep.initialize(conn_type="ap")
    cam = ep.camera
    gimbal = ep.gimbal
    chassis = ep.chassis

    cam.start_video_stream(display=False, resolution=camera.STREAM_360P)
    gimbal.recenter().wait_for_completed()
    if SHOW_WINDOW:
        cv2.namedWindow("frame", cv2.WINDOW_NORMAL)
    print("Folge-Modus (schnelles Zielen + gedrosselte Julia). 'q'/Strg+C beendet.")
    last_ans = {"distance": {"choice": "far"}, "obstacle": {"choice": "no"},
                "position": {"choice": "center"}}
    last_julia_t = 0.0
    last_sign = 1.0           # +1 = Ziel war rechts, -1 = links
    lost_since = None

    try:
        while True:
            try:
                img = cam.read_cv2_image(timeout=5, strategy="newest")
            except queue.Empty:
                print("kein Bild, warte ...")
                gimbal.drive_speed(pitch_speed=0, yaw_speed=0)
                chassis.drive_speed(x=0, y=0, z=0)
                continue
            res = detect_target(img)
            now = time.time()

            if res is None:
                # --- Ziel verloren: in letzter Richtung suchen ---
                if lost_since is None:
                    lost_since = now
                yaw = last_sign * SEARCH_SPEED if (now - lost_since) < SEARCH_TIME else 0.0
                gimbal.drive_speed(pitch_speed=0, yaw_speed=yaw)
                if DRIVE_FORWARD:
                    chassis.drive_speed(x=0, y=0, z=0, timeout=0.5)
                print(f"kein Ziel -> suche yaw={yaw:.0f}")
            else:
                lost_since = None
                x, size, (bx, by, bw, bh) = res
                err = x - 0.5
                last_sign = 1.0 if err > 0 else -1.0

                # --- schnelles Zielen (jedes Frame, ohne Julia) ---
                yaw = 0.0 if abs(err) < DEADZONE else max(-YAW_MAX, min(YAW_MAX, KP * err))
                gimbal.drive_speed(pitch_speed=0, yaw_speed=yaw)

                # --- Julia nur gedrosselt fuer die Entscheidung ---
                if now - last_julia_t >= JULIA_PERIOD:
                    last_ans = engine.predict(state=describe(x, size, obs=False),
                                              questions=questions)["answers"]
                    last_julia_t = now
                dist = last_ans["distance"]["choice"]
                obs = last_ans["obstacle"]["choice"]

                if DRIVE_FORWARD:
                    centered = abs(err) < 0.12
                    fwd = FWD_SPEED if (centered and dist != "close" and obs == "no") else 0
                    chassis.drive_speed(x=fwd, y=0, z=0, timeout=0.5)

                print(f"x={x:.2f} err={err:+.2f} size={size:.2f} | "
                      f"{dist}/{obs} -> yaw={yaw:.0f}")
                if SHOW_WINDOW:
                    cv2.rectangle(img, (bx, by), (bx + bw, by + bh), (0, 255, 0), 2)

            if SHOW_WINDOW:
                cv2.imshow("frame", img)
                if cv2.waitKey(1) & 0xFF == ord("q"):
                    break
    finally:
        gimbal.drive_speed(pitch_speed=0, yaw_speed=0)
        if DRIVE_FORWARD:
            chassis.drive_speed(x=0, y=0, z=0)
        cam.stop_video_stream()
        cv2.destroyAllWindows()
        ep.close()

if __name__ == "__main__":
    main()
