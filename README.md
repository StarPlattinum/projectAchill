# Achill – System-1 person following on the RoboMaster S1

A RoboMaster S1 that is given a description of a person, finds them with a
360° camera scan and follows them at a set distance. A fast **System 1**
(neural person detector + tracker + controller, every frame) acts; a slow
**System 2** (target selection and re-identification) decides who to follow.

**Status – step 1 of 5:** deployable base with System-1 perception. The robot
streams video and people are detected live; **the robot does not move yet.**

| Step | Content | State |
|---|---|---|
| 0 | Measurement spike (`spikes/`) | done |
| 1 | Setup, config, sources, detector, preflight, run log | **this** |
| 2 | Tracker + controller: follow the first person | – |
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
.\.venv\Scripts\python -m achill --source s1
```

Every run writes `runs/<time>_<source>/frames.csv` (fps, detector time, number
of people). No camera images are stored.

## Configuration

All settings are in [config.toml](config.toml): connection mode, stream
resolution, webcam index, detector thresholds. `[follow]` is used from step 2 on.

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
| Wrong camera opens | Change `[webcam] index` in `config.toml`. |

## Layout

```
achill/              the application (python -m achill)
  perception/        System 1: person detector (YOLOX-nano, ONNX)
  sources.py         S1 / webcam / replay frame sources
  preflight.py       checks with readable fixes
config.toml          settings
setup.ps1            one-time setup
tests/               offline tests (no hardware)
spikes/              step-0 measurements and results
SETUP.md             S1 root + SDK flash (one-time)
```

Models: YOLOX-nano (Megvii, Apache-2.0), downloaded by `setup.ps1`.
