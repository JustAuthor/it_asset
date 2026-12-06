@echo off
setlocal
cd /d "%~dp0"
where py >nul 2>nul
if not errorlevel 1 (
    py -3 -c "import sys, tkinter, sqlite3; assert sys.version_info >= (3,10)" >nul 2>nul
    if not errorlevel 1 goto use_py
)
where python >nul 2>nul
if not errorlevel 1 (
    python -c "import sys, tkinter, sqlite3; assert sys.version_info >= (3,10)" >nul 2>nul
    if not errorlevel 1 goto use_python
)
echo Python 3.10+ with Tkinter is required. Install it from python.org.
pause
exit /b 1
:use_py
py -3 src\main.py --demo
goto finished
:use_python
python src\main.py --demo
:finished
set "rc=%errorlevel%"
if not "%rc%"=="0" pause
exit /b %rc%
