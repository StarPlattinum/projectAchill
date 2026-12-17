"""Download the YOLOX-nano ONNX model and verify its checksum.

Source: Megvii YOLOX release 0.1.1rc0 (Apache-2.0), about 3.7 MB.
Usage:  python spikes/get_model.py
"""
import hashlib
import sys
import urllib.request

from detector import MODEL_PATH

URL = "https://github.com/Megvii-BaseDetection/YOLOX/releases/download/0.1.1rc0/yolox_nano.onnx"
SHA256 = "c789161ed43c8269fcd4e67c67eeeb4e80c622da2eb296a20bc6007bd18a0b7d"


def sha256(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    if MODEL_PATH.exists() and sha256(MODEL_PATH) == SHA256:
        print(f"OK, already present: {MODEL_PATH}")
        return
    MODEL_PATH.parent.mkdir(parents=True, exist_ok=True)
    tmp = MODEL_PATH.with_suffix(".part")
    print(f"Downloading {URL}")
    urllib.request.urlretrieve(URL, tmp)
    if sha256(tmp) != SHA256:
        tmp.unlink()
        sys.exit("Checksum mismatch - file discarded.")
    tmp.replace(MODEL_PATH)
    print(f"OK: {MODEL_PATH}")


if __name__ == "__main__":
    main()
