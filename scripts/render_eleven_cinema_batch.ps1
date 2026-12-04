# Re-voice three cinema masters with ElevenLabs (RU + EN). No Grok Imagine.
# Prereq (interactive, once):
#   python scripts/egress_approve.py --host api.elevenlabs.io --ttl-min 60 --uses 500
#   type exactly: APPROVE api.elevenlabs.io
# Env: ELEVENLABS_API_KEY; optional DUP_ELEVENLABS_MODEL=eleven_multilingual_v2
param(
    [switch]$Hq,
    [switch]$SkipShadowRing
)

$ErrorActionPreference = "Stop"
Set-Location (Split-Path $PSScriptRoot -Parent)
$env:PYTHONIOENCODING = "utf-8"
if (-not $env:DUP_ELEVENLABS_MODEL) { $env:DUP_ELEVENLABS_MODEL = "eleven_multilingual_v2" }

$decks = @(
    "decks/dup-labs-nine-lenses-eleven-ru.json",
    "decks/dup-labs-nine-lenses-eleven-en.json",
    "decks/dup-silicon-skeleton-cinema-eleven-ru.json",
    "decks/dup-silicon-skeleton-cinema-eleven-en.json"
)
if (-not $SkipShadowRing) {
    $decks += @(
        "decks/dup-labs-shadow-ring-eleven-ru.json",
        "decks/dup-labs-shadow-ring-eleven-en.json"
    )
}

foreach ($d in $decks) {
    if (-not (Test-Path $d)) { throw "missing deck $d" }
    $args = @("scripts/build_deck.py", $d, "--render", "--overwrite")
    if ($Hq) { $args += "--hq" }
    Write-Host "`n==== $d ====" -ForegroundColor Cyan
    & python @args
    if ($LASTEXITCODE -ne 0) { throw "build failed: $d" }
}
Write-Host "`nAll ElevenLabs cinema voices done." -ForegroundColor Green
