import cv2
from robomaster import robot

ep = robot.Robot()
ep.initialize(conn_type="sta")
print("verbunden")

cam = ep.camera
cam.start_video_stream(display=False)
img = cam.read_cv2_image(timeout=5)
cv2.imwrite("frame.jpg", img)
cam.stop_video_stream()
print("Bild gespeichert: frame.jpg")

ep.chassis.move(x=0.5, y=0, z=0, xy_speed=0.5).wait_for_completed()
print("gefahren")

ep.close()