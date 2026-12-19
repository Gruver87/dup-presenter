# Checks the Intel laptop profile: Quick Sync choice, Remotion worker cap, gates.
# Run from the repo root: powershell -ExecutionPolicy Bypass -File scripts\_verify_hw_accel.ps1
$ErrorActionPreference = "Stop"
Set-Location (Split-Path -Parent $PSScriptRoot)

Write-Host "== What this machine gets ==" -ForegroundColor Cyan
python -c @"
import sys; sys.path.insert(0, 'scripts')
import hw_accel as hw
from broadcast_encode import _find_encoder_ffmpeg
ff = str(_find_encoder_ffmpeg())
print('encoder (auto):', hw.resolve_video_encoder('auto', ff))
print('discrete GPU  :', hw.has_discrete_gpu())
print('3D deck       :', hw.auto_remotion_concurrency([{'type': 'universe_inside_3d'}]))
print('2D deck       :', hw.auto_remotion_concurrency([{'type': 'title'}]))
"@
if ($LASTEXITCODE -ne 0) { throw "probe failed" }

Write-Host "== Gates ==" -ForegroundColor Cyan
python -m ruff check scripts tests --select F; if ($LASTEXITCODE -ne 0) { throw "ruff" }
npx tsc --noEmit; if ($LASTEXITCODE -ne 0) { throw "tsc" }
foreach ($p in "test_hw_accel.py", "test_console_render_hw_accel.py", "test_broadcast_encode.py", "test_render_quality.py", "test_media_qa*.py") {
    python -m unittest discover -s tests -p $p
    if ($LASTEXITCODE -ne 0) { throw "tests $p" }
}
Write-Host "OK: hw-accel profile checks passed" -ForegroundColor Green
