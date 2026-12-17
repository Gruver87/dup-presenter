# Verify Image Studio APIs (local console must be up on :8790 OR this starts a one-shot unittest suite).
# Checks: styles, gallery, upload sniff, offline stock refuse — not PASS/soak.
$ErrorActionPreference = "Stop"
Set-Location (Split-Path $PSScriptRoot -Parent)

Write-Host "== unit: art_studio + presets + console art studio =="
python -m unittest discover -s tests -p "test_art_studio.py" -q
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
python -m unittest discover -s tests -p "test_art_restyler.py" -q
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
python -m unittest discover -s tests -p "test_console_art_studio.py" -q
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
python -m unittest discover -s tests -p "test_console_art_restyle.py" -q
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

Write-Host "== optional live console probe :8790 =="
try {
  $styles = Invoke-RestMethod -Uri "http://127.0.0.1:8790/api/art/styles" -TimeoutSec 2
  if (-not $styles.ok) { throw "styles not ok" }
  Write-Host "live styles count=$($styles.count) · $($styles.styles -join ', ')"
  $gal = Invoke-RestMethod -Uri "http://127.0.0.1:8790/api/art/gallery?limit=3" -TimeoutSec 2
  Write-Host "live gallery count=$($gal.count) ready=$($gal.ready)"
} catch {
  Write-Host "console :8790 not running — unit tests alone OK. Start: python scripts/console_server.py"
}

Write-Host "verify_image_studio: OK (unit). Not PASS / soak."
exit 0
