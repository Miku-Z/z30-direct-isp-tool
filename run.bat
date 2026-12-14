@echo off
setlocal
set PYTHONUTF8=1
set PYTHONIOENCODING=utf-8
set "PYEXE="

if exist "%~dp0.pydeps" if exist "D:\1401\engine\python\python.exe" set "PYEXE=D:\1401\engine\python\python.exe"

if not defined PYEXE (
    where py >nul 2>nul && (
        py -3 -c "import numpy" >nul 2>nul && set "PYEXE=py"
    )
)
if not defined PYEXE (
    for /f "delims=" %%P in ('where python 2^>nul') do (
        echo %%P | findstr /i "WindowsApps" >nul || (
            if not defined PYEXE (
                "%%P" -c "import numpy" >nul 2>nul && set "PYEXE=%%P"
            )
        )
    )
)
if not defined PYEXE (
    where py >nul 2>nul && (
        py -3 -c "import pip, sysconfig; assert sysconfig.get_platform().startswith('win')" >nul 2>nul && set "PYEXE=py"
    )
)
if not defined PYEXE (
    for /f "delims=" %%P in ('where python 2^>nul') do (
        echo %%P | findstr /i "WindowsApps" >nul || (
            if not defined PYEXE (
                "%%P" -c "import pip, sysconfig; assert sysconfig.get_platform().startswith('win')" >nul 2>nul && set "PYEXE=%%P"
            )
        )
    )
)
if not defined PYEXE if exist "D:\1401\engine\python\python.exe" set "PYEXE=D:\1401\engine\python\python.exe"

if not defined PYEXE (
    echo [ERROR] Python 3.10+ ^(win_amd64 with numpy or pip^) not found.
    echo         Please install official Python 3.12 from python.org and run: pip install numpy
    pause
    exit /b 1
)

if /i "%PYEXE%"=="py" (
    py -3 "%~dp0convert.py" %*
) else (
    "%PYEXE%" "%~dp0convert.py" %*
)
echo.
pause
