@echo off
REM HealSense v7.3 - double-click launcher for Windows.
REM Finds a Python 3 interpreter, then hands over to run_local.py.
setlocal
cd /d "%~dp0"

where py >nul 2>nul
if %errorlevel%==0 (
    py -3 run_local.py %*
    goto done
)

where python >nul 2>nul
if %errorlevel%==0 (
    python run_local.py %*
    goto done
)

echo.
echo No Python 3 found on PATH.
echo Install it from https://www.python.org/downloads/ and tick
echo "Add python.exe to PATH" during setup, then run this file again.
echo.
echo NOTE: for GPU training on your 3060 Ti you should use WSL2 instead.
echo See README_LOCAL.md.

:done
echo.
pause
endlocal
