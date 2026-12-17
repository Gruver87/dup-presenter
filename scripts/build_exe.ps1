# Build standalone dup-presenter.exe (PyInstaller) — NO Chromium/Node inside.
# Uses an isolated venv so site-packages torch/tensorflow/django are NOT bundled.
# Pattern: dup-agent-roomba / dup-chronoforge scripts/build_exe.ps1
[CmdletBinding()]
param(
    [switch]$Clean
)

$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent (Split-Path -Parent $MyInvocation.MyCommand.Path)
Set-Location $Root

Write-Host "Building dup-presenter.exe (isolated venv — no Chromium/Node/torch bundle)…" -ForegroundColor Cyan

$py = Get-Command python -ErrorAction SilentlyContinue
if (-not $py) { throw "python not on PATH — install Python 3.12+" }

$venv = Join-Path $Root "build\pyi-venv"
$venvPy = Join-Path $venv "Scripts\python.exe"
$dist = Join-Path $Root "dist"
$work = Join-Path $Root "build\pyi"

if ($Clean) {
    Remove-Item -Recurse -Force $dist, $work, $venv -ErrorAction SilentlyContinue
}
New-Item -ItemType Directory -Force -Path $dist | Out-Null
New-Item -ItemType Directory -Force -Path $work | Out-Null

if (-not (Test-Path $venvPy)) {
    Write-Host "Creating build venv: $venv" -ForegroundColor DarkCyan
    python -m venv $venv
    if ($LASTEXITCODE -ne 0) { throw "venv create failed" }
}

& $venvPy -m pip install --upgrade pip
if ($LASTEXITCODE -ne 0) { throw "pip upgrade failed" }

# Runtime deps from pyproject (+ pyinstaller). No torch/playwright/tensorflow.
& $venvPy -m pip install `
    "numpy>=2.2.0" "scipy>=1.14.0" "httpx>=0.28.0" "pillow>=11.0.0" `
    "imageio-ffmpeg>=0.6.0" "jsonschema>=4.26.0" "pyinstaller>=6.0"
if ($LASTEXITCODE -ne 0) { throw "pip install build deps failed" }

# Install package metadata only (version) without pulling optional extras
& $venvPy -m pip install -e . --no-deps
if ($LASTEXITCODE -ne 0) { throw "pip install -e . --no-deps failed" }

$entry = Join-Path $Root "scripts\portable_launcher.py"
$sep = ";"

function Add-Data([string]$srcRel, [string]$destRel) {
    $src = Join-Path $Root $srcRel
    if (-not (Test-Path $src)) {
        Write-Host "  skip missing data: $srcRel" -ForegroundColor DarkYellow
        return @()
    }
    return @("--add-data", "$src$sep$destRel")
}

$dataArgs = @()
$dataArgs += Add-Data "scripts" "scripts"
$dataArgs += Add-Data "schemas" "schemas"
$dataArgs += Add-Data "config" "config"
$dataArgs += Add-Data "skills" "skills"
$dataArgs += Add-Data "docs\DECK_SCHEMA.md" "docs"

$demoStage = Join-Path $work "demo-decks"
Remove-Item -Recurse -Force $demoStage -ErrorAction SilentlyContinue
New-Item -ItemType Directory -Force -Path $demoStage | Out-Null
foreach ($d in @("studio-universal-demo-v2.json", "windows-quickstart.json")) {
    $p = Join-Path $Root "decks\$d"
    if (Test-Path $p) { Copy-Item $p (Join-Path $demoStage $d) }
}
$dataArgs += @("--add-data", "$demoStage${sep}decks")

$excludes = @(
    "torch", "torchvision", "torchaudio", "tensorflow", "keras",
    "cv2", "django", "flask", "pandas", "matplotlib", "IPython",
    "notebook", "playwright", "transformers", "onnxruntime",
    "pygame", "numba", "sklearn", "skimage", "jax", "jaxlib"
)
$excludeArgs = @()
foreach ($m in $excludes) {
    $excludeArgs += @("--exclude-module", $m)
}

# Clear polluted PYTHONPATH from multi-repo Cursor env
$env:PYTHONPATH = ""
$env:PYTHONNOUSERSITE = "1"

$pyiArgs = @(
    "--noconfirm",
    "--clean",
    "--onefile",
    "--name", "dup-presenter",
    "--console",
    "--paths", (Join-Path $Root "scripts"),
    "--hidden-import", "dup_presenter",
    "--collect-submodules", "dup_presenter",
    "--distpath", $dist,
    "--workpath", $work,
    "--specpath", (Join-Path $Root "build")
) + $excludeArgs + $dataArgs + @($entry)

Write-Host "PyInstaller (venv): onefile + scripts/schemas/config — excludes torch/tf/cv2" -ForegroundColor DarkCyan
& $venvPy -m PyInstaller @pyiArgs
if ($LASTEXITCODE -ne 0) { throw "PyInstaller failed" }

$exe = Join-Path $dist "dup-presenter.exe"
if (-not (Test-Path $exe)) { throw "Missing $exe" }

$size = (Get-Item $exe).Length
Write-Host ""
Write-Host "OK: $exe ($([math]::Round($size/1MB,1)) MB)" -ForegroundColor Green
Write-Host "Unsigned PyInstaller binary — SmartScreen may warn. Verify SHA256 after zip. Not PASS." -ForegroundColor Yellow
Write-Host "Smoke: .\dist\dup-presenter.exe --help ; .\dist\dup-presenter.exe doctor ; .\dist\dup-presenter.exe mcp --selftest" -ForegroundColor Cyan
Write-Host "Next: .\scripts\build_zip.ps1" -ForegroundColor Cyan
exit 0
