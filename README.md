# projectAchill – Setup Guide

Control a (jailbroken) **RoboMaster S1** with Python from your own computer, using the decision model **Julia-1**.

## Requirements

- **Python 3.14**: the `robomaster-sdk-modern` package only runs on Python 3.14 or newer.
- RoboMaster S1 with **SDK mode unlocked** (jailbreak)
- A computer with Wi-Fi (Windows or macOS)

---

## 1. Install Python 3.14

**macOS** (with [Homebrew](https://brew.sh)):

```bash
brew install python@3.14
python3.14 --version
```

**Windows:**

1. Download the Python 3.14 installer from [python.org/downloads](https://www.python.org/downloads/).
2. During installation, tick **"Add python.exe to PATH"**.
3. Check in PowerShell:

```powershell
py -3.14 --version
```

---

## 2. Create a virtual environment

Run these in the project folder.

**macOS:**

```bash
python3.14 -m venv venv
source venv/bin/activate
```

**Windows (PowerShell):**

```powershell
py -3.14 -m venv venv
.\venv\Scripts\Activate.ps1
```

When the environment is active, `(venv)` appears in front of the prompt. **Run all following commands, and every script, inside this environment.**

---

## 3. Install the packages

**Download the Julia-1 model:**

```bash
python -m pip install huggingface_hub
python -c "from huggingface_hub import snapshot_download; snapshot_download('SupersonicLabs/Julia-1', local_dir='Julia-1')"
```

**Install Julia and the RoboMaster SDK:**

```bash
python -m pip install -e ./Julia-1
python -m pip install robomaster-sdk-modern opencv-python
```

---

## 4. Connect to the robot

1. Set the switch on the **Intelligent Controller** to **Direct Connection** (Phone Icon).
2. Turn on the robot and wait until it has fully booted (gimbal still, LEDs on). It should play the activation sound twice, otherwise it is **not** jailbroken.
3. Connect your computer to the **robot's Wi-Fi**. The password is on the sticker on the Intelligent Controller.
4. Check that your computer has an address on the robot's network. It must start with **`192.168.2.`**

**macOS:**

```bash
ipconfig getifaddr en0
```

**Windows:**

```powershell
ipconfig
```

(Under "Wireless LAN adapter Wi-Fi" → "IPv4 Address")

### Local network permission

- **macOS:** On the first run, macOS asks whether Terminal (or VS Code) may find devices on the local network. Confirm with **Allow**. You can change this later under *System Settings → Privacy & Security → Local Network*.
- **Windows:** If Windows Firewall asks about Python on the first run, **allow** access. The robot's Wi-Fi is often classified as a "public network", so allow it there as well.

> **Tip:** On the robot's Wi-Fi, your computer has no internet. Additionally if an Ethernet cable is connected with your device you are online and connected to the robot at the same time.

---

## 5. Run code on the robot

First activate the environment (see step 2) and change to the project folder.

**1. Test the connection (Optional).** The script checks the IP address, reachability and SDK connection, and writes everything to `robo_check.log`:

```bash
python robo_check.py
```

**2. First robot test.** The robot saves a camera image as `frame.jpg` and drives 0.5 m forward:

```bash
python hello_robo.py
```

**3. Target following with Julia.** The robot follows a blue object:

```bash
python follow.py
```

Quit  **Ctrl+C** in the terminal to cleanly seperate the connection to the robot.

> The scripts connect with `conn_type="ap"` (direct connection). To connect through a router or hotspot, the robot and computer must be on the same Wi-Fi, and the code must use `conn_type="sta"`.
