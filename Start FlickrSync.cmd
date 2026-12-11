@echo off
rem Start FlickrSync on Windows. It finds Python 3.14 or newer, then runs run.py with whatever you pass it.
rem It never creates FlickrSync's own Python environment; the Setup page or "run.py --install-heic" does that.
setlocal EnableExtensions
set "HERE=%~dp0"
set "DATA=%FLICKRSYNC_DATA%"
if not defined DATA set "DATA=%APPDATA%\FlickrSync"

set "PY="
set "PYARG="
if exist "%DATA%\venv\Scripts\python.exe" call :try "%DATA%\venv\Scripts\python.exe" ""
if not defined PY call :try "py" "-3.14"
if not defined PY call :try "py" "-3"
if not defined PY call :try "python" ""
if not defined PY call :try "python3" ""
if not defined PY goto :nopython

"%PY%" %PYARG% "%HERE%run.py" %*
set "CODE=%ERRORLEVEL%"
if not "%CODE%"=="0" (
  echo.
  echo FlickrSync stopped with an error ^(code %CODE%^). The message above says why.
  pause
)
exit /b %CODE%

:try
"%~1" %~2 -c "import sys; sys.exit(0 if sys.version_info >= (3, 14) else 1)" >nul 2>nul
if not errorlevel 1 (
  set "PY=%~1"
  set "PYARG=%~2"
)
exit /b 0

:nopython
echo FlickrSync needs Python 3.14 or newer, and it isn't installed here.
echo.
echo   - In PowerShell, run:  winget install Python.Python.3.14
echo   - Or download the installer from python.org and tick "Add python.exe to PATH".
echo.
echo Then close this window and start FlickrSync again.
echo.
where winget >nul 2>nul
if errorlevel 1 goto :nopython_end
set "ANSWER="
set /p "ANSWER=Type y to run the winget command now, or press Enter to stop: "
if /i "%ANSWER%"=="y" (
  winget install Python.Python.3.14
  echo.
  echo When it has finished, close this window and start FlickrSync again.
)
:nopython_end
pause
exit /b 1
