@echo off
setlocal
set PYTHONUTF8=1
set PYTHONIOENCODING=utf-8
set "PYEXE=D:\1401\engine\python\python.exe"
if not exist "%PYEXE%" set "PYEXE=python"
"%PYEXE%" "%~dp0convert.py" %*
echo.
pause
