# DUP Presenter — one-command Docker console (Windows).
# Builds the `console` Compose profile and opens http://127.0.0.1:8787
# Fail-closed: requires Docker; does not invent keys or disable egress.
#
# Usage (from repo root):
#   .\scripts\docker_console.ps1
#   .\scripts\docker_console.ps1 -Detach
#   .\scripts\docker_console.ps1 -NoOpen

[CmdletBinding()]
param(
    [switch]$Detach,
    [switch]$NoOpen,
    [switch]$SkipBuild
)

$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
Set-Location $Root

function Fail([string]$msg) {
    Write-Host "[docker_console] FAIL: $msg" -ForegroundColor Red
    Write-Host "See docs/ONE_CLICK.md" -ForegroundColor Yellow
    exit 1
}

try {
    & docker version *> $null
} catch {
    Fail "Docker not found / not running. Install Docker Desktop, then re-run."
}
if ($LASTEXITCODE -ne 0) { Fail "Docker not found / not running. Install Docker Desktop, then re-run." }

$composeArgs = @("compose", "--profile", "console")
if (-not $SkipBuild) { $composeArgs += "up"; $composeArgs += "--build" } else { $composeArgs += "up" }
if ($Detach) { $composeArgs += "-d" }

Write-Host "DUP Presenter docker console → http://127.0.0.1:8787" -ForegroundColor Green
Write-Host ("  docker " + ($composeArgs -join " ")) -ForegroundColor Cyan

if (-not $NoOpen) {
    Start-Job -ScriptBlock {
        Start-Sleep -Seconds 8
        Start-Process "http://127.0.0.1:8787"
    } | Out-Null
}

& docker @composeArgs
if ($LASTEXITCODE -ne 0) { Fail "docker compose failed (exit $LASTEXITCODE)." }
