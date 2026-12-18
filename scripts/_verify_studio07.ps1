# Проверка вкладки 07 (монтажная студия): тесты A–G, кэш, GPU-воркер, рецепты, MCP studio_*, печать ProofPack + живой сервер.
# Запуск из корня dup-presenter:  powershell -ExecutionPolicy Bypass -File scripts\_verify_studio07.ps1
$ErrorActionPreference = "Continue"
Set-Location (Split-Path $PSScriptRoot -Parent)
$bad = 0
function Step($name, [scriptblock]$cmd) {
    Write-Host "`n=== $name ===" -ForegroundColor Cyan
    & $cmd
    if ($LASTEXITCODE -ne 0) { Write-Host "ПРОВАЛ: $name" -ForegroundColor Red; $script:bad++ } else { Write-Host "ok: $name" -ForegroundColor Green }
}

Step "Тесты студии (очередь, теги/версии, LUT/микшер, ретушь, 3D-сцена, раскадровка, кэш)" { python -m unittest discover -s tests -p "test_timeline_studio.py" }
Step "GPU-воркер: готовность, токен только на свой хост, занят/недоступен, кэш" { python -m unittest discover -s tests -p "test_worker_mesh.py" }
Step "Рецепты (9:16, вырезка поверх фона, фото→3D отказывает без воркера)" { python -m unittest discover -s tests -p "test_studio_recipes.py" }
Step "Конвейер: кэш SHA-256, платный замок, /health/ready, gen-2d, HF Space, графы, мастер -16 LUFS" { python -m unittest discover -s tests -p "test_studio_pipeline.py" }
Step "Перевод 07 на EN" { python -m unittest discover -s tests -p "test_timeline_i18n.py" }
Step "MCP studio_health / studio_image_to_3d / studio_run_recipe / studio_run_graph + счётчик 49" { python -m unittest discover -s tests -p "test_mcp*.py" }
Step "Документы совпадают с числом инструментов" { python -m unittest discover -s tests -p "test_docs_hub_drift.py" }
Step "Печать ProofPack (повтор, новая версия, подмена байта)" { python -m unittest discover -s tests -p "test_seal_montage.py" }
Step "Платные режимы и замок (402 без подтверждения)" { python -m unittest discover -s tests -p "test_console_p0_studio_routes.py" }
Step "Интернет: платный хост не продлевается сам" { python -m unittest discover -s tests -p "test_internet_renewal.py" }
Step "ruff F" { python -m ruff check scripts tests --select F }
Step "JS синтаксис timeline_app.js" { node --check scripts\console_static\timeline_app.js }
Step "JS синтаксис timeline_i18n.js" { node --check scripts\console_static\timeline_i18n.js }
Write-Host "`n=== Живой сервер :8790 (если запущен) ===" -ForegroundColor Cyan
try {
    $jobs = Invoke-RestMethod http://127.0.0.1:8790/api/tl/jobs -TimeoutSec 5
    Write-Host ("очередь: задач {0}, CPU {1}%, RAM {2}%; кэш: записей {3}, {4:N1} МБ" -f $jobs.jobs.Count, $jobs.system.cpu_percent, $jobs.system.ram_percent, $jobs.cache.entries, ($jobs.cache.bytes / 1MB))
    $w = Invoke-RestMethod http://127.0.0.1:8790/api/tl/workers -TimeoutSec 10
    Write-Host ("режим: {0}; QuickSync: {1}; rembg: {2}; GPU-воркер: {3}; платно: {4}" -f $w.mode, $w.local.quicksync, $w.local.rembg, $w.worker.state, $w.paid.state)
    $r = Invoke-RestMethod http://127.0.0.1:8790/api/tl/recipes -TimeoutSec 5
    Write-Host ("рецепты и графы: {0}" -f (($r.recipes | ForEach-Object { $_.id }) -join " | "))
    Write-Host ("типы нод графа: {0}" -f (($r.node_types | ForEach-Object { $_.type }) -join ", "))
    $models = Invoke-RestMethod http://127.0.0.1:8790/api/tl/models -TimeoutSec 5
    Write-Host ("LUT в каталоге: {0}; 3D-моделей: {1}" -f $models.luts.Count, $models.models.Count)
} catch {
    Write-Host "сервер не отвечает — запусти: python scripts\console_server.py --port 8790 --replace-existing" -ForegroundColor Yellow
}

if ($bad) { Write-Host "`nИТОГ: провалов $bad" -ForegroundColor Red; exit 1 } else { Write-Host "`nИТОГ: все шаги зелёные" -ForegroundColor Green }
