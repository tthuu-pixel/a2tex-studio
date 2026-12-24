; Bộ cài A2Tex-Studio: cài cho người dùng hiện tại, không cần quyền quản trị.
; Dữ liệu người dùng ở %APPDATA%\A2Tex-Studio-Public, bộ cài và bộ gỡ đều không đụng tới.

[Setup]
AppId=A2TexStudio.Public
AppName=A2Tex-Studio
AppVersion={#PhienBan}
AppPublisher=Trương Trọng Hữu
AppPublisherURL=https://github.com/tthuu-pixel/a2tex-studio
DefaultDirName={localappdata}\Programs\A2Tex-Studio
DisableDirPage=yes
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
OutputDir=..\dist
OutputBaseFilename=A2Tex-Studio-Setup-{#PhienBan}
SetupIconFile=..\studio\tainguyen\icon.ico
UninstallDisplayIcon={app}\icon.ico
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
CloseApplications=force
RestartApplications=no

[Tasks]
Name: bieutuong; Description: "Tạo biểu tượng trên màn hình"

[InstallDelete]
Type: filesandordirs; Name: "{app}\app"
Type: filesandordirs; Name: "{app}\app-moi"
Type: filesandordirs; Name: "{app}\app-cu"
Type: filesandordirs; Name: "{app}\python"
Type: files; Name: "{app}\ban-loi.txt"

[Files]
Source: "..\dist\goi\*"; DestDir: "{app}"; Flags: recursesubdirs ignoreversion

[Icons]
Name: "{autoprograms}\A2Tex-Studio"; Filename: "{app}\python\pythonw.exe"; Parameters: """{app}\khoi-dong.py"""; WorkingDir: "{app}"; IconFilename: "{app}\icon.ico"; AppUserModelID: "A2TexStudio.Public"
Name: "{autodesktop}\A2Tex-Studio"; Filename: "{app}\python\pythonw.exe"; Parameters: """{app}\khoi-dong.py"""; WorkingDir: "{app}"; IconFilename: "{app}\icon.ico"; AppUserModelID: "A2TexStudio.Public"; Tasks: bieutuong

[Run]
Filename: "{app}\python\pythonw.exe"; Parameters: """{app}\khoi-dong.py"""; WorkingDir: "{app}"; Description: "Mở A2Tex-Studio"; Flags: nowait postinstall skipifsilent
Filename: "{app}\python\pythonw.exe"; Parameters: """{app}\khoi-dong.py"""; WorkingDir: "{app}"; Flags: nowait; Check: CanMoLai

[UninstallDelete]
Type: filesandordirs; Name: "{app}"

[Code]
{ App tự cập nhật gọi bộ cài với /SILENT /MOLAI=1 }
function CanMoLai: Boolean;
begin
  Result := ExpandConstant('{param:MOLAI|0}') = '1';
end;
