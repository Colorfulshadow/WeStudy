; WeStudy 的 Windows 安装程序（Inno Setup 6.3 以上）。
; 一般不直接编译它，用 node packaging/build.mjs（先打包主程序，再调用这里）。
; 单独编译：ISCC /DAppVersion=0.1.0 packaging\windows\westudy.iss
;
; 静默安装：WeStudy-Setup-x.y.z.exe /VERYSILENT /DATADIR="D:\WeStudy 数据"
; ChineseSimplified.isl 是 Inno Setup 仓库里的非官方简体中文翻译（官方安装包不带），原样放在旁边。

#ifndef AppVersion
  #define AppVersion "0.0.0"
#endif
#define AppName "WeStudy"
#define AppExe "WeStudy.exe"
; WeStudy.exe 运行时一直占着这个名字（server/westudy/desktop.py 里的 MUTEX_NAME），
; 安装和卸载前靠它发现程序还开着
#define AppMutexName "WeStudyDesktop"
#define RunKey "Software\Microsoft\Windows\CurrentVersion\Run"

[Setup]
AppId={{6E3B5A52-7C1D-4B7E-9A41-2F0D8C5E7B19}
AppName={#AppName}
AppVersion={#AppVersion}
AppVerName={#AppName} {#AppVersion}
AppPublisher=WeStudy
DefaultDirName={autopf}\{#AppName}
DisableProgramGroupPage=yes
; 装在当前用户名下，不需要管理员权限
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0
AppMutex={#AppMutexName}
OutputDir=..\out
OutputBaseFilename=WeStudy-Setup-{#AppVersion}
SetupIconFile=..\out\westudy.ico
UninstallDisplayIcon={app}\{#AppExe}
UninstallDisplayName={#AppName}
Compression=lzma2
SolidCompression=yes
WizardStyle=modern

[Languages]
Name: "chs"; MessagesFile: "ChineseSimplified.isl"

[CustomMessages]
DataPageCaption=数据放在哪
DataPageDescription=课程视频、整理出来的内容和做题记录都存在这个文件夹里
DataPageSubCaption=视频很占空间，建议放在空间大的硬盘上。以后覆盖安装新版本时，这个位置不变。
ReadyDataDir=数据目录：
DesktopIcon=在桌面上放一个图标
LaunchNow=现在打开 WeStudy
KeptData=WeStudy 已经卸载。%n%n你的课程数据没有删除，还在这里：%n%1%n%n不再需要的话，可以自己删掉这个文件夹。

[Tasks]
Name: "desktopicon"; Description: "{cm:DesktopIcon}"; Flags: unchecked

[Files]
Source: "..\out\dist\WeStudy\*"; DestDir: "{app}"; Flags: recursesubdirs createallsubdirs ignoreversion

[InstallDelete]
; 覆盖安装：先清掉上一版的程序文件，免得新版本里已经没有的文件留下来
Type: filesandordirs; Name: "{app}\_internal"

[Icons]
Name: "{autoprograms}\{#AppName}"; Filename: "{app}\{#AppExe}"
Name: "{autodesktop}\{#AppName}"; Filename: "{app}\{#AppExe}"; Tasks: desktopicon

[Run]
Filename: "{app}\{#AppExe}"; Description: "{cm:LaunchNow}"; Flags: nowait postinstall skipifsilent

[UninstallDelete]
Type: files; Name: "{app}\data-dir.txt"
; 本地模型和它们的运行环境装在这台电脑的程序数据目录里（不在用户选的数据目录里），
; 是可以重新下载的东西，卸载时一起删掉
Type: filesandordirs; Name: "{localappdata}\WeStudy\runtimes"
Type: filesandordirs; Name: "{localappdata}\WeStudy\models"

[Code]
var
  DataPage: TInputDirWizardPage;
  KeptData: String;

{ 静默安装时可以用 /DATADIR="…" 指定数据目录 }
function DataDirParam(): String;
begin
  Result := ExpandConstant('{param:DATADIR|}');
end;

procedure InitializeWizard();
begin
  DataPage := CreateInputDirPage(wpSelectDir,
    CustomMessage('DataPageCaption'), CustomMessage('DataPageDescription'),
    CustomMessage('DataPageSubCaption'), False, '');
  DataPage.Add('');
  DataPage.Values[0] := ExpandConstant('{localappdata}\WeStudy');
end;

{ 覆盖安装（安装目录里已经有 data-dir.txt）：数据目录不动 }
function KeepsDataDir(): Boolean;
begin
  Result := (DataDirParam() = '') and FileExists(AddBackslash(WizardDirValue()) + 'data-dir.txt');
end;

{ 这次安装要记下的数据目录；保留原来的那个时是空的 }
function NewDataDir(): String;
begin
  Result := DataDirParam();
  if (Result = '') and not KeepsDataDir() then
    Result := DataPage.Values[0];
end;

function ShouldSkipPage(PageID: Integer): Boolean;
begin
  Result := (PageID = DataPage.ID) and ((DataDirParam() <> '') or KeepsDataDir());
end;

{ “准备安装”那一页除了安装位置，也列出数据目录 }
function UpdateReadyMemo(Space, NewLine, MemoUserInfoInfo, MemoDirInfo, MemoTypeInfo,
  MemoComponentsInfo, MemoGroupInfo, MemoTasksInfo: String): String;
begin
  Result := MemoDirInfo;
  if NewDataDir() <> '' then
    Result := Result + NewLine + NewLine + CustomMessage('ReadyDataDir') + NewLine + Space + NewDataDir();
  if MemoTasksInfo <> '' then
    Result := Result + NewLine + NewLine + MemoTasksInfo;
end;

{ 程序启动时读安装目录里的 data-dir.txt（带 BOM 的 UTF-8，路径里可以有中文） }
procedure CurStepChanged(CurStep: TSetupStep);
var
  Chosen: String;
  Lines: TArrayOfString;
begin
  if CurStep <> ssPostInstall then
    Exit;
  Chosen := NewDataDir();
  if Chosen = '' then
    Exit;
  ForceDirectories(Chosen);
  SetArrayLength(Lines, 1);
  Lines[0] := Chosen;
  SaveStringsToUTF8File(ExpandConstant('{app}\data-dir.txt'), Lines, False);
end;

function InitializeUninstall(): Boolean;
var
  Lines: TArrayOfString;
begin
  KeptData := '';
  if LoadStringsFromFile(ExpandConstant('{app}\data-dir.txt'), Lines) and (GetArrayLength(Lines) > 0) then
    KeptData := Trim(Lines[0]);
  Result := True;
end;

procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
begin
  { 托盘菜单里“开机启动”写的那一项 }
  if CurUninstallStep = usUninstall then
    RegDeleteValue(HKEY_CURRENT_USER, '{#RunKey}', '{#AppName}');
  { 数据是用户的，卸载不删，告诉他在哪 }
  if (CurUninstallStep = usPostUninstall) and (KeptData <> '') and not UninstallSilent() then
    MsgBox(FmtMessage(CustomMessage('KeptData'), [KeptData]), mbInformation, MB_OK);
end;
