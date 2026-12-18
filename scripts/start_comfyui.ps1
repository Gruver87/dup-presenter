# Start local ComfyUI for DUP Presenter Image Studio (loopback :8188).
# Not PASS. Requires a ComfyUI install with a checkpoint.
#
# Usage:
#   .\scripts\start_comfyui.ps1
#   .\scripts\start_comfyui.ps1 -ComfyRoot "D:\ComfyUI"
# Then in Studio header wait until ComfyUI: ON, or:
#   python -c "import sys; sys.path.insert(0,'scripts'); from comfyui_adapter import probe_comfyui; print(probe_comfyui())"

param(
  [string]$ComfyRoot = $env:COMFYUI_ROOT,
  [string]$Listen = "127.0.0.1",
  [int]$Port = 8188
)

$ErrorActionPreference = "Stop"

function Find-ComfyRoot {
  param([string]$Hint)
  $candidates = @()
  if ($Hint) { $candidates += $Hint }
  if ($env:COMFYUI_ROOT) { $candidates += $env:COMFYUI_ROOT }
  $candidates += @(
    "D:\ComfyUI",
    "C:\ComfyUI",
    "$env:USERPROFILE\ComfyUI",
    "$env:USERPROFILE\Documents\ComfyUI",
    "D:\AI\ComfyUI"
  )
  foreach ($c in $candidates) {
    if (-not $c) { continue }
    $main = Join-Path $c "main.py"
    if (Test-Path -LiteralPath $main) { return (Resolve-Path $c).Path }
  }
  return $null
}

$root = Find-ComfyRoot -Hint $ComfyRoot
if (-not $root) {
  Write-Host "ComfyUI not found. Install from https://github.com/comfyanonymous/ComfyUI" -ForegroundColor Yellow
  Write-Host "Then set COMFYUI_ROOT or pass -ComfyRoot, put a checkpoint under models/checkpoints/, and re-run." -ForegroundColor Yellow
  Write-Host "Honesty: without ComfyUI, Image Studio uses Pollinations/Fal cloud edit — not local GPU." -ForegroundColor DarkGray
  exit 2
}

Write-Host "Starting ComfyUI from $root on http://${Listen}:$Port ..." -ForegroundColor Cyan
Set-Location -LiteralPath $root
# Prefer venv python if present
$py = Join-Path $root "venv\Scripts\python.exe"
if (-not (Test-Path -LiteralPath $py)) { $py = "python" }

& $py main.py --listen $Listen --port $Port
exit $LASTEXITCODE
