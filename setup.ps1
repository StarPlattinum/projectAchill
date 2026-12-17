# One-time setup on Windows: virtual environment, packages, models, self-test.
#
#   powershell -ExecutionPolicy Bypass -File setup.ps1
#
# Needs internet. Run it before switching the laptop to the S1's own Wi-Fi.
param(
    [string]$Python = "",
    [string]$VenvDir = ".venv"
)

Set-Location $PSScriptRoot
# robomaster-sdk-modern requires Python >= 3.14 (PyPI requires_python)
$Supported = @("3.14")

function Fail($msg) {
    Write-Host "SETUP FAILED: $msg" -ForegroundColor Red
    exit 1
}

function Step($msg) {
    Write-Host ""
    Write-Host "== $msg" -ForegroundColor Cyan
}

# 1. Find Python via the py launcher ("python" is often the Microsoft Store alias)
Step "Python"
if (-not (Get-Command py -ErrorAction SilentlyContinue)) {
    Fail "The 'py' launcher was not found. Install Python 3.14 from python.org."
}
$installed = (& py -0 2>&1 | Out-String)
if ($Python) {
    if ($Supported -notcontains $Python) { Fail "Python $Python is not supported (use $($Supported -join ', '))." }
    $version = $Python
} else {
    $version = $Supported | Where-Object { $installed -match [regex]::Escape($_) } | Select-Object -First 1
}
if (-not $version -or ($installed -notmatch [regex]::Escape($version))) {
    Fail "No supported Python found (need one of $($Supported -join ', ')). Installed:`n$installed"
}
Write-Host "Using Python $version"

# 2. Virtual environment
Step "Virtual environment ($VenvDir)"
$venvPy = Join-Path $VenvDir "Scripts\python.exe"
if (Test-Path $venvPy) {
    Write-Host "Exists, reusing it."
} else {
    & py "-$version" -m venv $VenvDir
    if ($LASTEXITCODE -ne 0) { Fail "Could not create the virtual environment." }
}

# 3. Packages
Step "Packages"
& $venvPy -m pip install --disable-pip-version-check -r requirements.txt
if ($LASTEXITCODE -ne 0) { Fail "Package installation failed (see pip output above)." }

# 4. Models
Step "Models"
& $venvPy -m achill.models
if ($LASTEXITCODE -ne 0) { Fail "Model download failed. Internet connection?" }

# 5. Self-test (no hardware)
Step "Self-test"
& $venvPy -m unittest discover -s tests -t .
if ($LASTEXITCODE -ne 0) { Fail "Self-test failed." }
& $venvPy -m achill.preflight
if ($LASTEXITCODE -ne 0) { Fail "Preflight failed." }

Write-Host ""
Write-Host "Setup complete." -ForegroundColor Green
Write-Host "Try without the robot:  $venvPy -m achill --source webcam"
Write-Host "With the S1:            $venvPy -m achill --source s1"
