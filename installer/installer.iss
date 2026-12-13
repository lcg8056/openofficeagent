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
#define MyAppVersion "1.0.17"
#define MyAppPublisher "智办团队"
#define MyAppExeName "智办.exe"
#define MyAppAssocName MyAppName + " 工作台"

[Setup]
; 应用基本信息
AppId={{8E2B1C4A-5F3D-4A9E-B7C6-2D1E0F3A9B84}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppPublisher={#MyAppPublisher}
DefaultDirName={localappdata}\Programs\智办
DefaultGroupName={#MyAppName}
; 用户可以选择安装位置，也可直接默认
DisableProgramGroupPage=yes
; 中文界面（跟随系统语言）
LanguageDetectionMethod=uilanguage
; 2026-12-11 用户拍板：低权限用户目录安装，使退出后的增量升级器日常即可静默替换自身文件。
; 旧版 admin + {autopf} 会让主程序非管理员运行时写不进安装目录，静默自更新不可用。
; 老用户原地升级需一次性引导器提权（本版未实现，见 v1.0.15.json unverified）。
PrivilegesRequired=lowest
; 🔴 2026-12-11 发包前修复：老用户从 1.0.14（Program Files + admin）升级时，
; Inno 默认 UsePreviousAppDir=yes 会沿用旧目录，与本版 lowest 冲突 → 写入失败/半装。
; 显式关掉，让 1.0.15 落到新的用户目录；旧 Program Files 副本需用户手动卸载。
UsePreviousAppDir=no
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
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"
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
; 2026-12-11：个人历史数据存储目录改为【自动选择默认值】，不再让用户做选择题。
; 只写这一条注册表值，Install 阶段不创建该目录、不写入任何用户数据；
; 运行时 core.user_data 读取它作为用户数据根目录（优先级低于 OOA_USER_DATA_DIR）。
; 需要自定义目录的高级用户仍可在安装后用 OOA_USER_DATA_DIR 环境变量覆盖。
; 卸载时 HKA(HKCU) 这条会被 Inno Setup 自动移除；用户数据目录本身保留不删。
Root: HKCU; Subkey: "Software\智办"; ValueType: string; ValueName: "UserDataDir"; ValueData: "{code:GetUserDataDir}"; Check: ShouldWriteUserDataDir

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
  - 禁止把数据目录指到程序安装目录（升级/卸载会误删）。
  - 不搬迁任何已有数据；老用户的数据仍在原处，需自己决定是否迁移。 }

var
  ChosenDataDir: String;
  PrereqWarnings: String;

{ 微软官方 VC++ 2015-2022 x64 运行库直链（2026-12-11 验证 200）。
  2026-12-11 起预检只写一条不改变安装结果的提示：不再让用户做“是/否”选择题，
  不静默下载/安装、不打开浏览器、不中断安装；高级用户可自行按提示地址补装。 }
const
  VC_REDIST_URL = 'https://aka.ms/vs/17/release/vc_redist.x64.exe';

{ 系统盘盘符，如 'C:' }
function SystemDriveLetter(): String;
begin
  Result := Uppercase(Copy(ExpandConstant('{win}'), 1, 2));
end;

{ 探测第一个存在且非系统盘的数据盘；没有则返回空串 }
function FindNonSystemDrive(): String;
var
  Drive: Char;
  DriveCode: Integer;
  RootPath, SysDrive: String;
begin
  Result := '';
  SysDrive := SystemDriveLetter();
  for DriveCode := Ord('D') to Ord('Z') do
  begin
    Drive := Chr(DriveCode);
    RootPath := Uppercase(Drive + ':\');
    if (RootPath <> SysDrive) and DirExists(RootPath) then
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

{ 2026-12-11 发包前修复：已存在 UserDataDir 时只读不覆盖。
  旧实现每次安装/修复都写默认值，用户自定义过数据目录时会被切到新空目录，
  账号/配置/历史/异常退出证据都会"消失"（文件还在旧路径，程序不再读）。 }
function ShouldWriteUserDataDir(): Boolean;
var
  Existing: String;
begin
  Result := not RegQueryStringValue(HKCU, 'Software\智办', 'UserDataDir', Existing);
end;

{ 2026-12-11：不再创建数据目录选择页；运行时用 DefaultDataDir() 自动落位。
  高级用户可在安装后设置 OOA_USER_DATA_DIR 环境变量覆盖，无需重装。 }
procedure InitializeWizard;
begin
  ChosenDataDir := DefaultDataDir();
end;

{ 把预检提示追加到“准备安装”页的清单里；不弹窗、不做选择题、不中断安装。 }
function UpdateReadyMemo(Space, NewLine, MemoUserInfoInfo, MemoDirInfo, MemoTypeInfo,
  MemoComponentsInfo, MemoGroupInfo, MemoTasksInfo: String): String;
var
  S: String;
begin
  S := MemoDirInfo + NewLine + MemoTypeInfo + NewLine +
       MemoComponentsInfo + NewLine + MemoGroupInfo + NewLine + MemoTasksInfo;
  if PrereqWarnings <> '' then
    S := S + NewLine + '环境与依赖提示（不影响继续安装）：' + NewLine +
         Space + PrereqWarnings;
  Result := S;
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

  { 2026-12-11：预检不再打断安装。低版本系统/缺 VC 运行库只写“准备安装”页提示（见 UpdateReadyMemo），
    不再让用户做“是否继续”选择题；不打开浏览器、不中断安装。 }
  PrereqWarnings := '';
  if (Build > 0) and (Build < 17763) then
    PrereqWarnings := PrereqWarnings +
      '注意：本软件基于 Qt 6.12，建议 Windows 10 1809 或更高版本；当前系统版本过低，内置浏览器可能打不开网页。' + #13#10;

  if not HasVCRuntime() then
    PrereqWarnings := PrereqWarnings +
      '注意：未检测到 Visual C++ 2015-2022 运行库，浏览器组件可能不可用。官方下载地址：' + VC_REDIST_URL + #13#10;

  { 视频站点缺 H.264 时，顶栏「浏览器」按钮按 Chrome / Edge / 系统默认回退；
    这里不静默下载、不修改系统浏览器设置。 }
end;
