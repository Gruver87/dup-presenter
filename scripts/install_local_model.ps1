# Find the trained GGUF, register dup-presenter in Ollama, and demand one JSON slide.
# Fails closed if the file, Ollama, model registration, or JSON reply is missing.

$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
$ModelDir = Join-Path $Root "models"
$Modelfile = Join-Path $ModelDir "Modelfile.dup-presenter"
$TargetGguf = Join-Path $ModelDir "dup-presenter-7b.gguf"
$Downloads = Join-Path $HOME "Downloads"
$Names = @("dup-presenter-7b.gguf", "unsloth.Q4_K_M.gguf")

function Get-NonEmptyFile([string]$Path) {
    if (-not $Path) { return $null }
    if (-not (Test-Path -LiteralPath $Path)) { return $null }
    $item = Get-Item -LiteralPath $Path
    if ($item.Length -le 0) { return $null }
    return $item.FullName
}

function Find-Gguf {
    $ordered = New-Object System.Collections.Generic.List[string]
    foreach ($name in $Names) {
        $ordered.Add((Join-Path $ModelDir $name))
        $ordered.Add((Join-Path $Root $name))
        $ordered.Add((Join-Path $Root "dup_presenter_gguf\$name"))
        $ordered.Add((Join-Path $Downloads $name))
    }
    $exportDir = Join-Path $Root "dup_presenter_gguf"
    if (Test-Path -LiteralPath $exportDir) {
        Get-ChildItem -LiteralPath $exportDir -Filter *.gguf -File | ForEach-Object { $ordered.Add($_.FullName) }
    }
    if (Test-Path -LiteralPath $Downloads) {
        Get-ChildItem -LiteralPath $Downloads -Filter *.gguf -File |
            Where-Object { $Names -contains $_.Name -or $_.Name -like "*Q4_K_M*.gguf" } |
            Sort-Object LastWriteTime -Descending |
            ForEach-Object { $ordered.Add($_.FullName) }
    }
    foreach ($candidate in $ordered) {
        $found = Get-NonEmptyFile $candidate
        if ($found) { return $found }
    }
    return $null
}

if (-not (Test-Path -LiteralPath $Modelfile)) {
    Write-Error "Не найден $Modelfile"
}

$ollama = Get-Command ollama -ErrorAction SilentlyContinue
if (-not $ollama) {
    Write-Error "Ollama не найден в PATH. Установите Ollama и повторите."
}

try {
    $tags = Invoke-RestMethod -Uri "http://127.0.0.1:11434/api/tags" -TimeoutSec 5
}
catch {
    Write-Error "Локальный API Ollama http://127.0.0.1:11434 не отвечает."
}

$source = Find-Gguf
if (-not $source) {
    Write-Error "Не найден dup-presenter-7b.gguf или unsloth.Q4_K_M.gguf в models\ и в $Downloads."
}

if (-not (Test-Path -LiteralPath $ModelDir)) {
    New-Item -ItemType Directory -Path $ModelDir | Out-Null
}

$sourceFull = (Resolve-Path -LiteralPath $source).Path
$targetFull = [System.IO.Path]::GetFullPath($TargetGguf)
if ($sourceFull -ne $targetFull) {
    if (Test-Path -LiteralPath $TargetGguf) {
        Remove-Item -LiteralPath $TargetGguf -Force
    }
    Move-Item -LiteralPath $sourceFull -Destination $TargetGguf
}

if (-not (Get-NonEmptyFile $TargetGguf)) {
    Write-Error "Файл $TargetGguf отсутствует или пуст."
}

Push-Location $ModelDir
try {
    & ollama create dup-presenter -f $Modelfile
    if ($LASTEXITCODE -ne 0) {
        Write-Error "ollama create завершился с кодом $LASTEXITCODE"
    }
}
finally {
    Pop-Location
}

$payload = @{
    model = "dup-presenter"
    stream = $false
    format = "json"
    messages = @(
        @{
            role = "system"
            content = "Верни только JSON одного слайда DUP Presenter."
        },
        @{
            role = "user"
            content = "Собери один слайд с полями title, type и voice_text. Поле type должно быть hero_3d."
        }
    )
} | ConvertTo-Json -Depth 6

try {
    $reply = Invoke-RestMethod -Uri "http://127.0.0.1:11434/api/chat" -Method Post -Body $payload -ContentType "application/json; charset=utf-8" -TimeoutSec 300
}
catch {
    Write-Error "Тестовый запрос генерации слайда не выполнен: $($_.Exception.Message)"
}

$content = [string]$reply.message.content
if (-not $content.Trim()) {
    Write-Error "Ollama вернула пустой ответ."
}

try {
    $slide = $content | ConvertFrom-Json
}
catch {
    Write-Error "Ответ модели не является JSON-слайдом."
}

if (-not $slide.title -or -not $slide.voice_text) {
    Write-Error "JSON-слайд не содержит title и voice_text."
}

Write-Output ($slide | ConvertTo-Json -Compress)
