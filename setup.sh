#!/usr/bin/env bash
# One-time setup on macOS (Apple Silicon): virtual environment, packages, models, self-test.
#
#   bash setup.sh
#
# Needs internet. Run it before switching the Mac to the S1's own Wi-Fi.
set -euo pipefail
cd "$(dirname "$0")"

VENV_DIR=".venv"

fail() { echo "SETUP FAILED: $*" >&2; exit 1; }
step() { echo; echo "== $*"; }

# 1. Platform: onnxruntime only ships macOS builds for Apple Silicon (arm64)
step "Platform"
[ "$(uname -s)" = "Darwin" ] || fail "This script is for macOS. On Windows use setup.ps1."
[ "$(uname -m)" = "arm64" ] || fail "Intel Macs are not supported (onnxruntime has no Intel macOS build for Python 3.14). Apple Silicon (M1 or newer) is required."
echo "macOS $(sw_vers -productVersion), $(uname -m)"

# 2. Python 3.14 (required by robomaster-sdk-modern)
step "Python"
PY=""
for candidate in python3.14 /Library/Frameworks/Python.framework/Versions/3.14/bin/python3.14 /opt/homebrew/bin/python3.14; do
    if command -v "$candidate" >/dev/null 2>&1; then PY="$(command -v "$candidate")"; break; fi
done
[ -n "$PY" ] || fail "Python 3.14 not found. Install it from python.org or with: brew install python@3.14"
echo "Using $PY ($("$PY" --version))"

# 3. Virtual environment
step "Virtual environment ($VENV_DIR)"
if [ -x "$VENV_DIR/bin/python" ]; then
    echo "Exists, reusing it."
else
    "$PY" -m venv "$VENV_DIR" || fail "Could not create the virtual environment."
fi
VPY="$VENV_DIR/bin/python"

# 4. Packages
step "Packages"
"$VPY" -m pip install --disable-pip-version-check -r requirements.txt \
    || fail "Package installation failed (see pip output above)."

# 5. Models
step "Models"
"$VPY" -m achill.models || fail "Model download failed. Internet connection?"

# 6. Self-test (no hardware)
step "Self-test"
"$VPY" -m unittest discover -s tests -t . || fail "Self-test failed."
"$VPY" -m achill.preflight || fail "Preflight failed."

echo
echo "Setup complete."
echo "Try without the robot:  $VPY -m achill --source webcam"
echo "With the S1:            $VPY -m achill --source s1"
