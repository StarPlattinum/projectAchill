"""Model files: where they come from, where they live, checksum check.

    python -m achill.models      download every missing or damaged model
"""
import hashlib
import sys
import urllib.request
from dataclasses import dataclass

from achill import ROOT

MODEL_DIR = ROOT / "models"


@dataclass(frozen=True)
class ModelSpec:
    name: str
    url: str
    sha256: str
    filename: str
    license: str

    @property
    def path(self):
        return MODEL_DIR / self.filename


MODELS = {
    "yolox_nano": ModelSpec(
        name="yolox_nano",
        url="https://github.com/Megvii-BaseDetection/YOLOX/releases/download/0.1.1rc0/yolox_nano.onnx",
        sha256="c789161ed43c8269fcd4e67c67eeeb4e80c622da2eb296a20bc6007bd18a0b7d",
        filename="yolox_nano.onnx",
        license="Apache-2.0",
    ),
}


def get(name):
    try:
        return MODELS[name]
    except KeyError:
        raise KeyError(f"Unknown model {name!r}, known: {sorted(MODELS)}") from None


def sha256_of(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def is_valid(spec):
    return spec.path.exists() and sha256_of(spec.path) == spec.sha256


def fetch(spec, log=print):
    if is_valid(spec):
        log(f"[ok]   {spec.name}: {spec.path}")
        return spec.path
    MODEL_DIR.mkdir(parents=True, exist_ok=True)
    tmp = spec.path.with_name(spec.path.name + ".part")
    log(f"[get]  {spec.name}: {spec.url}")
    urllib.request.urlretrieve(spec.url, tmp)
    if sha256_of(tmp) != spec.sha256:
        tmp.unlink()
        raise RuntimeError(f"{spec.name}: checksum mismatch, download discarded")
    tmp.replace(spec.path)
    log(f"[ok]   {spec.name}: {spec.path}")
    return spec.path


def fetch_all(log=print):
    for spec in MODELS.values():
        fetch(spec, log)


if __name__ == "__main__":
    try:
        fetch_all()
    except Exception as e:  # network errors, checksum
        sys.exit(f"Model download failed: {e}")
