@echo off
rem Makes Cluno.exe: one file that runs on 64-bit Windows 10 or 11 without Python.
rem Temporary files go to %TEMP%\cluno-build. You can delete that folder afterwards.
setlocal
cd /d "%~dp0"
set "WORK=%TEMP%\cluno-build"
set "VPY=%WORK%\venv\Scripts\python.exe"
set PY=py
py --version >nul 2>nul
if errorlevel 1 set PY=python
%PY% --version >nul 2>nul
if errorlevel 1 goto nopython

echo [1/3] Getting the tools (needs internet)...
%PY% -m venv --clear "%WORK%\venv"
if errorlevel 1 goto failed
"%VPY%" -m pip install --quiet --disable-pip-version-check -r requirements.txt pyinstaller
if errorlevel 1 goto failed

echo [2/3] Building, this takes a minute or two...
if exist "%WORK%\dist\Cluno.exe" del "%WORK%\dist\Cluno.exe"
"%VPY%" -m PyInstaller --noconfirm --clean --log-level WARN --onefile --windowed --name Cluno --paths "%~dp0..\.." --collect-all sdl2dll --add-binary "%~dp0..\..\common\SDL3.dll;common" --add-binary "%~dp0..\..\common\opus.dll;common" --add-data "%CD%\cluno\assets;cluno\assets" --distpath "%WORK%\dist" --workpath "%WORK%\work" --specpath "%WORK%" play.py
if errorlevel 1 goto failed
if not exist "%WORK%\dist\Cluno.exe" goto failed

echo [3/3] Copying it here...
copy /y "%WORK%\dist\Cluno.exe" "Cluno.exe" >nul
if errorlevel 1 goto busy
echo.
echo Done! Cluno.exe is in this folder. Send that file to your friends.
echo.
pause
exit /b 0

:nopython
echo Python is needed to build the game. Get it from https://www.python.org
echo.
pause
exit /b 1

:busy
echo.
echo Cluno.exe could not be replaced. Close the game and run this again.
echo.
pause
exit /b 1

:failed
echo.
echo Something went wrong. The reason is in the lines above.
echo.
pause
exit /b 1
