@echo off
title AKASHA - Launch Both Web Prototypes
color 0A

echo ======================================================================
echo    AKASHA (आकाश) Autonomous AI OS - Startup Prototypes Launcher
echo ======================================================================
echo.
echo Launching Prototype 1 (Port 3000) and Prototype 2 (Port 3001)...
echo.

start "AKASHA Prototype 1 (Port 3000)" cmd /k "cd /d %~dp0prototype_1 && if not exist node_modules (npm install) && npm start"
start "AKASHA Prototype 2 (Port 3001)" cmd /k "cd /d %~dp0prototype_2 && if not exist node_modules (npm install) && npm start"

echo.
echo Both servers have been launched in separate console windows:
echo - Prototype 1: http://localhost:3000 (Cyberpunk Neon Studio)
echo - Prototype 2: http://localhost:3001 (Deep-Tech Mission Control)
echo.
echo Press any key to open both in your default browser...
pause >nul

start http://localhost:3000
start http://localhost:3001
