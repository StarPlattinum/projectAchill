"""Checks before a run, each with a readable fix.

    python -m achill.preflight            offline checks
    python -m achill.preflight --robot    also check that the SDK discovery ports are free

The robot connection itself is tested when the S1 source opens.
"""
import argparse
import importlib
import socket
import sys
from dataclasses import dataclass

from achill import config, models

MIN_PYTHON = (3, 14)  # robomaster-sdk-modern requires >= 3.14
# UDP ports the SDK binds to find the robot: 45678 when no serial number is
# given (our case, robomaster/conn.py scan_robot_ip), 40927 with a serial number.
SDK_DISCOVERY_PORTS = (45678, 40927)


@dataclass
class Check:
    name: str
    ok: bool
    detail: str = ""


def check_python():
    v = sys.version_info
    ok = v >= MIN_PYTHON
    return Check("Python version", ok,
                 f"{v.major}.{v.minor}" + ("" if ok else f" - need {MIN_PYTHON[0]}.{MIN_PYTHON[1]}+"))


def check_packages():
    missing = []
    for mod in ("cv2", "numpy", "onnxruntime", "robomaster"):
        try:
            importlib.import_module(mod)
        except Exception as e:
            missing.append(f"{mod} ({e.__class__.__name__})")
    return Check("Packages", not missing,
                 "all importable" if not missing else
                 "missing: " + ", ".join(missing) + " - run setup.ps1")


def check_model(cfg):
    try:
        spec = models.get(cfg.detector.model)
    except KeyError as e:
        return Check("Detector model", False, str(e))
    if not spec.path.exists():
        return Check("Detector model", False, f"{spec.path} missing - run: python -m achill.models")
    if not models.is_valid(spec):
        return Check("Detector model", False,
                     f"{spec.path} damaged (checksum) - delete it and run: python -m achill.models")
    return Check("Detector model", True, spec.filename)


def check_discovery_ports():
    busy = []
    for port in SDK_DISCOVERY_PORTS:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        try:
            s.bind(("0.0.0.0", port))
        except OSError:
            busy.append(port)
        finally:
            s.close()
    ports = "/".join(f"UDP {p}" for p in SDK_DISCOVERY_PORTS)
    if busy:
        return Check("SDK ports free", False,
                     f"UDP {', '.join(map(str, busy))} in use - close the RoboMaster app "
                     f"(or another script talking to the robot)")
    return Check("SDK ports free", True, ports)


def run_checks(cfg, robot=False):
    checks = [check_python(), check_packages(), check_model(cfg)]
    if robot:
        checks.append(check_discovery_ports())
    return checks


def report(checks):
    for c in checks:
        print(f"  [{'ok' if c.ok else 'FAIL'}] {c.name}: {c.detail}")
    return all(c.ok for c in checks)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--config", default=str(config.DEFAULT_PATH))
    ap.add_argument("--robot", action="store_true")
    args = ap.parse_args(argv)
    try:
        cfg = config.load(args.config)
    except config.ConfigError as e:
        print(f"  [FAIL] Config: {e}")
        return 1
    print("Preflight:")
    return 0 if report(run_checks(cfg, robot=args.robot)) else 1


if __name__ == "__main__":
    sys.exit(main())
