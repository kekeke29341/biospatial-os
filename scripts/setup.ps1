# BioSpatial OS — Windows CPU environment setup.
# Uses Python 3.12. Native Windows Python may lack a PyBullet wheel; for the
# full simulation stack use WSL/Linux (scripts/setup.sh) or build with MSVC.
#
# Usage:
#     powershell -ExecutionPolicy Bypass -File scripts\setup.ps1
#     .\.venv\Scripts\Activate.ps1

$ErrorActionPreference = "Stop"
Set-Location (Split-Path $PSScriptRoot -Parent)

$py = $null
foreach ($candidate in @("py -3.12", "python3.12", "python")) {
    try {
        $ver = Invoke-Expression "$candidate --version" 2>&1 | Out-String
        if ($ver -match "Python 3\.12") {
            $py = $candidate
            break
        }
    } catch { }
}

if (-not $py) {
    Write-Error "Python 3.12 not found. Install from https://www.python.org/downloads/ or: winget install Python.Python.3.12"
    exit 1
}

Write-Host "Creating venv with $(Invoke-Expression "$py --version") ..."
if ($py -eq "py -3.12") {
    py -3.12 -m venv .venv
} else {
    & $py -m venv .venv
}

$pip = Join-Path $PWD ".venv\Scripts\python.exe"
& $pip -m pip install --upgrade pip
& $pip -m pip install -r requirements.txt

Write-Host ""
Write-Host "Done. Activate with:  .\.venv\Scripts\Activate.ps1"
Write-Host "Run tests with:       pytest -q"
Write-Host "PyBullet demo/tests: install requirements-sim.txt under WSL/Linux, or build PyBullet with MSVC."
Write-Host ""
Write-Host "Note: This MVP uses PyBullet as the Isaac Sim swap-point (see sim/)."
Write-Host "RTX GPU detected environments can later replace sim/ with Isaac Sim."
