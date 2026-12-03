# DUP Presenter — one-click first-run (Windows).
# Installs Node + Python deps, smokes deck_doctor on the demo deck, prints next steps.
# Fail-closed: non-zero exit on missing toolchain or doctor errors.
#
# Usage (from repo root):
#   .\scripts\first_run.ps1
#   .\scripts\first_run.ps1 -SkipNpm
#   .\scripts\first_run.ps1 -WithTts
#   .\scripts\first_run.ps1 -OfflineDemo   # Privacy Lock render, no cloud keys
#   .\scripts\docker_console.ps1          # alternate: Docker → http://127.0.0.1:8787

[CmdletBinding()]
param(
    [switch]$SkipNpm,
    [switch]$WithTts,
    [switch]$OpenConsole,
    [switch]$OfflineDemo
)

$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
Set-Location $Root

function Write-Step([string]$msg) {
    Write-Host ""
    Write-Host "==> $msg" -ForegroundColor Cyan
}

function Fail([string]$msg) {
    Write-Host ""
    Write-Host "[first_run] FAIL: $msg" -ForegroundColor Red
    Write-Host "See docs/GETTING_STARTED.md and docs/TROUBLESHOOTING.md" -ForegroundColor Yellow
    exit 1
}

Write-Host "DUP Presenter first_run (repo: $Root)" -ForegroundColor Green

# --- prerequisites ---
Write-Step "Checking Node.js and Python"
try {
    $nodeV = & node -v 2>$null
} catch {
    Fail "Node.js not found. Install Node 22 LTS, then re-run."
}
if (-not $nodeV) { Fail "Node.js not found. Install Node 22 LTS, then re-run." }

try {
    $pyV = & python --version 2>$null
} catch {
    Fail "Python not found on PATH. Install Python 3.12+, then re-run."
}
if (-not $pyV) { Fail "Python not found on PATH. Install Python 3.12+, then re-run." }
Write-Host "  node $nodeV | $pyV"

# --- npm ---
if (-not $SkipNpm) {
    Write-Step "npm ci (Remotion toolchain)"
    if (-not (Test-Path (Join-Path $Root "package.json"))) {
        Fail "package.json missing — run from a git checkout of dup-presenter."
    }
    & npm ci
    if ($LASTEXITCODE -ne 0) { Fail "npm ci failed (exit $LASTEXITCODE)." }
} else {
    Write-Host "Skipping npm ci (-SkipNpm)."
}

# --- pip ---
Write-Step "pip install -r requirements.txt"
& python -m pip install -r requirements.txt
if ($LASTEXITCODE -ne 0) { Fail "pip install requirements.txt failed." }

if ($WithTts) {
    Write-Step "Optional TTS extras (requirements-tts.txt)"
    $ttsReq = Join-Path $Root "requirements-tts.txt"
    if (Test-Path $ttsReq) {
        & python -m pip install -r $ttsReq
        if ($LASTEXITCODE -ne 0) { Fail "pip install requirements-tts.txt failed." }
    } else {
        Write-Host "  requirements-tts.txt not found — skipping TTS extras." -ForegroundColor Yellow
    }
} else {
    Write-Host "TTS extras skipped (pass -WithTts for Edge/Kokoro/Silero pins)."
}

# --- smoke: deck_doctor on demo ---
Write-Step "Smoke: deck_doctor on decks/studio-universal-demo-v2.json"
$demo = Join-Path $Root "decks\studio-universal-demo-v2.json"
if (-not (Test-Path $demo)) {
    Fail "Demo deck missing: decks/studio-universal-demo-v2.json"
}

$smoke = @'
import json, sys
from pathlib import Path
sys.path.insert(0, str(Path("scripts").resolve()))
from deck_doctor import load_and_diagnose
report = load_and_diagnose("decks/studio-universal-demo-v2.json")
print(json.dumps({"ok": report.get("ok"), "errors": report.get("errors", []), "warnings": report.get("warnings", [])[:5]}, ensure_ascii=False))
sys.exit(0 if report.get("ok") else 1)
'@

& python -c $smoke
if ($LASTEXITCODE -ne 0) {
    Fail "deck_doctor reported errors on studio-universal-demo-v2. Fix deck or see TROUBLESHOOTING."
}
Write-Host "  deck_doctor: ok"

# --- optional offline demo MP4 (no cloud keys / no egress) ---
if ($OfflineDemo) {
    Write-Step "Offline demo render (Privacy Lock: --offline-only, no cloud keys)"
    Write-Host "  This may take several minutes (Remotion + offline TTS fallback)..." -ForegroundColor Yellow
    & python scripts/build_deck.py decks/studio-universal-demo-v2.json --offline-only --render
    if ($LASTEXITCODE -ne 0) {
        Fail "offline demo render failed (exit $LASTEXITCODE). See docs/TROUBLESHOOTING.md"
    }
    $mp4 = Join-Path $Root "out\studio-universal-demo-v2.mp4"
    if (-not (Test-Path $mp4)) {
        Fail "offline demo finished but out/studio-universal-demo-v2.mp4 missing"
    }
    Write-Host "  offline demo OK → $mp4" -ForegroundColor Green
}

# --- next steps ---
Write-Host ""
Write-Host "First run OK." -ForegroundColor Green
Write-Host ""
Write-Host "Happy path (pick one):" -ForegroundColor Cyan
Write-Host "  1) Console:       python scripts/console_server.py --open"
Write-Host "  2) Offline MP4:   .\scripts\first_run.ps1 -SkipNpm -OfflineDemo"
Write-Host "  3) Docker UI:     .\scripts\docker_console.ps1   → pull ghcr …:full → http://127.0.0.1:8787"
Write-Host "  4) Docs:          docs/GETTING_STARTED.md  |  docs/ONE_CLICK.md"
if (-not $OfflineDemo) {
    Write-Host ""
    Write-Host "  Tip: -OfflineDemo renders demo without cloud keys (Privacy Lock)." -ForegroundColor Yellow
}
Write-Host ""

if ($OpenConsole) {
    Write-Step "Opening local console"
    & python scripts/console_server.py --open
}
