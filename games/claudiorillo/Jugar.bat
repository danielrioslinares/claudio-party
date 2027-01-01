@echo off
setlocal
cd /d "%~dp0"
set "ENV=%USERPROFILE%\.claudiorillo\venv"
if exist "%ENV%\ready.txt" goto run
set "PY=python"
where py >nul 2>nul && set "PY=py -3"
%PY% -c "import sys; sys.exit(sys.version_info < (3,10))"
if errorlevel 1 goto nopython
echo Preparando Claudiorillo por primera vez / First-time setup...
%PY% -m venv "%ENV%"
if errorlevel 1 goto fail
"%ENV%\Scripts\python.exe" -m pip install --disable-pip-version-check -r requirements.txt
if errorlevel 1 goto fail
echo ok> "%ENV%\ready.txt"
:run
start "" "%ENV%\Scripts\pythonw.exe" main.py
exit /b 0
:nopython
echo.
echo Hace falta Python 3.10 o posterior: https://www.python.org/downloads/
echo Python 3.10 or later is needed.
pause
exit /b 1
:fail
echo.
echo No se ha podido preparar el juego. Revisa la conexion a internet.
echo Setup failed. Check your internet connection.
pause
exit /b 1
