@echo off
setlocal
title AKASHA Launcher
chcp 65001 > nul

:: ============================================================================
::  AKASHA one-click launcher: Ollama -> model check -> backend (uvicorn) -> Electron UI
::  Double-click this file (or the Desktop shortcut from create_shortcut.ps1).
::  Closing the AKASHA window shuts the backend down again.
:: ============================================================================

:: Project root = the folder above this script (works wherever the repo lives)
for %%I in ("%~dp0..") do set "ROOT_DIR=%%~fI"
cd /d "%ROOT_DIR%"

echo ========================================================
echo               AKASHA System Launcher
echo ========================================================
echo Project Directory: %ROOT_DIR%

:: -- Python environment -----------------------------------------------------
set "PYTHON_EXE=%ROOT_DIR%\.venv\Scripts\python.exe"
if not exist "%PYTHON_EXE%" (
    echo [!] .venv not found - falling back to system python.
    echo     Recommended once:  python -m venv .venv ^&^& .venv\Scripts\pip install -r requirements.txt
    set "PYTHON_EXE=python"
)

:: -- Ollama: start it if it is not already running -------------------------
call :ollama_up
if errorlevel 1 (
    echo [*] Starting Ollama...
    rem Run the Ollama server hidden - the "ollama app.exe" GUI would pop its own window over AKASHA
    if exist "%LOCALAPPDATA%\Programs\Ollama\ollama.exe" (
        powershell -NoProfile -Command "Start-Process -FilePath '%LOCALAPPDATA%\Programs\Ollama\ollama.exe' -ArgumentList 'serve' -WindowStyle Hidden"
    ) else (
        powershell -NoProfile -Command "Start-Process -FilePath 'ollama' -ArgumentList 'serve' -WindowStyle Hidden"
    )
    set /a OLL_TRIES=0
    goto ollama_wait
)
goto ollama_ready

:ollama_wait
ping -n 2 127.0.0.1 > nul
set /a OLL_TRIES+=1
call :ollama_up
if not errorlevel 1 goto ollama_ready
if %OLL_TRIES% GEQ 30 (
    echo [ERROR] Ollama did not start. Install it from https://ollama.com or run "ollama serve".
    pause
    exit /b 1
)
goto ollama_wait

:ollama_ready
echo [OK] Ollama is running.

:: -- Chat model: auto-download qwen2.5:7b on first run ----------------------
ollama show qwen2.5:7b > nul 2>&1
if errorlevel 1 (
    echo [*] qwen2.5:7b not found. Downloading now ^(~4.7 GB, one time only - do NOT close this window^)...
    ollama pull qwen2.5:7b
    if errorlevel 1 (
        echo [ERROR] Failed to download qwen2.5:7b. Check your internet connection.
        pause
        exit /b 1
    )
)
echo [OK] qwen2.5:7b is installed.

:: -- Admin password (one-time; stored only as a salted hash) ----------------
if not exist "%ROOT_DIR%\data\admin_auth.json" (
    echo [!] No admin password set yet - admin login will not work until you set one.
    choice /C YN /T 15 /D N /M "    Set it now"
    if not errorlevel 2 "%PYTHON_EXE%" "%ROOT_DIR%\scripts\set_admin_password.py"
)

:: -- Free port 8000 (only a process LISTENING on it, e.g. an old backend) ---
powershell -NoProfile -Command "Get-NetTCPConnection -LocalPort 8000 -State Listen -ErrorAction SilentlyContinue | ForEach-Object { Stop-Process -Id $_.OwningProcess -Force -ErrorAction SilentlyContinue }" > nul 2>&1

:: -- Backend (uvicorn, 127.0.0.1 = only this PC can talk to AKASHA) ---------
echo [*] Starting AKASHA backend...
start "AKASHA_BACKEND" /B "%PYTHON_EXE%" -m uvicorn akasha_core.api.main:app --host 127.0.0.1 --port 8000
call :wait_backend 90
if errorlevel 1 (
    echo [ERROR] Backend did not start within 90 seconds. The error is printed above.
    echo         Diagnose with:  .venv\Scripts\python scripts\doctor.py
    pause
    goto shutdown
)
echo [OK] AKASHA backend is ready!

:: -- Electron UI ------------------------------------------------------------
cd /d "%ROOT_DIR%\akasha_electron"
if not exist "node_modules\.bin\electron.cmd" (
    echo [*] First-time setup: installing Electron dependencies ^(a few minutes^)...
    call npm install --loglevel=error
    call :backend_up
    if errorlevel 1 (
        echo [!] Backend died during npm install - restarting it...
        cd /d "%ROOT_DIR%"
        start "AKASHA_BACKEND" /B "%PYTHON_EXE%" -m uvicorn akasha_core.api.main:app --host 127.0.0.1 --port 8000
        call :wait_backend 90
        cd /d "%ROOT_DIR%\akasha_electron"
    )
)

echo [*] Launching AKASHA Desktop UI...
if exist "node_modules\.bin\electron.cmd" (
    call node_modules\.bin\electron.cmd .
) else (
    call npm start
)

:shutdown
echo.
echo [*] Shutting down AKASHA backend...
:: Stop ONLY AKASHA's backend (matched by command line), never other python.exe processes
powershell -NoProfile -Command "Get-CimInstance Win32_Process -Filter \"Name='python.exe'\" | Where-Object { $_.CommandLine -like '*akasha_core.api.main*' } | ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }" > nul 2>&1
powershell -NoProfile -Command "Get-NetTCPConnection -LocalPort 8000 -State Listen -ErrorAction SilentlyContinue | ForEach-Object { Stop-Process -Id $_.OwningProcess -Force -ErrorAction SilentlyContinue }" > nul 2>&1
echo [OK] AKASHA stopped. Goodbye.
endlocal
exit /b 0


:: ============================ subroutines ==================================
:ollama_up
powershell -NoProfile -Command "try { Invoke-WebRequest -Uri 'http://127.0.0.1:11434/api/version' -UseBasicParsing -TimeoutSec 2 | Out-Null; exit 0 } catch { exit 1 }" > nul 2>&1
exit /b %errorlevel%

:backend_up
powershell -NoProfile -Command "try { $r = Invoke-WebRequest -Uri 'http://127.0.0.1:8000/health' -UseBasicParsing -TimeoutSec 2; if ($r.StatusCode -eq 200) { exit 0 } else { exit 1 } } catch { exit 1 }" > nul 2>&1
exit /b %errorlevel%

:wait_backend
:: %1 = max seconds to wait. Returns errorlevel 0 when /health answers.
set /a WB_TRIES=0
:wait_backend_loop
ping -n 2 127.0.0.1 > nul
set /a WB_TRIES+=1
call :backend_up
if not errorlevel 1 exit /b 0
if %WB_TRIES% GEQ %1 exit /b 1
goto wait_backend_loop
