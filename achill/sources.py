"""Frame sources with one interface: read() -> BGR image or None (end), close().

S1Source only streams video here; it never moves the robot.
"""
import queue
from pathlib import Path

import cv2

VIDEO_SUFFIXES = {".mp4", ".avi", ".mov", ".mkv"}
IMAGE_SUFFIXES = {".jpg", ".jpeg", ".png", ".bmp"}


class SourceError(Exception):
    pass


def sdk_conn_type(conn):
    """The SDK compares the connection type with `is` (robomaster/conn.py), so a
    string read from config.toml never matches - return the SDK's own object."""
    from robomaster import conn as rm_conn
    return {"sta": rm_conn.CONNECTION_WIFI_STA, "ap": rm_conn.CONNECTION_WIFI_AP}[conn]


def connect_robot(conn):
    """Connect to the S1 via the SDK; raise SourceError with a readable hint."""
    from robomaster import robot  # only needed for the robot
    sdk_conn = sdk_conn_type(conn)
    print("Connecting to the S1 ... (the SDK may log a few "
          "'send_sync_msg ... timeout!' lines first - harmless)")
    ep = robot.Robot()
    try:
        ok = ep.initialize(conn_type=sdk_conn)
    except Exception as e:
        ok, err = False, e
    else:
        err = None
    if not ok:
        hint = ("laptop and S1 in the same network and the network allows device-to-device "
                "traffic (phone hotspots often don't - then use conn = \"ap\")"
                if conn == "sta" else
                "laptop connected to the S1's own Wi-Fi (RMS1-...)")
        raise SourceError(f"No connection to the S1 (conn={conn}). Check: S1 switched on "
                          f"(two start tones), RoboMaster app closed, {hint}."
                          + (f" SDK error: {err}" if err else ""))
    return ep


class S1Source:
    def __init__(self, conn="sta", resolution="720p", read_timeout=5.0):
        self._ep = connect_robot(conn)
        self._timeout = read_timeout
        if not self._ep.camera.start_video_stream(display=False, resolution=resolution):
            self._ep.close()
            raise SourceError("S1 connected, but the video stream did not start.")
        self.name = f"s1-{conn}"

    @property
    def robot(self):
        """The SDK robot connection, shared with the actuator."""
        return self._ep

    def read(self):
        try:
            return self._ep.camera.read_cv2_image(timeout=self._timeout, strategy="newest")
        except queue.Empty:
            raise SourceError(f"No frame from the S1 for {self._timeout:.0f} s.") from None

    def close(self):
        try:
            self._ep.camera.stop_video_stream()
        finally:
            self._ep.close()


class WebcamSource:
    def __init__(self, index=0):
        self._cap = cv2.VideoCapture(index)
        if not self._cap.isOpened():
            raise SourceError(f"Cannot open webcam {index} - try another [webcam] index "
                              f"in config.toml.")
        self.name = f"webcam-{index}"

    def read(self):
        ok, img = self._cap.read()
        if not ok:
            raise SourceError("Webcam stopped delivering frames.")
        return img

    def close(self):
        self._cap.release()


class ReplaySource:
    """A video file (frame by frame) or a single image (returned once)."""

    def __init__(self, path):
        self._path = Path(path)
        suffix = self._path.suffix.lower()
        if not self._path.exists():
            raise SourceError(f"File not found: {self._path}")
        self._cap, self._image = None, None
        if suffix in VIDEO_SUFFIXES:
            self._cap = cv2.VideoCapture(str(self._path))
            if not self._cap.isOpened():
                raise SourceError(f"Cannot open video {self._path}")
        elif suffix in IMAGE_SUFFIXES:
            self._image = cv2.imread(str(self._path))
            if self._image is None:
                raise SourceError(f"Cannot read image {self._path}")
        else:
            raise SourceError(f"Unsupported file type {suffix!r}")
        self.name = f"replay-{self._path.name}"

    def read(self):
        if self._cap is not None:
            ok, img = self._cap.read()
            return img if ok else None
        img, self._image = self._image, None
        return img

    def close(self):
        if self._cap is not None:
            self._cap.release()


def open_source(spec, cfg):
    """spec: 's1', 'webcam' or a file path."""
    if spec == "s1":
        return S1Source(cfg.robot.conn, cfg.robot.resolution)
    if spec == "webcam":
        return WebcamSource(cfg.webcam.index)
    return ReplaySource(spec)
