@echo off
rem Crea ClaudioWars.exe: un solo archivo con el juego entero, para compartir.
setlocal
title ClaudioWars: crear el .exe
set "BASE=%~dp0"
set "GODOT=%BASE%godot\Godot_v4.8-stable_win64_console.exe"
set "SALIDA=%BASE%ClaudioWars.exe"
set "NUEVO=%BASE%godot\ClaudioWars-nuevo.exe"
rem Godot guarda aqui sus datos solo mientras dura este .bat: no toca nada fuera de la carpeta.
set "APPDATA=%BASE%godot\datos"
set "PLANTILLAS=%APPDATA%\Godot\export_templates\4.8.stable"
set "PLANTILLA=%PLANTILLAS%\windows_release_x86_64.exe"
set "TROZO=%PLANTILLAS%\descarga.tmp"
set "SHA=582330ED96D4981BC408E6DB5CF2C46033C5E46C43254F229A6AB1EE1711F9EB"
set "URL=https://github.com/godotengine/godot/releases/download/4.8-stable/Godot_v4.8-stable_export_templates.tpz"

if not exist "%GODOT%" goto sin_godot
if not exist "%BASE%juego\project.godot" goto sin_juego
if exist "%PLANTILLA%" goto exportar

echo Solo la primera vez: descargo la pieza oficial de Godot para Windows (36 MB)...
if not exist "%PLANTILLAS%" mkdir "%PLANTILLAS%"
rem El paquete oficial ocupa 1,3 GB. Solo se baja el tramo con la plantilla de Windows.
"%SystemRoot%\System32\curl.exe" -L --fail --retry 3 -r 1313683759-1351034594 -o "%TROZO%" "%URL%"
if errorlevel 1 goto sin_descarga
powershell -NoProfile -Command "$ErrorActionPreference='Stop'; $i=[IO.File]::OpenRead($env:TROZO); $d=New-Object IO.Compression.DeflateStream($i,[IO.Compression.CompressionMode]::Decompress); $o=[IO.File]::Create($env:PLANTILLA+'.tmp'); $d.CopyTo($o); $o.Close(); $d.Close(); $f=[IO.File]::OpenRead($env:PLANTILLA+'.tmp'); $h=[BitConverter]::ToString([Security.Cryptography.SHA256]::Create().ComputeHash($f)).Replace('-',''); $f.Close(); if($h -ne $env:SHA){exit 1}"
if errorlevel 1 goto mala_descarga
move /y "%PLANTILLA%.tmp" "%PLANTILLA%" >nul
del "%TROZO%"

:exportar
echo Creando el .exe. Tarda alrededor de un minuto...
if exist "%NUEVO%" del "%NUEVO%"
"%GODOT%" --headless --path "%BASE%juego" --export-release "Windows" "%NUEVO%"
if errorlevel 1 goto sin_exe
if not exist "%NUEVO%" goto sin_exe
move /y "%NUEVO%" "%SALIDA%" >nul
if errorlevel 1 goto abierto
echo.
echo LISTO: %SALIDA%
echo Comparte solo ese archivo. Tus amigos no tienen que instalar nada.
if not defined SIN_PAUSA explorer /select,"%SALIDA%"
goto fin

:sin_godot
echo ERROR: no encuentro Godot en la carpeta "godot".
goto mal
:sin_juego
echo ERROR: no encuentro la carpeta "juego".
goto mal
:sin_descarga
echo ERROR: la descarga ha fallado. Comprueba tu conexion y vuelve a abrir este .bat.
goto mal
:mala_descarga
echo ERROR: la descarga no coincide con la oficial y no la uso. Vuelve a abrir este .bat.
goto mal
:sin_exe
echo ERROR: Godot no ha podido crear el .exe. Manda a Claude una captura de esta ventana.
goto mal
:abierto
echo ERROR: no puedo reemplazar ClaudioWars.exe. Cierra el juego y vuelve a abrir este .bat.
:mal
set "FALLO=1"
:fin
if not defined SIN_PAUSA pause
if defined FALLO exit /b 1
exit /b 0
