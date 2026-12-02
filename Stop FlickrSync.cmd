@echo off
rem Stop FlickrSync on Windows when it is running without a console window you can Ctrl+C in (for example after "start at login").
rem It reads the process id FlickrSync records in its data folder (instance.json), checks that the process really is FlickrSync's
rem run.py (a stale id could belong to something else), and ends it. Then start it again with "Start FlickrSync.cmd".
rem This ends the program at once, like Task Manager's End task; FlickrSync writes its files in one step, so that is safe.
setlocal EnableExtensions
set "FSDATA=%FLICKRSYNC_DATA%"
if not defined FSDATA set "FSDATA=%APPDATA%\FlickrSync"

powershell -NoProfile -ExecutionPolicy Bypass -Command ^
  "$f = Join-Path $env:FSDATA 'instance.json';" ^
  "if (-not (Test-Path $f)) { Write-Host 'FlickrSync is not running (no instance.json).'; exit 1 };" ^
  "$id = (Get-Content $f -Raw | ConvertFrom-Json).pid;" ^
  "$p = Get-CimInstance Win32_Process -Filter ('ProcessId=' + [int]$id) -ErrorAction SilentlyContinue;" ^
  "if (-not $p) { Write-Host 'FlickrSync is not running (its process is gone).'; exit 1 };" ^
  "if ($p.CommandLine -notmatch 'run\.py') { Write-Host 'Process' $id 'is not FlickrSync, so it was left alone.'; exit 1 };" ^
  "Stop-Process -Id $id -Force; Write-Host 'FlickrSync stopped. Start it again with Start FlickrSync.cmd.'"
set "CODE=%ERRORLEVEL%"
echo.
pause
exit /b %CODE%
