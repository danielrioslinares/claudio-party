@echo off
cd /d "%~dp0"
set PY=py
where py >nul 2>nul || set PY=python
%PY% -W ignore -c "import sdl2, sdl2.sdlttf" 2>nul || %PY% -m pip install -r requirements.txt
%PY% play.py
if errorlevel 1 pause
