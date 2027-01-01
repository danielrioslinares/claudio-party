@echo off
rem Abre ClaudioWars con el motor Godot de esta misma carpeta
set "GODOT=%~dp0godot\Godot_v4.8-stable_win64.exe"
if not exist "%GODOT%" goto falta
rem La primera vez Godot tiene que leer el proyecto antes de poder jugarlo
if not exist "%~dp0juego\.godot\global_script_class_cache.cfg" start "" /wait "%GODOT%" --headless --path "%~dp0juego" --import
start "" "%GODOT%" --path "%~dp0juego"
exit /b
:falta
echo Falta el motor Godot en la carpeta "godot".
echo Abre una vez "Claudio Party.pyw" y elige ClaudioWars: lo copia aqui.
pause
