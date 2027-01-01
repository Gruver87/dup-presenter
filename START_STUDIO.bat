@echo off
setlocal
chcp 65001 >nul
cd /d "%~dp0"

echo ============================================================
echo DUP Presenter Studio - запуск / starting
echo ============================================================

if exist ".venv\Scripts\activate.bat" (
    echo [RU] Активирую .venv  ^|  [EN] Activating .venv
    call ".venv\Scripts\activate.bat"
) else if exist "venv\Scripts\activate.bat" (
    echo [RU] Активирую venv  ^|  [EN] Activating venv
    call "venv\Scripts\activate.bat"
) else (
    echo [RU] Виртуальное окружение не найдено, использую Python из PATH.
    echo [EN] No virtual environment found; using Python from PATH.
)

where python >nul 2>nul
if not errorlevel 1 (
    python scripts\console_server.py --open
    goto :finish
)

where py >nul 2>nul
if not errorlevel 1 (
    py -3 scripts\console_server.py --open
    goto :finish
)

echo [RU] Python 3 не найден. Установите Python 3.11+ и повторите запуск.
echo [EN] Python 3 was not found. Install Python 3.11+ and try again.

:finish
if errorlevel 1 (
    echo [RU] Студия завершилась с ошибкой. Проверьте зависимости и сообщение выше.
    echo [EN] Studio exited with an error. Check dependencies and the message above.
    pause
)
endlocal
