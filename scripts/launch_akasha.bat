@echo off
title AKASHA — Starting...

:: ── Start the Python backend silently ──────────────────────────────
cd /d "C:\Users\Admin\OneDrive\Documents\akasha"
start /B "" ".venv\Scripts\python.exe" -m uvicorn akasha_core.api.main:app --host 0.0.0.0 --port 8000 > data\akasha_backend.log 2>&1

:: ── Wait for the backend to be ready ───────────────────────────────
echo Waiting for AKASHA backend...
:wait_loop
timeout /t 1 /nobreak > nul
powershell -Command "try { $r = Invoke-WebRequest -Uri 'http://127.0.0.1:8000/health' -UseBasicParsing -TimeoutSec 2; if ($r.StatusCode -eq 200) { exit 0 } else { exit 1 } } catch { exit 1 }" > nul 2>&1
if errorlevel 1 goto wait_loop

echo AKASHA backend is ready!

:: ── Launch the Electron UI ─────────────────────────────────────────
cd /d "C:\Users\Admin\OneDrive\Documents\akasha\akasha_electron"
call npx electron .

:: ── When the UI closes, shut down the backend ──────────────────────
echo Shutting down AKASHA backend...
taskkill /F /IM python.exe /FI "WINDOWTITLE eq AKASHA*" > nul 2>&1
powershell -Command "Get-Process python -ErrorAction SilentlyContinue | Where-Object { $_.CommandLine -like '*uvicorn*akasha_core.api.main*' } | Stop-Process -Force" > nul 2>&1
echo AKASHA stopped. Goodbye.
