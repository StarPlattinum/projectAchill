# Step 0 – Measurement spike

Throwaway scripts that measure the assumptions behind the person-following design
before we build on them. The numbers go into the report.

## Setup (once, Windows, from the repo root)

```powershell
.\robovenv\Scripts\activate
pip install -r spikes\requirements.txt
python spikes\get_model.py
```

Before any S1 script: S1 on (two start tones), laptop in the same network
(`--conn sta`, default) or in the S1 Wi-Fi (`--conn ap`), **RoboMaster app closed**.

## Scripts (run in this order)

| # | Command | Robot moves? | Answers |
|---|---|---|---|
| 2a | `python spikes\detector_bench.py --source frame.jpg --no-window` | – | Detector speed, no hardware |
| 2b | `python spikes\detector_bench.py --source webcam` | – | Detector on live people |
| 1 | `python spikes\s1_stream_bench.py --no-window`, then without `--no-window` for latency snapshots | no | S1 frame rate, jitter, latency |
| 2c | `python spikes\detector_bench.py --source s1 --no-window` | no | Full loop rate S1 → detector |
| 4 | `python spikes\distance_calib.py`, then `--pitch 15` | gimbal tilts only | Distance from box size, low-camera problem |
| 3 | `python spikes\gimbal_lead_test.py`, then `--method chassis` | **turns on the spot** | Does the 360° step scan work? |

Outputs (images, CSV) go to `spikes\out\` (not committed – may contain people).

## Results

Measured 2026-12-17, `--conn sta`, laptop CPU only.

| Question | Result |
|---|---|
| S1 stream fps (720p, no window) | **30.1 fps** (602 frames / 20 s) |
| S1 frame interval | median 33 ms, p95 41 ms, max 64 ms |
| S1 latency (snapshots) | **median ~103 ms, mean ~114 ms, range 96–142 ms** (10 snapshots: 100, 96, 122, 104, 139, 142, 130, 101, 101, 102). Glass to glass, so it includes the laptop screen's own display delay; resolution ±1 frame (33 ms). |
| Detector inference median / p95 (laptop CPU) | **7.9 / 8.9 ms** on S1 frames, 8.6 / 9.5 ms on `frame.jpg`, 8.7 / 11.9 ms on webcam |
| Loop rate S1 → detector | **30.1 fps** – limited by the stream, not the model (~125 fps model-only) |
| Webcam loop rate | 30.2 fps (no person in view, so detection not checked there) |
| Distance fit (height / width) | *not measured yet* – needs a person at taped distances |
| Closest distance with full body visible | *not measured yet* |
| Gimbal-lead scan, 8 × 45° | **Works.** ~0.8 s per 45° step at 60 °/s. Chassis IMU: 349.9° total (≈44.4° per step, ~10° short over a full turn) – confirmed by first vs last frame. `gimbal_yaw_ground` claims 360° and is wrong. |
| Chassis scan (`CHASSIS_LEAD`), 8 × 45° | **Unusable for scanning.** Chassis turns accurately (359.3°), but the gimbal holds its world heading until its stop at ~269° relative, so the camera sees the same view for 6 of 8 steps. The script leaves the gimbal at that stop (no recenter at the end). |

### Observations

- **Low camera:** people close to the robot show up as legs only. In the gimbal scan the detector
  found 4 real people (seated legs, 0.76–0.79 and standing legs), but **missed close-up legs**
  in 3 frames. No false positives seen.
- **Overlap:** at 45° steps neighbouring frames overlap, so the same person appears in two
  stops – candidates need merging by heading.
- **Direction signs:** gimbal yaw + → chassis yaw increases; `chassis.move(z=+)` → chassis yaw decreases.
- **Startup:** every connection logs 3 `send_sync_msg ... timeout!` errors before "Connected";
  it works anyway.

### Consequences for the design

1. Scan with **gimbal-lead**, and steer to an **absolute chassis-IMU yaw target** per step
   instead of relative 45° moves, to remove the ~10° drift.
2. The person detector alone is not enough close up – the follow distance must keep the
   person far enough away to be seen, or the gimbal must tilt up (distance spike will tell).
3. System 2 has to merge detections from neighbouring scan stops.
