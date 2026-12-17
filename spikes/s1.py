"""Small helpers shared by the spike scripts that talk to the S1."""
from pathlib import Path

OUT_DIR = Path(__file__).parent / "out"


def add_conn_arg(parser):
    parser.add_argument("--conn", choices=["sta", "ap"], default="sta",
                        help="sta = same network as the laptop, ap = S1's own Wi-Fi")


def connect(conn):
    from robomaster import robot  # imported here so offline scripts don't need it
    ep = robot.Robot()
    if not ep.initialize(conn_type=conn):
        raise SystemExit("Could not connect to the S1. Is the RoboMaster app closed? "
                         "Same network / right --conn mode?")
    print(f"Connected ({conn}).")
    return ep


def out_path(name):
    OUT_DIR.mkdir(exist_ok=True)
    return OUT_DIR / name
