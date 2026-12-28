@echo off
cd /d "%~dp0"
where py >nul 2>&1
if %errorlevel%==0 (
  py -3 start.py
  if errorlevel 1 pause
  exit /b %errorlevel%
)
where python >nul 2>&1
if %errorlevel%==0 (
  python start.py
  if errorlevel 1 pause
  exit /b %errorlevel%
)
echo Familiar needs Python 3. Install it from https://www.python.org/downloads/ and then open start again.
pause
exit /b 1
