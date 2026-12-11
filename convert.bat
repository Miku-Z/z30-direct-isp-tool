@echo off
setlocal
set PYTHONUTF8=1
set PYTHONIOENCODING=utf-8
set "PYEXE=D:\1401\engine\python\python.exe"
if not exist "%PYEXE%" set "PYEXE=python"
set "SCRIPT=%~dp0convert.py"

if "%~1"=="" (
    echo [1] Drag .NP3 files or an .NP3 folder onto this script -> creates NX_Batch_Job
    echo [2] In NX Studio: open NX_Batch_Job -> Ctrl+A -> Ctrl+E (export 16-bit uncompressed TIFF into NX_Batch_Job)
    echo [3] Drag NX_Batch_Job (or any .TIF / .cube) onto this script -> compiles 1 KiB LUT01..LUT16.YF4
    pause
    exit /b 1
)
"%PYEXE%" "%SCRIPT%" --slots %*
echo.
pause
