@echo off
rem ============================================================
rem  Student Face Attendance System - one click launcher
rem  Calls start-app.ps1 in the same folder.
rem
rem  IMPORTANT: keep this file ASCII-only. cmd defaults to GBK,
rem  so non-ASCII content here would be garbled. Chinese text in
rem  the FILE NAME is fine, Chinese text INSIDE is not.
rem ============================================================
setlocal
title Student Attendance Launcher

set "PS1=%~dp0start-app.ps1"

if not exist "%PS1%" (
    echo.
    echo [X] start-app.ps1 not found.
    echo     Keep it in the same folder as this .bat file.
    echo.
    pause
    exit /b 1
)

powershell -NoProfile -ExecutionPolicy Bypass -File "%PS1%"

if errorlevel 1 (
    echo.
    echo Script exited with an error. Press any key to close.
    pause >nul
)

endlocal
