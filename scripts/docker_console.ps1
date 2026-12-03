# DUP Presenter — one-command Docker console (Windows).
# Default: pull ghcr.io/gruver87/dup-presenter:full then start console on :8787.
# Fail-closed: requires Docker; does not invent keys or disable egress.
#
# Usage (from repo root):
#   .\scripts\docker_console.ps1              # pull + up (no local rebuild)
#   .\scripts\docker_console.ps1 -Build       # local Dockerfile rebuild
#   .\scripts\docker_console.ps1 -SkipPull    # use local/cached image only
#   .\scripts\docker_console.ps1 -Detach
#   .\scripts\docker_console.ps1 -NoOpen

[CmdletBinding()]
param(
    [switch]$Detach,
    [switch]$NoOpen,
    [switch]$Build,
    [switch]$SkipPull,
    # Compat with v0.1.39 docs: -SkipBuild means "do not rebuild" (default path).
    [switch]$SkipBuild
)

$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
Set-Location $Root

$GhcrFull = "ghcr.io/gruver87/dup-presenter:full"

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

$doBuild = [bool]$Build -and -not $SkipBuild
$doPull = -not $SkipPull -and -not $doBuild

if ($doPull) {
    Write-Host "Pulling $GhcrFull ..." -ForegroundColor Cyan
    & docker pull $GhcrFull
    if ($LASTEXITCODE -ne 0) {
        Write-Host "GHCR pull failed — falling back to local --build (first time may take long)." -ForegroundColor Yellow
        $doBuild = $true
    }
}

$composeArgs = @("compose", "--profile", "console", "up")
if ($doBuild) { $composeArgs += "--build" }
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
