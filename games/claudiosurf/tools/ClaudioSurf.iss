; The portable version as one file: it unpacks the game into a folder of your choice. It needs no administrator, writes
; nothing outside that folder and leaves no uninstaller. tools\portable.py calls this with Inno Setup 6.
#ifndef Version
  #error Start "Build portable.bat" instead: it prepares the files and gives the version
#endif

[Setup]
AppName=ClaudioSurf
AppVersion={#Version}
AppPublisher=ClaudioSurf
DefaultDirName={src}\ClaudioSurf
DisableDirPage=no
DisableProgramGroupPage=yes
DirExistsWarning=no
AppendDefaultDirName=yes
UsePreviousAppDir=no
PrivilegesRequired=lowest
Uninstallable=no
CreateUninstallRegKey=no
#if Ver >= 0x06030000
ArchitecturesAllowed=x64compatible
#else
ArchitecturesAllowed=x64
#endif
WizardStyle=modern
SetupIconFile={#Source}\ClaudioSurf.ico
Compression=lzma2/max
SolidCompression=yes
OutputDir={#Out}
OutputBaseFilename=ClaudioSurf-{#Version}-portable

[Messages]
SetupAppTitle=ClaudioSurf
SetupWindowTitle=ClaudioSurf {#Version}, portable
SelectDirLabel3=The game, your songs and your scores will all be in this folder. You can move it later, also to a USB stick.

[InstallDelete]
Type: filesandordirs; Name: "{app}\beatit"
Type: filesandordirs; Name: "{app}\python"

[Files]
Source: "{#Source}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Run]
Filename: "{app}\ClaudioSurf.exe"; Description: "Play ClaudioSurf"; Flags: nowait postinstall skipifsilent
