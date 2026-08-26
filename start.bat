@echo off
chcp 65001 >nul 2>&1
title HKDSE Math Adaptive Practice System

echo.
echo  =============================================
echo    HKDSE Math Adaptive Practice System
echo  =============================================
echo.

REM -- Check Python --
set PYTHON_CMD=
python --version >nul 2>&1
if %errorlevel%==0 set PYTHON_CMD=python
if defined PYTHON_CMD goto :found_python
python3 --version >nul 2>&1
if %errorlevel%==0 set PYTHON_CMD=python3
if defined PYTHON_CMD goto :found_python
py --version >nul 2>&1
if %errorlevel%==0 set PYTHON_CMD=py
if defined PYTHON_CMD goto :found_python

echo  [ERROR] Python not found!
echo.
echo  Please install Python 3.10 or later:
echo  https://www.python.org/downloads/
echo.
echo  IMPORTANT: Check "Add Python to PATH" during installation!
echo.
pause
exit /b 1

:found_python
echo  [OK] Python found: %PYTHON_CMD%
%PYTHON_CMD% --version

REM -- Go to script directory --
cd /d "%~dp0"

REM -- Create virtual environment (first run only) --
if exist "venv" goto :venv_exists
echo.
echo  [1/4] Creating virtual environment (first run)...
%PYTHON_CMD% -m venv venv
if %errorlevel% neq 0 (
    echo  [ERROR] Failed to create virtual environment!
    pause
    exit /b 1
)
echo  [OK] Virtual environment created.
goto :venv_done
:venv_exists
echo  [OK] Virtual environment exists.
:venv_done

REM -- Activate venv --
call venv\Scripts\activate.bat

REM -- Install dependencies (first run or update) --
if exist "venv\.deps_installed" goto :deps_done
echo.
echo  [2/4] Installing dependencies (first run, may take a few minutes)...
pip install -r backend\requirements.txt -q
if %errorlevel% neq 0 (
    echo  [ERROR] Failed to install dependencies!
    pause
    exit /b 1
)
echo done > venv\.deps_installed
echo  [OK] Dependencies installed.
:deps_done

REM -- Initialize database --
echo.
echo  [3/4] Initializing database...
cd backend
python seed_db.py
cd ..
echo  [OK] Database ready.

REM -- Start server --
echo.
echo  [4/4] Starting server...
echo.
echo  =============================================
echo    Server:  http://localhost:5001
echo    Press Ctrl+C to stop
echo  =============================================
echo.

REM Open browser after 3 seconds
start "" /b cmd /c "timeout /t 3 /nobreak >nul && start http://localhost:5001"

REM Start Flask
cd backend
python app.py

REM Cleanup on exit
cd ..
pause
