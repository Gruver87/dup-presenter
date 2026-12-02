# Local gate for Cinema Oneshot (no network required for unit path).
# Run from repo root:
#   .\scripts\verify_cinema_oneshot.ps1
# Optional live (needs keys + egress APPROVE):
#   .\scripts\verify_cinema_oneshot.ps1 -Live

param(
    [switch]$Live
)

$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot\..

Write-Host "== ruff F ==" -ForegroundColor Cyan
python -m ruff check scripts/cinema_oneshot.py scripts/cinema_clip_edit.py scripts/cinema_router.py scripts/blender_fpv_scene.py scripts/console_post_routes.py scripts/mcp_server.py tests/test_cinema_oneshot.py tests/test_cinema_clip_edit.py tests/test_blender_fpv_scene.py --select F
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

Write-Host "== unittest cinema_oneshot + clip_edit + blender_fpv ==" -ForegroundColor Cyan
python -m unittest discover -s tests -p "test_cinema_oneshot.py" -v
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
python -m unittest discover -s tests -p "test_cinema_clip_edit.py" -v
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
python -m unittest discover -s tests -p "test_blender_fpv_scene.py" -v
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

Write-Host "VERIFY OK: cinema-oneshot unit gate" -ForegroundColor Green
Write-Host "Live bake (optional):"
Write-Host '  python scripts/cinema_oneshot.py --topic "mountain lake cabin meteor wave destroys house" --slug cinema-oneshot-live --duration 20 --tier previs --budget 200'
Write-Host '  python scripts/cinema_oneshot.py --topic "..." --slug cinema-long --mode long_take --provider luma --duration 20 --budget 400'
Write-Host "  # FLF preferred when FAL_KEY/KLING_API_KEY/... set; else Runway chain_first_frame; --budget mandatory"

if ($Live) {
    Write-Host "== Live oneshot (previs, no render) ==" -ForegroundColor Cyan
    python scripts/cinema_oneshot.py --topic "mountain lake cabin meteor wave destroys house" --slug cinema-oneshot-live --duration 20 --tier previs --budget 200
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
}
