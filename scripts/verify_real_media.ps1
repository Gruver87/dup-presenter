# Local gate for Smart Real-Media (no network required for unit path).
# Run from repo root:
#   .\scripts\verify_real_media.ps1

$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot\..

Write-Host "== ruff F ==" -ForegroundColor Cyan
python -m ruff check scripts/real_media_sourcing.py scripts/build_deck.py scripts/make_project_deck.py scripts/render_quality.py scripts/console_post_routes.py tests/test_real_media_sourcing.py --select F
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

Write-Host "== unittest real_media ==" -ForegroundColor Cyan
python -m unittest discover -s tests -p "test_real_media_sourcing.py" -v
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

Write-Host "== unittest render_quality (render.real_media key) ==" -ForegroundColor Cyan
python -m unittest discover -s tests -p "test_render_quality.py" -v
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

Write-Host "VERIFY OK: real-media unit gate" -ForegroundColor Green
Write-Host "Live network bake (optional, needs keys + egress APPROVE):"
Write-Host "  python scripts/real_media_sourcing.py --deck decks/<slug>.json --source pexels --write"
