# BioSpatial OS — Windows environment setup.
# Pins Python 3.13 (matches scripts/setup.sh on macOS).
#
# Usage:
#     powershell -ExecutionPolicy Bypass -File scripts\setup.ps1
#     .\.venv\Scripts\Activate.ps1

$ErrorActionPreference = "Stop"
Set-Location (Split-Path $PSScriptRoot -Parent)

$py = $null
foreach ($candidate in @("py -3.13", "python3.13", "python")) {
    try {
        $ver = Invoke-Expression "$candidate --version" 2>&1 | Out-String
        if ($ver -match "Python 3\.13") {
            $py = $candidate
            break
        }
    } catch { }
}

if (-not $py) {
    Write-Error "Python 3.13 not found. Install from https://www.python.org/downloads/ or: winget install Python.Python.3.13"
    exit 1
}

Write-Host "Creating venv with $(Invoke-Expression "$py --version") ..."
if ($py -eq "py -3.13") {
    py -3.13 -m venv .venv
} else {
    & $py -m venv .venv
}

$pip = Join-Path $PWD ".venv\Scripts\python.exe"
& $pip -m pip install --upgrade pip
& $pip -m pip install -r requirements-sim.txt

Write-Host ""
Write-Host "Done. Activate with:  .\.venv\Scripts\Activate.ps1"
Write-Host "Run tests with:       pytest -q"
Write-Host "Run the demo with:    python -m biospatial_os.app.run_demo --headless --record demo.mp4"
Write-Host ""
Write-Host "Note: This MVP uses PyBullet as the Isaac Sim swap-point (see sim/)."
Write-Host "RTX GPU detected environments can later replace sim/ with Isaac Sim."
