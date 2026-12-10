; ============================================================================
; 智办 一键安装包 —— Inno Setup 脚本
; ============================================================================
; 生成标准 Windows 安装向导（“下一步 → 下一步 → 安装 → 完成”），
; 用户全程只需要点按钮，不需要接触命令行。
;
; 使用方式：
;   1. 先构建 PyInstaller 产物（见 installer\ooa.spec）
;      -> python -m PyInstaller installer\ooa.spec --noconfirm
;      -> python installer\stage_private_core.py
;   2. 安装 Inno Setup 6（jrsoftware/issrc）
;   3. 命令行编译：
;      ISCC.exe installer\installer.iss
;    或在 Inno Setup IDE 中打开本文件直接编译
;   4. 产物：installer\Output\智办-Setup-x.x.x.exe
;
; 🔴 开机自启恒禁：这里不写 {userstartup}/{commonstartup}，也不在安装后自动拉起后台。
;    安装包只放桌面快捷方式（用户勾选）和开始菜单入口；真人显式启动才运行。
; ============================================================================

#define MyAppName "智办"
#define MyAppShortName "智办"
#define MyAppVersion "1.0.11"
#define MyAppPublisher "智办团队"
#define MyAppExeName "智办.exe"
#define MyAppAssocName MyAppName + " 工作台"

