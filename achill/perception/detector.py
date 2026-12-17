"""YOLOX-nano person detector (ONNX, CPU) - the System-1 perception model.

Input format verified on a real S1 frame (spike, 2026-12-17): this release
(YOLOX 0.1.1rc0) expects BGR, 0..255, letterboxed with pad value 114, no
mean/std normalisation. The output is raw and needs grid decoding.
"""
from dataclasses import dataclass
from pathlib import Path

import cv2
import numpy as np
import onnxruntime as ort

PERSON_CLASS = 0  # COCO "person"


@dataclass(frozen=True)
class Detection:
    x1: float
    y1: float
    x2: float
    y2: float
    score: float

    @property
    def width(self):
        return self.x2 - self.x1

    @property
    def height(self):
        return self.y2 - self.y1


class PersonDetector:
    def __init__(self, model_path, score_threshold=0.4, nms_threshold=0.45, threads=0):
        model_path = Path(model_path)
        if not model_path.exists():
            raise FileNotFoundError(f"{model_path} missing - run: python -m achill.models")
        opts = ort.SessionOptions()
        if threads:
            opts.intra_op_num_threads = threads
        self._sess = ort.InferenceSession(str(model_path), opts,
                                          providers=["CPUExecutionProvider"])
        inp = self._sess.get_inputs()[0]
        self._input_name = inp.name
        self._in_h, self._in_w = inp.shape[2], inp.shape[3]
        self.score_threshold = score_threshold
        self.nms_threshold = nms_threshold
        self._grids, self._strides = self._make_grids()

    def _make_grids(self):
        grids, strides = [], []
        for s in (8, 16, 32):
            hs, ws = self._in_h // s, self._in_w // s
            xv, yv = np.meshgrid(np.arange(ws), np.arange(hs))
            grids.append(np.stack((xv, yv), 2).reshape(-1, 2))
            strides.append(np.full((hs * ws, 1), s))
        return (np.concatenate(grids).astype(np.float32),
                np.concatenate(strides).astype(np.float32))

    def _preprocess(self, img):
        r = min(self._in_h / img.shape[0], self._in_w / img.shape[1])
        resized = cv2.resize(img, (int(img.shape[1] * r), int(img.shape[0] * r)),
                             interpolation=cv2.INTER_LINEAR)
        padded = np.full((self._in_h, self._in_w, 3), 114, dtype=np.uint8)
        padded[:resized.shape[0], :resized.shape[1]] = resized
        blob = padded.transpose(2, 0, 1)[None].astype(np.float32)
        return np.ascontiguousarray(blob), r

    def detect(self, img):
        """Return the persons in img (BGR) as a list of Detection, pixel coordinates."""
        blob, r = self._preprocess(img)
        out = self._sess.run(None, {self._input_name: blob})[0][0]
        scores = out[:, 4] * out[:, 5 + PERSON_CLASS]
        keep = scores > self.score_threshold
        if not keep.any():
            return []
        out, scores = out[keep], scores[keep]
        xy = (out[:, :2] + self._grids[keep]) * self._strides[keep]
        wh = np.exp(out[:, 2:4]) * self._strides[keep]
        boxes = np.concatenate([xy - wh / 2, wh], 1) / r  # x, y, w, h
        idx = cv2.dnn.NMSBoxes(boxes.tolist(), scores.tolist(),
                               self.score_threshold, self.nms_threshold)
        h, w = img.shape[:2]
        result = []
        for i in np.array(idx).flatten():
            x, y, bw, bh = boxes[i]
            result.append(Detection(float(max(0, x)), float(max(0, y)),
                                    float(min(w, x + bw)), float(min(h, y + bh)),
                                    float(scores[i])))
        return result


def draw(img, detections, color=(0, 255, 0)):
    for d in detections:
        cv2.rectangle(img, (int(d.x1), int(d.y1)), (int(d.x2), int(d.y2)), color, 2)
        cv2.putText(img, f"{d.score:.2f}", (int(d.x1), int(d.y1) + 20),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.6, color, 2)
    return img
