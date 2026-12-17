"""Minimal SORT-style tracker: gives each detected person a stable ID.

Matching is greedy, in two passes:
1. by box overlap (IoU),
2. leftovers by centre distance - the detector sometimes changes a person's box
   shape abruptly (split into two boxes, then one differently sized box), which
   drops the IoU below the threshold although the person did not move
   (S1 test run 2026-12-17, frames 806-815).
Position only - two people who cross can swap IDs; appearance-based
re-identification is added in step 4.
"""
import math
from dataclasses import dataclass

from achill.perception.detector import Detection


def iou(a, b):
    ix = max(0.0, min(a.x2, b.x2) - max(a.x1, b.x1))
    iy = max(0.0, min(a.y2, b.y2) - max(a.y1, b.y1))
    inter = ix * iy
    union = a.width * a.height + b.width * b.height - inter
    return inter / union if union > 0 else 0.0


@dataclass
class Track:
    id: int
    box: Detection
    hits: int = 1      # frames in which this track was matched
    missed: int = 0    # consecutive frames without a match

    @property
    def visible(self):
        return self.missed == 0


def center_distance(a, b):
    return math.hypot((a.x1 + a.x2 - b.x1 - b.x2) / 2, (a.y1 + a.y2 - b.y1 - b.y2) / 2)


class Tracker:
    def __init__(self, iou_threshold=0.3, confirm_hits=3, max_missed=15, center_gate=0.15):
        self.iou_threshold = iou_threshold
        self.confirm_hits = confirm_hits
        self.max_missed = max_missed
        self.center_gate = center_gate
        self._tracks = []
        self._next_id = 1

    def confirmed(self, track):
        return track.hits >= self.confirm_hits

    def update(self, detections, frame_w=None):
        """Feed one frame's detections; return all live tracks (oldest first).

        frame_w enables the second matching pass (centre distance)."""
        used_t, used_d = set(), set()

        def assign(ti, di):
            t = self._tracks[ti]
            t.box, t.hits, t.missed = detections[di], t.hits + 1, 0
            used_t.add(ti)
            used_d.add(di)

        pairs = sorted(((iou(t.box, d), ti, di)
                        for ti, t in enumerate(self._tracks)
                        for di, d in enumerate(detections)), reverse=True)
        for overlap, ti, di in pairs:
            if overlap < self.iou_threshold:
                break
            if ti not in used_t and di not in used_d:
                assign(ti, di)

        if frame_w and self.center_gate > 0:
            gate = self.center_gate * frame_w
            pairs = sorted((center_distance(t.box, d), ti, di)
                           for ti, t in enumerate(self._tracks) if ti not in used_t
                           for di, d in enumerate(detections) if di not in used_d)
            for dist, ti, di in pairs:
                if dist > gate:
                    break
                if ti not in used_t and di not in used_d:
                    assign(ti, di)

        live = []
        for ti, t in enumerate(self._tracks):
            if ti not in used_t:
                t.missed += 1
            if t.missed <= self.max_missed:
                live.append(t)
        for di, d in enumerate(detections):
            if di not in used_d:
                live.append(Track(self._next_id, d))
                self._next_id += 1
        self._tracks = live
        return list(live)