[Setup]
; 应用基本信息
AppId={{8E2B1C4A-5F3D-4A9E-B7C6-2D1E0F3A9B84}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppPublisher={#MyAppPublisher}
DefaultDirName={autopf}\智办
DefaultGroupName={#MyAppName}
; 用户可以选择安装位置，也可直接默认
DisableProgramGroupPage=yes
; 中文界面（跟随系统语言）
LanguageDetectionMethod=uilanguage
; 安装到 Program Files 需要管理员权限；F12 全局热键在管理员窗口下也需要同等级权限。
PrivilegesRequired=admin
; 安装包信息
OutputDir=Output
OutputBaseFilename=智办-Setup-{#MyAppVersion}
SetupIconFile=..\ui\icons\oab.ico
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
; 允许用户用“下一步/下一步/安装/完成”完成安装
DisableDirPage=no
DisableReadyPage=no
UninstallDisplayIcon={app}\{#MyAppExeName}
; 不要求重启
RestartIfNeededByRun=no

[Languages]
Name: "chinesesimplified"; MessagesFile: "compiler:Languages\ChineseSimplified.isl"
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"; Flags: unchecked
; 🔴 不创建开机自启任务；开始菜单入口由 [Icons] 固定提供，不放进可选任务。

[Files]
; PyInstaller 打包产物（目录模式；含外置 private-core）
Source: "..\dist\智办\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs
; 一键环境搭建器（用户后续主动补装依赖/模型）
Source: "..\dist\setup_environment.exe"; DestDir: "{app}"; Flags: ignoreversion
; 🔴 2026-12-10 用户文档白名单：不再整目录收录 ..\docs\*。
; docs 里的 ARCH-REVIEW / BACKUP-ARCHITECTURE / CAPACITY-* / CHANGESET /
; COMPLIANCE-REDLINES 等是内部评审与运维资料，绝不装给用户。
; 本清单与 installer\packaging_rules.py::USER_DOC_WHITELIST 同源，回归脚本校验一致性。
Source: "..\docs\quickstart.md"; DestDir: "{app}\docs"; Flags: ignoreversion
Source: "..\docs\features.md"; DestDir: "{app}\docs"; Flags: ignoreversion
Source: "..\docs\faq.md"; DestDir: "{app}\docs"; Flags: ignoreversion
Source: "..\docs\index.md"; DestDir: "{app}\docs"; Flags: ignoreversion
Source: "..\docs\architecture.md"; DestDir: "{app}\docs"; Flags: ignoreversion
Source: "..\docs\plugin-development.md"; DestDir: "{app}\docs"; Flags: ignoreversion
Source: "..\docs\market.md"; DestDir: "{app}\docs"; Flags: ignoreversion
Source: "..\docs\community.md"; DestDir: "{app}\docs"; Flags: ignoreversion
Source: "..\docs\WHITEPAPER.md"; DestDir: "{app}\docs"; Flags: ignoreversion
Source: "..\docs\browser-automation-kit.md"; DestDir: "{app}\docs"; Flags: ignoreversion
Source: "..\docs\task-blueprint.md"; DestDir: "{app}\docs"; Flags: ignoreversion
; quickstart 目录只带首次使用必须的两份（按白名单，不含 .bak 备份）
Source: "..\docs\quickstart\first-run.md"; DestDir: "{app}\docs\quickstart"; Flags: ignoreversion
Source: "..\docs\quickstart\one-click-install.md"; DestDir: "{app}\docs\quickstart"; Flags: ignoreversion
Source: "..\docs\quickstart\data-location.md"; DestDir: "{app}\docs\quickstart"; Flags: ignoreversion
Source: "..\README.md"; DestDir: "{app}"; Flags: ignoreversion
Source: "..\LICENSE"; DestDir: "{app}"; Flags: ignoreversion
Source: "..\RELEASE_NOTES.md"; DestDir: "{app}"; Flags: ignoreversion

[Icons]
Name: "{group}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"
Name: "{group}\环境搭建工具"; Filename: "{app}\setup_environment.exe"
Name: "{autodesktop}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"; Tasks: desktopicon

[Registry]
; 文件关联：.abtask -> 智办
Root: HKA; Subkey: "Software\Classes\{#MyAppAssocName}\DefaultIcon"; ValueType: string; ValueName: ""; ValueData: "{app}\{#MyAppExeName},0"
Root: HKA; Subkey: "Software\Classes\{#MyAppAssocName}\shell\open\command"; ValueType: string; ValueName: ""; ValueData: """{app}\{#MyAppExeName}"" ""%1"""
; 🔴 2026-12-10：安装时让用户选择的【个人历史数据存储目录】。
; 只写这一条注册表值，Install 阶段不创建该目录、不写入任何用户数据；
; 运行时 core.user_data 读取它作为用户数据根目录（优先级低于 OOA_USER_DATA_DIR）。
; 卸载时 HKA(HKCU) 这条会被 Inno Setup 自动移除；用户数据目录本身保留不删。
Root: HKCU; Subkey: "Software\智办"; ValueType: string; ValueName: "UserDataDir"; ValueData: "{code:GetUserDataDir}"

[Run]
; 安装完成后给出“立即启动”勾选，但不静默后台运行、不注册自启。
Filename: "{app}\{#MyAppExeName}"; Description: "{cm:LaunchProgram,{#StringChange(MyAppName, '&', '&&')}}"; Flags: nowait postinstall skipifsilent

[UninstallDelete]
; 清理安装目录下的运行日志；用户数据目录保留，不擅自删除。
Type: filesandordirs; Name: "{app}\logs"

[Code]
{ 🔴 2026-12-10 用户数据与程序分离：安装时让用户选择个人历史数据存储目录。
  设计红线：
  - 默认值优先非系统盘（D/E/...），避免 C 盘空间不足；找不到才回退 LOCALAPPDATA 并明示。
  - Install 阶段只写注册表一条路径，绝不创建目录、绝不写入任何用户数据。
  - 禁止把数据目录指到程序安装目录 {app}（升级/卸载会误删）。
  - 不搬迁任何已有数据；老用户的数据仍在原处，需自己决定是否迁移。 }

var
  DataDirPage: TInputDirWizardPage;
  ChosenDataDir: String;

{ 系统盘盘符，如 'C:' }
function SystemDriveLetter(): String;
begin
  Result := Uppercase(Copy(ExpandConstant('{win}'), 1, 2));
end;

{ 探测第一个存在且非系统盘的数据盘；没有则返回空串 }
function FindNonSystemDrive(): String;
var
  Drive: Char;
  RootPath, SysDrive: String;
begin
  Result := '';
  SysDrive := SystemDriveLetter();
  for Drive := 'D' to 'Z' do
  begin
    RootPath := Uppercase(Drive + ':\');
    if (RootPath <> SysDrive) and DirectoryExists(RootPath) then
    begin
      Result := RootPath;
      Exit;
    end;
  end;
end;

{ 默认数据目录：优先非系统盘 <盘>:\智办数据；否则 LOCALAPPDATA\智办\data }
function DefaultDataDir(): String;
var
  DriveRoot: String;
begin
  DriveRoot := FindNonSystemDrive();
  if DriveRoot <> '' then
    Result := DriveRoot + '智办数据'
  else
    Result := ExpandConstant('{localappdata}\智办\data');
end;

{ 供 [Registry] 取值：安装阶段返回用户选择的目录 }
function GetUserDataDir(Param: String): String;
begin
  if ChosenDataDir <> '' then
    Result := ChosenDataDir
  else
    Result := DefaultDataDir();
end;

{ 校验：不允许把数据目录放进程序安装目录（纯字符串前缀判断，保持简单可编译） }
function IsInsideAppDir(Dir: String): Boolean;
var
  AppPath, CheckPath: String;
begin
  Result := False;
  AppPath := AddBackslash(Uppercase(ExpandConstant('{app}')));
  CheckPath := AddBackslash(Uppercase(Trim(Dir)));
  if Pos(AppPath, CheckPath) = 1 then
    Result := True;
end;

procedure InitializeWizard;
var
  DefaultDir: String;
  DriveRoot: String;
  Hint: String;
begin
  DefaultDir := DefaultDataDir();
  DriveRoot := FindNonSystemDrive();
  if DriveRoot <> '' then
    Hint := '推荐：' + DefaultDir + '（已检测到非系统盘 ' + DriveRoot + '，可避免 C 盘空间不足）。'
  else
    Hint := '未检测到非系统盘，默认使用 ' + DefaultDir + '（在 C 盘）。如 C 盘空间紧张，请手动改成其它盘的目录。';

  DataDirPage := CreateInputDirPage(wpSelectDir,
    '选择个人数据存储位置',
    '你的历史对话、记忆、登录状态等个人文件将保存在这里。',
    '这只是数据目录，不是程序安装目录；安装时不会创建它、也不会写入任何数据。' + #13#10 + Hint,
    False, '');
  DataDirPage.Add('个人数据目录：');
  DataDirPage.Values[0] := DefaultDir;
  ChosenDataDir := DefaultDir;
end;

function NextButtonClick(CurPageID: Integer): Boolean;
var
  D: String;
begin
  Result := True;
  if CurPageID = DataDirPage.ID then
  begin
    D := Trim(DataDirPage.Values[0]);
    if D = '' then
    begin
      MsgBox('请填写个人数据目录，或保持默认值。', mbError, MB_OK);
      Result := False;
      Exit;
    end;
    if IsInsideAppDir(D) then
    begin
      MsgBox('个人数据目录不能放在程序安装目录里，否则升级或卸载时可能误删你的数据。' + #13#10 +
             '请选择其它目录（建议非系统盘）。', mbError, MB_OK);
      Result := False;
      Exit;
    end;
    ChosenDataDir := D;
  end;
end;

{ 2026-12-07 浏览器兼容性预检（只读，不静默安装/修改系统）。
  Qt 6.12 官方最低 Windows 10 1809 (build 17763)。
  老系统上 WebEngine 会出各种“网页打不开”，与其装完再猜，不如安装时如实告知。 }

function CurrentBuildNumber(): Integer;
var
  V: String;
begin
  Result := 0;
  if RegQueryStringValue(HKLM, 'SOFTWARE\Microsoft\Windows NT\CurrentVersion',
                         'CurrentBuild', V) then
    Result := StrToIntDef(V, 0);
end;

function HasVCRuntime(): Boolean;
begin
  Result := FileExists(ExpandConstant('{sys}\msvcp140.dll')) and
            FileExists(ExpandConstant('{sys}\vcruntime140.dll')) and
            FileExists(ExpandConstant('{sys}\vcruntime140_1.dll'));
end;

function InitializeSetup(): Boolean;
var
  Build: Integer;
begin
  Result := True;
  Build := CurrentBuildNumber();

  if (Build > 0) and (Build < 17763) then
  begin
    if MsgBox('本软件基于 Qt 6.12，官方要求 Windows 10 1809 或更高版本。' + #13#10 +
              '当前系统版本过低，内置浏览器可能出现网页打不开、组件无法初始化。' + #13#10 +
              #13#10 +
              '建议升级系统后安装。仍要继续安装吗？',
              mbConfirmation, MB_YESNO) = IDNO then
      Result := False;
  end;

  if Result and (not HasVCRuntime()) then
  begin
    if MsgBox('未检测到 Visual C++ 2015-2022 运行库。' + #13#10 +
              '缺少它会导致浏览器组件与部分功能无法启动。' + #13#10 +
              '请先安装微软官方 VC_redist.x64.exe，再安装本软件。' + #13#10 +
              #13#10 +
              '仍要继续安装吗？',
              mbConfirmation, MB_YESNO) = IDNO then
      Result := False;
  end;

  { 视频站点缺 H.264 时，顶栏「浏览器」按钮按 Chrome / Edge / 系统默认回退；
    这里不静默下载、不修改系统浏览器设置。 }
end;
