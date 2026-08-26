@echo off
chcp 65001 >nul 2>&1
title Packaging HKDSE Math System

echo.
echo  =============================================
echo    Packaging HKDSE Math System
echo  =============================================
echo.

set SRC=%~dp0
set DST=%SRC%DSE数学刷题系统-部署包

:: ── Clean previous package ──────────────────────────────────
if exist "%DST%" (
    echo  [i] Removing previous package...
    rmdir /s /q "%DST%"
)

:: ── Create directory structure ──────────────────────────────
echo  [1/5] Creating directories...
mkdir "%DST%"
mkdir "%DST%\backend"
mkdir "%DST%\backend\uploads"
mkdir "%DST%\frontend"
mkdir "%DST%\frontend\css"
mkdir "%DST%\frontend\css\lib"
mkdir "%DST%\frontend\css\lib\fonts"
mkdir "%DST%\frontend\js"
mkdir "%DST%\frontend\js\components"
mkdir "%DST%\frontend\js\lib"
mkdir "%DST%\frontend\js\utils"
mkdir "%DST%\frontend\DSE真题"

:: ── Copy backend ────────────────────────────────────────────
echo  [2/5] Copying backend...
xcopy "%SRC%backend\*.py" "%DST%\backend\" /q >nul
xcopy "%SRC%backend\*.txt" "%DST%\backend\" /q >nul
xcopy "%SRC%backend\.env" "%DST%\backend\" /q >nul
:: Copy database (includes all question data)
if exist "%SRC%backend\dse_math.db" (
    copy "%SRC%backend\dse_math.db" "%DST%\backend\dse_math.db" >nul
    echo        - dse_math.db (database)
)
:: Copy uploads (question images)
if exist "%SRC%backend\uploads\*" (
    xcopy "%SRC%backend\uploads\*" "%DST%\backend\uploads\" /q >nul
    echo        - uploads/ (question images)
)

:: ── Copy frontend ───────────────────────────────────────────
echo  [3/5] Copying frontend...
xcopy "%SRC%frontend\index.html" "%DST%\frontend\" /q >nul
xcopy "%SRC%frontend\css\*.css" "%DST%\frontend\css\" /q >nul
xcopy "%SRC%frontend\css\lib\*.css" "%DST%\frontend\css\lib\" /q >nul
xcopy "%SRC%frontend\css\lib\fonts\*" "%DST%\frontend\css\lib\fonts\" /q >nul
xcopy "%SRC%frontend\js\*.js" "%DST%\frontend\js\" /q >nul
xcopy "%SRC%frontend\js\components\*.js" "%DST%\frontend\js\components\" /q >nul
xcopy "%SRC%frontend\js\lib\*.js" "%DST%\frontend\js\lib\" /q >nul
xcopy "%SRC%frontend\js\utils\*.js" "%DST%\frontend\js\utils\" /q >nul
:: Copy DSE exam papers
if exist "%SRC%frontend\DSE真题\*" (
    xcopy "%SRC%frontend\DSE真题\*" "%DST%\frontend\DSE真题\" /s /q >nul
    echo        - DSE真题/ (exam papers)
)

:: ── Copy startup files ──────────────────────────────────────
echo  [4/5] Copying startup files...
copy "%SRC%start.bat" "%DST%\start.bat" >nul
copy "%SRC%README.txt" "%DST%\README.txt" >nul

:: ── Remove Python cache ─────────────────────────────────────
echo  [5/5] Cleaning up...
if exist "%DST%\backend\__pycache__" rmdir /s /q "%DST%\backend\__pycache__"

:: ── Done ────────────────────────────────────────────────────
echo.
echo  =============================================
echo    Package created successfully!
echo    Location: DSE数学刷题系统-部署包
echo  =============================================
echo.
echo  To deploy: Copy "DSE数学刷题系统-部署包" folder
echo  to target computer and run start.bat
echo.
pause
