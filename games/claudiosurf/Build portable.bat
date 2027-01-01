@echo off
rem Makes ClaudioSurf-VERSION.exe, the whole game in one file, in the folder dist. See tools\portable.py
cd /d "%~dp0"
set "PY="
if exist "%LOCALAPPDATA%\ClaudioParty\python-1\python.exe" set "PY="%LOCALAPPDATA%\ClaudioParty\python-1\python.exe" -E -s"
if not defined PY where py >nul 2>nul && set "PY=py -3"
if not defined PY where python >nul 2>nul && set "PY=python"
if not defined PY (
  echo Python was not found. Start ClaudioSurf.pyw once, or install Python from https://www.python.org/downloads
  pause
  exit /b 1
)
%PY% "tools\portable.py"
if errorlevel 1 (pause & exit /b 1)
start "" "dist"
pause
