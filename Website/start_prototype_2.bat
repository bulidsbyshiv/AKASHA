@echo off
title AKASHA - Launch Prototype 2 (Port 3001)
color 0A
echo ======================================================================
echo    AKASHA Prototype 2 (Deep-Tech Mission Control)
echo    Port: http://localhost:3001
echo ======================================================================
cd /d "%~dp0prototype_2"
if not exist node_modules (
    echo Installing dependencies...
    npm install
)
start http://localhost:3001
npm start
