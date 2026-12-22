# Optional: install Remotion first-party Agent Skills next to our skills/dup-presenter.
# Does NOT replace Presenter MCP. Refuse if Node/npx missing.
$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
Set-Location $Root

$npx = Get-Command npx -ErrorAction SilentlyContinue
if (-not $npx) {
    Write-Error "npx not found. Install Node.js (Remotion toolchain) before remotion skills add."
    exit 1
}

$localRemotion = Join-Path $Root "node_modules\.bin\remotion.cmd"
if (Test-Path $localRemotion) {
    Write-Host "[remotion-skills] running: $localRemotion skills add"
    & $localRemotion skills add
} else {
    Write-Host "[remotion-skills] local remotion missing; running: npx remotion skills add"
    npx --yes remotion skills add
}
if ($LASTEXITCODE -ne 0) {
    Write-Error "remotion skills add failed with exit $LASTEXITCODE"
    exit $LASTEXITCODE
}
Write-Host "[remotion-skills] OK — see docs/REMOTION_AGENT_SKILLS.md"
exit 0
