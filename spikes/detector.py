"""YOLOX-nano person detector (ONNX, CPU). Shared by the spike scripts.

Input format verified on an S1 frame (frame.jpg): this release
(YOLOX 0.1.1rc0) expects BGR, 0..255, letterboxed with pad value 114,
no mean/std normalisation. The output is raw and needs grid decoding.
"""
from pathlib import Path

import cv2
import numpy as np
import onnxruntime as ort

MODEL_PATH = Path(__file__).parent / "models" / "yolox_nano.onnx"
PERSON_CLASS = 0  # COCO "person"


class PersonDetector:
    def __init__(self, model_path=MODEL_PATH, score_thr=0.4, nms_thr=0.45, threads=None):
        model_path = Path(model_path)
        if not model_path.exists():
            raise FileNotFoundError(
                f"{model_path} missing - run: python spikes/get_model.py")
        opts = ort.SessionOptions()
        if threads:
            opts.intra_op_num_threads = threads
        self.sess = ort.InferenceSession(str(model_path), opts,
                                         providers=["CPUExecutionProvider"])
        inp = self.sess.get_inputs()[0]
        self.input_name = inp.name
        self.in_h, self.in_w = inp.shape[2], inp.shape[3]
        self.score_thr = score_thr
        self.nms_thr = nms_thr
        self.grids, self.strides = self._make_grids()

    def _make_grids(self):
        grids, strides = [], []
        for s in (8, 16, 32):
            hs, ws = self.in_h // s, self.in_w // s
            xv, yv = np.meshgrid(np.arange(ws), np.arange(hs))
            grids.append(np.stack((xv, yv), 2).reshape(-1, 2))
            strides.append(np.full((hs * ws, 1), s))
        return (np.concatenate(grids).astype(np.float32),
                np.concatenate(strides).astype(np.float32))

    def _preprocess(self, img):
        r = min(self.in_h / img.shape[0], self.in_w / img.shape[1])
        resized = cv2.resize(img, (int(img.shape[1] * r), int(img.shape[0] * r)),
                             interpolation=cv2.INTER_LINEAR)
        padded = np.full((self.in_h, self.in_w, 3), 114, dtype=np.uint8)
        padded[:resized.shape[0], :resized.shape[1]] = resized
        blob = padded.transpose(2, 0, 1)[None].astype(np.float32)
        return np.ascontiguousarray(blob), r

    def detect(self, img):
        """Return persons as [(x1, y1, x2, y2, score), ...] in pixel coords of img."""
        blob, r = self._preprocess(img)
        out = self.sess.run(None, {self.input_name: blob})[0][0]
        scores = out[:, 4] * out[:, 5 + PERSON_CLASS]
        keep = scores > self.score_thr
        if not keep.any():
            return []
        out, scores = out[keep], scores[keep]
        xy = (out[:, :2] + self.grids[keep]) * self.strides[keep]
        wh = np.exp(out[:, 2:4]) * self.strides[keep]
        boxes = np.concatenate([xy - wh / 2, wh], 1) / r  # x, y, w, h
        idx = cv2.dnn.NMSBoxes(boxes.tolist(), scores.tolist(), self.score_thr, self.nms_thr)
        h, w = img.shape[:2]
        result = []
        for i in np.array(idx).flatten():
            x, y, bw, bh = boxes[i]
            result.append((float(max(0, x)), float(max(0, y)),
                           float(min(w, x + bw)), float(min(h, y + bh)),
                           float(scores[i])))
        return result


def draw(img, persons, color=(0, 255, 0)):
    for x1, y1, x2, y2, s in persons:
        cv2.rectangle(img, (int(x1), int(y1)), (int(x2), int(y2)), color, 2)
        cv2.putText(img, f"{s:.2f}", (int(x1), int(y1) + 20),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.6, color, 2)
    return img
