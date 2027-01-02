@echo off
rem Crea dist\Claudiorillo.exe para amigos que no tienen Python / Builds an .exe for friends without Python
setlocal
cd /d "%~dp0"
set "ENV=%USERPROFILE%\.claudiorillo\venv"
set "OUT=%USERPROFILE%\.claudiorillo\build"
if not exist "%ENV%\ready.txt" (
  echo Abre antes Jugar.bat una vez / Run Jugar.bat once first
  pause
  exit /b 1
)
"%ENV%\Scripts\python.exe" -m pip install --disable-pip-version-check pyinstaller
"%ENV%\Scripts\python.exe" -m PyInstaller --noconfirm --onefile --windowed --name Claudiorillo --paths "%~dp0..\.." --add-binary "%~dp0..\..\common\SDL3.dll;common" --add-binary "%~dp0..\..\common\opus.dll;common" --add-data "%~dp0claudiorillo\fonts;claudiorillo/fonts" --add-data "%~dp0claudiorillo\modos;claudiorillo/modos" --add-data "%~dp0claudiorillo\palabras;claudiorillo/palabras" --add-data "%~dp0claudiorillo\frases;claudiorillo/frases" --workpath "%OUT%" --specpath "%OUT%" --distpath "%~dp0dist" main.py
pause
