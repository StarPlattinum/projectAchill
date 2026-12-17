"""Per-frame CSV log of a run. No images are stored."""
import csv
import statistics
import time
from pathlib import Path

FIELDS = ["t_s", "frame", "infer_ms", "persons", "top_score",
          "state", "target_id", "err_x", "distance_m", "gimbal_rel_yaw",
          "yaw_cmd", "chassis_yaw_cmd", "fwd_cmd"]


def _fmt(v, digits=3):
    return "" if v is None else f"{v:.{digits}f}"


class RunLog:
    def __init__(self, run_dir, source_name):
        stamp = time.strftime("%Y%m%d-%H%M%S")
        self.dir = Path(run_dir) / f"{stamp}_{source_name}"
        self.dir.mkdir(parents=True, exist_ok=True)
        self.path = self.dir / "frames.csv"
        # line-buffered: every row reaches the disk, also if the process is killed
        self._file = open(self.path, "w", newline="", buffering=1)
        self._writer = csv.DictWriter(self._file, fieldnames=FIELDS)
        self._writer.writeheader()
        self._t0 = time.perf_counter()
        self._times, self._infer = [], []

    def log(self, frame, infer_ms, detections, step=None):
        t = time.perf_counter() - self._t0
        self._times.append(t)
        self._infer.append(infer_ms)
        row = {
            "t_s": f"{t:.3f}", "frame": frame, "infer_ms": f"{infer_ms:.2f}",
            "persons": len(detections),
            "top_score": f"{max((d.score for d in detections), default=0):.3f}",
        }
        if step is not None:
            row.update({
                "state": step.state.value,
                "target_id": "" if step.target_id is None else step.target_id,
                "err_x": _fmt(step.info.get("err_x")),
                "distance_m": _fmt(step.info.get("distance_m"), 2),
                "gimbal_rel_yaw": _fmt(step.info.get("gimbal_rel_yaw"), 1),
                "yaw_cmd": f"{step.command.yaw_speed:.1f}",
                "chassis_yaw_cmd": f"{step.command.chassis_yaw_speed:.1f}",
                "fwd_cmd": f"{step.command.forward_speed:.3f}",
            })
        self._writer.writerow(row)

    def close(self):
        self._file.close()
        return self.summary()

    def summary(self):
        n = len(self._times)
        span = self._times[-1] - self._times[0] if n > 1 else 0
        return {
            "frames": n,
            "fps": (n - 1) / span if span > 0 else None,
            "infer_ms_median": statistics.median(self._infer) if n else None,
            "log": str(self.path),
        }
