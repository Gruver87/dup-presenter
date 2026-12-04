# Rebuild cinema masters from plates already on disk ($0 — no Grok Imagine / fal / Runway).
# Requires: public/cinema/nine_lenses/*_16x9.mp4 and/or silicon_skeleton/*_16x9.mp4
param(
    [ValidateSet("nine-lenses", "silicon-skeleton", "both")]
    [string]$Target = "both",
    [switch]$Hq,
    [switch]$SkipMissing
)

$ErrorActionPreference = "Stop"
Set-Location (Split-Path $PSScriptRoot -Parent)

function Test-Plates([string]$Glob) {
    $n = @(Get-ChildItem -Path $Glob -ErrorAction SilentlyContinue).Count
    return $n
}

function Build-Deck([string]$DeckRel) {
    $args = @("scripts/build_deck.py", $DeckRel, "--offline-only", "--render", "--overwrite")
    if ($Hq) { $args += "--hq" }
    Write-Host ">> python $($args -join ' ')"
    & python @args
    if ($LASTEXITCODE -ne 0) { throw "build_deck failed: $DeckRel" }
}

$hqNote = if ($Hq) { "HQ" } else { "standard" }
Write-Host "rebuild_cinema_disk_masters ($Target, $hqNote) — Imagine NOT invoked"

if ($Target -eq "nine-lenses" -or $Target -eq "both") {
    $n = Test-Plates "public/cinema/nine_lenses/*_16x9.mp4"
    if ($n -lt 1) {
        if ($SkipMissing) { Write-Warning "skip nine-lenses: no plates" }
        else { throw "missing public/cinema/nine_lenses/*_16x9.mp4 — copy plates or ask operator for Imagine" }
    } else {
        Build-Deck "decks/dup-labs-nine-lenses.json"
    }
}

if ($Target -eq "silicon-skeleton" -or $Target -eq "both") {
    $n = Test-Plates "public/cinema/silicon_skeleton/*_16x9.mp4"
    if ($n -lt 1) {
        if ($SkipMissing) { Write-Warning "skip silicon-skeleton: no plates" }
        else { throw "missing public/cinema/silicon_skeleton/*_16x9.mp4 — copy plates or ask operator for Imagine" }
    } else {
        Build-Deck "decks/dup-silicon-skeleton-cinema.json"
    }
}

Write-Host "done"
