# Achill – System-1 person following on the RoboMaster S1

A RoboMaster S1 that is given a description of a person, finds them with a
360° camera scan and follows them at a set distance. A fast **System 1**
(neural person detector + tracker + controller, every frame) acts; a slow
**System 2** (target selection and re-identification) decides who to follow.

**Status – step 2 of 5:** System 1 complete. The robot **follows the first
person it sees** at the set distance (gimbal-lead mode: the gimbal keeps the
person centred, the chassis turns after it and drives forward). No 360° scan
and no re-identification yet.

| Step | Content | State |
|---|---|---|
| 0 | Measurement spike (`spikes/`) | done |
| 1 | Setup, config, sources, detector, preflight, run log | done |
| 2 | Tracker + controller: follow the first person | **this** |
| 3 | 360° scan (gimbal-lead mode) | – |
| 4 | System 2: description matching (CLIP), re-identification | – |
| 5 | Safety layer, evaluation, final docs | – |

## Quickstart (Windows)

Requirements: Python 3.14 from python.org (with the `py` launcher; the robot
SDK `robomaster-sdk-modern` needs 3.14+),
internet for the first setup. For the robot: an S1 with the EP SDK flashed –
see [SETUP.md](SETUP.md) (one-time root + flash).

```powershell
powershell -ExecutionPolicy Bypass -File setup.ps1
```

This creates `.venv`, installs the pinned packages, downloads the model
(checksum-verified) and runs an offline self-test.

**Without the robot:**

```powershell
.\.venv\Scripts\python -m achill --source webcam
.\.venv\Scripts\python -m achill --source tests\fixtures\s1_frame_legs.jpg --no-window
```

**With the S1:** S1 on (two start tones), laptop in the same network
(`conn = "sta"`) or in the S1's Wi-Fi (`conn = "ap"`, see `config.toml`),
**RoboMaster app closed**:

```powershell
.\.venv\Scripts\python -m achill --source s1 --dry-run
.\.venv\Scripts\python -m achill --source s1
```

`--dry-run` shows the computed commands without moving the robot. Without it
the program **asks for confirmation, then the robot moves** until you press
**`q` in the window** (no time limit; set `max_runtime_s` in `config.toml` for one).

**Safety:** SPACE in the window = emergency stop, Ctrl+C when headless. Speeds
are capped in `config.toml` (default 0.2 m/s, gimbal 40 °/s, chassis 30 °/s, no
reversing), the robot never drives closer when the person is cut off at the top
of the image, a watchdog stops the motors if commands stop for 300 ms, and a
motion guard ends the run if the gimbal angle leaves ±120° or grows although the
chassis should bring it back. Webcam and replay sources never move anything.

Every run writes `runs/<time>_<source>/frames.csv` (fps, detector time, number
of people, state, target, distance estimate, commands). No camera images are stored.

## Quickstart (macOS, Apple Silicon)

Requirements: a Mac with an M-series chip (Intel Macs are not supported –
onnxruntime has no Intel macOS build for Python 3.14), Python 3.14 from
python.org or `brew install python@3.14`, internet for the first setup.

```bash
bash setup.sh
.venv/bin/python -m achill --source webcam
.venv/bin/python -m achill --source tests/fixtures/s1_frame_legs.jpg --no-window
.venv/bin/python -m achill --source s1 --dry-run
```

All other commands are the same as on Windows, with `.venv/bin/python` instead
of `.\.venv\Scripts\python`. First webcam use: allow your terminal under
System Settings → Privacy & Security → Camera. If macOS asks whether Python may
accept incoming connections, allow it – otherwise the S1 is never found.

## Configuration

All settings are in [config.toml](config.toml): connection mode, stream
resolution, webcam index, detector and tracker thresholds, and in `[follow]`
target distance, camera tilt, speed limits and gains. `distance_k` is an
**uncalibrated guess** until measured with `spikes/distance_calib.py`.

## Checks and tests

```powershell
.\.venv\Scripts\python -m achill.preflight --robot
.\.venv\Scripts\python -m unittest discover -s tests -t .
```

## Troubleshooting

| Symptom | Fix |
|---|---|
| `SDK ports free: FAIL` / `WinError 10048` | Close the RoboMaster app (it holds the SDK's discovery port). |
| `No connection to the S1` in `sta` mode | Phone hotspots often block device-to-device traffic – use `conn = "ap"` and join the S1's Wi-Fi. |
| `send_sync_msg ... timeout!` while connecting | Normal for this SDK; the connection still succeeds. |
| `python` opens the Microsoft Store | Use `py` / the `.venv` Python as shown above. |
| setup.ps1 is blocked | Start it as shown: `powershell -ExecutionPolicy Bypass -File setup.ps1`. |
| Wrong camera opens | Change `[webcam] index` in `config.toml` (on a Mac, an iPhone via Continuity Camera can take index 0). |
| macOS: `Cannot open webcam` | Allow the terminal app under System Settings → Privacy & Security → Camera, then restart the terminal. |
| macOS: `No connection to the S1` | Allow Python in the macOS firewall prompt (System Settings → Network → Firewall → Options). |
| macOS: `bad interpreter` / `\r` errors in setup.sh | The file got Windows line endings – pull again (`.gitattributes` enforces LF). |
| Robot sways left/right around the person | Lower `yaw_gain` or raise `yaw_deadzone` in `[follow]`. |
| Robot stops too early / drives too close | Calibrate `distance_k` (`spikes/distance_calib.py`). |

## Layout

```
achill/              the application (python -m achill)
  perception/        person detector (YOLOX-nano, ONNX) and tracker
  system1/           follow controller and WAIT/FOLLOW/LOST state machine
  actuators.py       S1 motor commands with limits and watchdog / dry run
  sources.py         S1 / webcam / replay frame sources
  preflight.py       checks with readable fixes
config.toml          settings
setup.ps1            one-time setup
tests/               offline tests (no hardware)
spikes/              step-0 measurements and results
SETUP.md             S1 root + SDK flash (one-time)
```

Models: YOLOX-nano (Megvii, Apache-2.0), downloaded by `setup.ps1`.
