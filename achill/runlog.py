"""Per-frame CSV log of a run. No images are stored."""
import csv
import statistics
import time
from pathlib import Path

FIELDS = ["t_s", "frame", "infer_ms", "persons", "top_score"]


class RunLog:
    def __init__(self, run_dir, source_name):
        stamp = time.strftime("%Y%m%d-%H%M%S")
        self.dir = Path(run_dir) / f"{stamp}_{source_name}"
        self.dir.mkdir(parents=True, exist_ok=True)
        self.path = self.dir / "frames.csv"
        self._file = open(self.path, "w", newline="")
        self._writer = csv.DictWriter(self._file, fieldnames=FIELDS)
        self._writer.writeheader()
        self._t0 = time.perf_counter()
        self._times, self._infer = [], []

    def log(self, frame, infer_ms, detections):
        t = time.perf_counter() - self._t0
        self._times.append(t)
        self._infer.append(infer_ms)
        self._writer.writerow({
            "t_s": f"{t:.3f}", "frame": frame, "infer_ms": f"{infer_ms:.2f}",
            "persons": len(detections),
            "top_score": f"{max((d.score for d in detections), default=0):.3f}",
        })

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
