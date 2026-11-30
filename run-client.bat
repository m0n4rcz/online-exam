@echo off
setlocal enabledelayedexpansion
title Online Exam System - HUST Exam Python Client
echo ===================================================
echo   STARTING ONLINE EXAM PYTHON GUI CLIENT
echo ===================================================

set "PY_CMD="

:: 1. Kiem tra thu muc cai dat chuan cua Python 3.12 tren may
if exist "%LOCALAPPDATA%\Programs\Python\Python312\python.exe" (
    set "PY_CMD=%LOCALAPPDATA%\Programs\Python\Python312\python.exe"
)

:: 2. Kiem tra trinh khoi chay py launcher
if not defined PY_CMD (
    where py >nul 2>&1
    if !ERRORLEVEL! EQU 0 (
        set "PY_CMD=py -3.12"
    )
)

:: 3. Kiem tra Python 3.14
if not defined PY_CMD (
    if exist "%LOCALAPPDATA%\Programs\Python\Python314\python.exe" (
        set "PY_CMD=%LOCALAPPDATA%\Programs\Python\Python314\python.exe"
    )
)

:: 4. Kiem tra python tren PATH
if not defined PY_CMD (
    where python >nul 2>&1
    if !ERRORLEVEL! EQU 0 (
        set "PY_CMD=python"
    ) else (
        where py >nul 2>&1
        if !ERRORLEVEL! EQU 0 set "PY_CMD=py"
    )
)

if not defined PY_CMD (
    echo [ERROR] Khong tim thay Python! Vui long cai dat Python 3.12 tro len.
    pause
    exit /b 1
)

echo [*] Dang su dung trinh thong dich: !PY_CMD!

cd /d "%~dp0"
echo [*] Dang khoi chay giao dien HUST Exam...
!PY_CMD! run_client.py
if %ERRORLEVEL% NEQ 0 (
    echo.
    echo [THONG BAO] Ung dung da dong voi ma thoat: %ERRORLEVEL%.
    pause
)
