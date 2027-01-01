# One-click environment diagnosis for DUP Presenter on Windows.
# Exit 1 when a required node is MISSING. Does not mark the studio ready.
#
#   powershell -NoProfile -File scripts/doctor_env.ps1
#   powershell -NoProfile -File scripts/doctor_env.ps1 -Quick

[CmdletBinding()]
param(
    [switch]$Quick,
    [switch]$Json
)

$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
Set-Location $Root

$python = $null
if (Test-Path -LiteralPath (Join-Path $Root ".venv\Scripts\python.exe")) {
    $python = Join-Path $Root ".venv\Scripts\python.exe"
} elseif (Get-Command python -ErrorAction SilentlyContinue) {
    $python = "python"
} elseif (Get-Command py -ErrorAction SilentlyContinue) {
    $python = "py"
}

if (-not $python) {
    Write-Host "[MISSING] Python: установите Python 3.11+ и повторите scripts/doctor_env.ps1"
    exit 1
}

$argsList = @("scripts\env_doctor.py")
if ($Quick) { $argsList += "--quick" }
if ($Json) { $argsList += "--json" }

if ($python -eq "py") {
    & py -3 @argsList
} else {
    & $python @argsList
}
exit $LASTEXITCODE
