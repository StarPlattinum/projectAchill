import cv2
import numpy as np
from robomaster import robot

# --- Zielfarbe in HSV: Blau (blauer Eimer). Zum Tunen anpassen. ---
# OpenCV-HSV: H 0-179, S 0-255, V 0-255
LOWER = np.array([100, 110, 50])
UPPER = np.array([130, 255, 255])

MIN_AREA = 500   # Pixel; kleiner = ignoriert (Rauschen)

def detect_target(img):
    """Sucht den größten Farb-Blob. Gibt (x, size, box) oder None zurück."""
    h, w = img.shape[:2]
    hsv = cv2.cvtColor(img, cv2.COLOR_BGR2HSV)
    mask = cv2.inRange(hsv, LOWER, UPPER)
    cnts, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    if not cnts:
        return None
    c = max(cnts, key=cv2.contourArea)
    if cv2.contourArea(c) < MIN_AREA:
        return None
    bx, by, bw, bh = cv2.boundingRect(c)
    x = (bx + bw / 2) / w          # 0..1  horizontale Position im Bild
    size = (bw * bh) / (w * h)     # 0..1  Flächenanteil (Proxy für Abstand)
    return x, size, (bx, by, bw, bh)

def describe(x, size, obs):
    """Baut denselben Satz wie test_julia.py – Julia kennt genau dieses Format."""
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
    ep.initialize(conn_type="sta")      # "ap" im Direkt-Modus
    cam = ep.camera
    cam.start_video_stream(display=False)
    print("Kamera laeuft. Ziel vor die Kamera halten. 'q' im Fenster zum Beenden.")
    try:
        while True:
            img = cam.read_cv2_image(timeout=5)
            res = detect_target(img)
            obs = False                 # Hindernis vorerst fest "frei" – kommt spaeter

            if res is None:
                print("kein Ziel")
            else:
                x, size, (bx, by, bw, bh) = res
                state = describe(x, size, obs)
                print(f"x={x:.2f} size={size:.2f} | {state}")
                cv2.rectangle(img, (bx, by), (bx + bw, by + bh), (0, 255, 0), 2)

            cv2.imshow("frame", img)
            if cv2.waitKey(1) & 0xFF == ord("q"):
                break
    finally:
        cam.stop_video_stream()
        cv2.destroyAllWindows()
        ep.close()

if __name__ == "__main__":
    main()
