@echo off
rem Start the FlickrSync busy demo: fake data in a temporary folder, never your real one. Close the window or press Ctrl+C to stop it.
rem Pass --reset to throw the demo data away and build it again. Building the demo data needs Pillow, so this picks the first
rem Python (3.10 or newer) that has it.
setlocal EnableExtensions
set "HERE=%~dp0"

set "PY="
set "PYARG="
call :try "py" "-3.14"
if not defined PY call :try "py" "-3"
if not defined PY call :try "python" ""
if not defined PY goto :nopython

"%PY%" %PYARG% "%HERE%docs\mockup\drafts\run_busy_demo.py" %*
set "CODE=%ERRORLEVEL%"
if not "%CODE%"=="0" (
  echo.
  echo The busy demo stopped with an error ^(code %CODE%^). The message above says why.
  pause
)
exit /b %CODE%

:try
"%~1" %~2 -c "import sys, PIL; sys.exit(0 if sys.version_info >= (3, 10) else 1)" >nul 2>nul
if not errorlevel 1 (
  set "PY=%~1"
  set "PYARG=%~2"
)
exit /b 0

:nopython
echo The busy demo needs Python 3.10 or newer with Pillow, and none was found.
echo.
echo   - Install Pillow with:  py -3 -m pip install pillow
echo.
pause
exit /b 1
