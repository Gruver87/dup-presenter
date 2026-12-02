# Сохраняет TRIPO_API_KEY в переменные окружения Windows (уровень пользователя).
# Ключ не печатается, не пишется в файлы проекта, в чат не попадает.
# Запуск в PowerShell:
#   cd D:\DUP_Projects\dup-presenter
#   .\scripts\set_tripo_key.ps1

$secure = Read-Host "Вставьте ключ Tripo (Ctrl+V или правый клик, затем Enter)" -AsSecureString
$bstr = [Runtime.InteropServices.Marshal]::SecureStringToBSTR($secure)
try {
    $key = [Runtime.InteropServices.Marshal]::PtrToStringBSTR($bstr).Trim()
} finally {
    [Runtime.InteropServices.Marshal]::ZeroFreeBSTR($bstr)
}

if ([string]::IsNullOrWhiteSpace($key)) {
    Write-Host "Ключ пустой. Ничего не сохранено." -ForegroundColor Red
    exit 1
}

[Environment]::SetEnvironmentVariable("TRIPO_API_KEY", $key, "User")
$env:TRIPO_API_KEY = $key
Write-Host "Готово: TRIPO_API_KEY сохранён (User) и в этой сессии." -ForegroundColor Green
Write-Host "Дальше:" -ForegroundColor Yellow
Write-Host "  python scripts/egress_approve.py --host openapi.tripo3d.ai --ttl-min 30 --uses 100"
Write-Host "  (введи точно: APPROVE openapi.tripo3d.ai)"
Write-Host "  при download GLB также: --host cdn.tripo3d.ai"
Write-Host "  затем напиши в чат: ок"
