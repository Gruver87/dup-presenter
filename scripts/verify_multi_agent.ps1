# Local gate for Multi-Agent Consensus (unit tests; no network).
# Run from repo root:
#   .\scripts\verify_multi_agent.ps1

$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot\..

Write-Host "== ruff F (scripts tests) ==" -ForegroundColor Cyan
python -m ruff check scripts tests --select F
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

Write-Host "== unittest multi_agent ==" -ForegroundColor Cyan
python -m unittest discover -s tests -p "test_multi_agent.py" -v
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

Write-Host "== unittest idea_engine ==" -ForegroundColor Cyan
python -m unittest discover -s tests -p "test_idea_engine.py" -v
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

Write-Host "== unittest render_quality ==" -ForegroundColor Cyan
python -m unittest discover -s tests -p "test_render_quality.py" -v
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

Write-Host "== unittest real_media ==" -ForegroundColor Cyan
python -m unittest discover -s tests -p "test_real_media_sourcing.py" -v
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

Write-Host "VERIFY OK: multi-agent unit gate" -ForegroundColor Green