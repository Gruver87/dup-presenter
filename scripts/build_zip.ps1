# Portable zip: dup-presenter.exe + Start bat + demo deck + PORTABLE_README + SHA256SUMS
# Pattern: dup-chronoforge scripts/build_zip.ps1
[CmdletBinding()]
param(
    [string]$Version = ""
)

$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent (Split-Path -Parent $MyInvocation.MyCommand.Path)
Set-Location $Root

if (-not $Version) {
    $Version = (python -c "from dup_presenter import __version__; print(__version__)").Trim()
}

$exe = Join-Path $Root "dist\dup-presenter.exe"
if (-not (Test-Path $exe)) { throw "Missing $exe — run .\scripts\build_exe.ps1 first" }

$stage = Join-Path $Root "dist\portable-stage"
$zipName = "dup-presenter-$Version-win-portable.zip"
$zipPath = Join-Path $Root "dist\$zipName"
Remove-Item -Recurse -Force $stage -ErrorAction SilentlyContinue
New-Item -ItemType Directory -Force -Path $stage | Out-Null
New-Item -ItemType Directory -Force -Path (Join-Path $stage "decks") | Out-Null

Copy-Item $exe (Join-Path $stage "dup-presenter.exe")
if (Test-Path (Join-Path $Root "LICENSE")) {
    Copy-Item (Join-Path $Root "LICENSE") (Join-Path $stage "LICENSE")
}
foreach ($d in @("studio-universal-demo-v2.json", "windows-quickstart.json")) {
    $p = Join-Path $Root "decks\$d"
    if (Test-Path $p) { Copy-Item $p (Join-Path $stage "decks\$d") }
}

@"
@echo off
cd /d "%~dp0"
if not exist "dup-presenter.exe" (
  echo dup-presenter.exe not found next to this .bat
  exit /b 2
)
echo Starting DUP Presenter Console (http://127.0.0.1:8790) …
"dup-presenter.exe" console --open --port 8790
exit /b %ERRORLEVEL%
"@ | Set-Content -Path (Join-Path $stage "Start-Presenter-Console.bat") -Encoding ASCII

@"
@echo off
cd /d "%~dp0"
"dup-presenter.exe" doctor
echo.
"dup-presenter.exe" mcp --selftest
pause
"@ | Set-Content -Path (Join-Path $stage "Start-Presenter-Doctor.bat") -Encoding ASCII

@"
DUP Presenter — Windows portable
================================
Version: $Version

What this ZIP is
----------------
- dup-presenter.exe — lightweight PyInstaller launcher (Python orchestrator +
  local web console + CLI). It does NOT embed Chromium or Node.js.
- Start-Presenter-Console.bat — opens http://127.0.0.1:8790
- decks/windows-quickstart.json — offline-friendly demo (music off)
- decks/studio-universal-demo-v2.json — cinema flagship (may need assets/music)

First run
---------
1. Unzip to a writable folder.
2. Double-click Start-Presenter-Console.bat
   or: dup-presenter.exe
3. Host check: dup-presenter.exe doctor

Quick CLI cycle (verified flags)
--------------------------------
dup-presenter.exe draft "SaaS launch in 90 seconds" --lang en --mode template --write --overwrite
dup-presenter.exe doctor decks\<slug>.json
dup-presenter.exe build decks\<slug>.json --preview-stills --offline-only
dup-presenter.exe build decks\<slug>.json --render --draft --offline-only
dup-presenter.exe build decks\<slug>.json --render --offline-only --overwrite

Remotion / 1080p master needs host Node 22 + ``npm ci`` in a git checkout
(or Docker ``ghcr.io/gruver87/dup-presenter:full``). The .exe alone is enough
for console, draft_from_prompt, deck_doctor, MCP selftest.

Windows SmartScreen
-------------------
This .exe is NOT Authenticode-signed. Windows may show
«Windows protected your PC» → More info → Run anyway.
Verify SHA256SUMS before first run. Do not disable SmartScreen as a habit.

Honesty: ready=false always. Matching hashes ≠ PASS / soak / audited.
Docs: https://github.com/Gruver87/dup-presenter/blob/main/docs/ONE_CLICK.md
"@ | Set-Content -Path (Join-Path $stage "PORTABLE_README.txt") -Encoding UTF8

# SHA256SUMS
$sums = Join-Path $stage "SHA256SUMS"
$lines = @()
Get-ChildItem $stage -Recurse -File | Where-Object { $_.Name -ne "SHA256SUMS" } | Sort-Object FullName | ForEach-Object {
    $h = (Get-FileHash $_.FullName -Algorithm SHA256).Hash.ToLower()
    $rel = $_.FullName.Substring($stage.Length).TrimStart("\").Replace("\", "/")
    $lines += "$h  $rel"
}
$lines -join "`n" | Set-Content -Path $sums -Encoding ASCII

if (Test-Path $zipPath) { Remove-Item -Force $zipPath }
Compress-Archive -Path (Join-Path $stage "*") -DestinationPath $zipPath -Force

$exeMb = [math]::Round((Get-Item $exe).Length / 1MB, 1)
$zipMb = [math]::Round((Get-Item $zipPath).Length / 1MB, 1)
Write-Host ""
Write-Host "OK: $zipPath ($zipMb MB)  exe=$exeMb MB  version=$Version" -ForegroundColor Green
Write-Host "Unsigned portable — verify SHA256SUMS. Not PASS." -ForegroundColor Yellow
exit 0
