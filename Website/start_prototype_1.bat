@echo off
title AKASHA - Launch Prototype 1 (Port 3000)
color 0B
echo ======================================================================
echo    AKASHA Prototype 1 (Cyberpunk Neon Studio)
echo    Port: http://localhost:3000
echo ======================================================================
cd /d "%~dp0prototype_1"
if not exist node_modules (
    echo Installing dependencies...
    npm install
)
start http://localhost:3000
npm start
