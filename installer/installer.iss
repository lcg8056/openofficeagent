; ============================================================================
; 智办 一键安装包 —— Inno Setup 脚本
; ============================================================================
; 个人网页效率工作台：生成标准 Windows 安装向导（"下一步 → 下一步 → 安装 → 完成"），
; 用户全程只需要点按钮，不需要接触命令行。
;
; 使用方式：
;   1. 先构建 PyInstaller 产物（见 installer\ooa.spec）
;      -> python -m PyInstaller installer\ooa.spec --noconfirm
;   2. 下载 Inno Setup 6（开源：jrsoftware/issrc）并安装
;   3. 命令行编译：
;      ISCC.exe installer\installer.iss
;    或在 Inno Setup IDE 中打开本文件直接"编译"
;   4. 产物：installer\Output\智办-Setup-x.x.x.exe
;
; 安装器流程（全部图形化，零命令行）：
;   向导页 -> 选择安装位置 -> 安装 -> 完成
; 🔴 本地大模型不随安装静默下载/安装；用户可在软件内「设置 > 本地模型」主动触发，
;    或在开始菜单手动打开「环境搭建工具」。安装器绝不替用户点 UAC 确认。
; ============================================================================

#define MyAppName "智办"
#define MyAppShortName "智办"
#define MyAppVersion "1.0.3"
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
; 需要管理员权限（安装到 Program Files、注册 Ollama 服务等）
PrivilegesRequired=admin
; 安装包信息（智办 品牌命名）
OutputDir=Output
OutputBaseFilename=智办-Setup-{#MyAppVersion}
SetupIconFile=..\ui\icons\oab.ico
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
; 允许用户用"下一步/下一步/安装/完成"四步完成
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
; 🔴 禁止开机自启：不再提供任何"随系统启动"任务，也不得创建 {userstartup}/{commonstartup}
;    快捷方式或写注册表 Run 键。软件只在用户主动打开时运行。
; 🔴 本地模型与增强包一律不进安装时自动任务：用户后续主动触发，安装器不静默安装。

[Files]
; PyInstaller 打包产物（目录模式）
Source: "..\dist\智办\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs
; 一键环境搭建器（用于后续补装依赖/模型）
Source: "..\dist\setup_environment.exe"; DestDir: "{app}"; Flags: ignoreversion
; 安装说明与仓库文档
Source: "..\docs\*"; DestDir: "{app}\docs"; Flags: ignoreversion recursesubdirs createallsubdirs
Source: "..\README.md"; DestDir: "{app}"; Flags: ignoreversion
Source: "..\LICENSE"; DestDir: "{app}"; Flags: ignoreversion
Source: "..\RELEASE_NOTES.md"; DestDir: "{app}"; Flags: ignoreversion

[Icons]
Name: "{group}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"
Name: "{group}\环境搭建工具"; Filename: "{app}\setup_environment.exe"
Name: "{autodesktop}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"; Tasks: desktopicon
; 🔴 2026-12-08 用户拍板：删除启动文件夹快捷方式，绝不开机自启。
; 开始菜单快捷方式（上方 {group} 两项）仍无条件创建，仅供用户手动启动。

[Registry]
; 文件关联：.abtask -> 智办
Root: HKA; Subkey: "Software\Classes\{#MyAppAssocName}\DefaultIcon"; ValueType: string; ValueName: ""; ValueData: "{app}\{#MyAppExeName},0"
Root: HKA; Subkey: "Software\Classes\{#MyAppAssocName}\shell\open\command"; ValueType: string; ValueName: ""; ValueData: """{app}\{#MyAppExeName}"" ""%1"""

[Run]
; 安装完成后自动启动（默认勾选，用户取消也行）
Filename: "{app}\{#MyAppExeName}"; Description: "{cm:LaunchProgram,{#StringChange(MyAppName, '&', '&&')}}"; Flags: nowait postinstall skipifsilent
; 本地模型/增强包不在安装后自动运行：需用户主动打开「环境搭建工具」或在软件内触发。

[UninstallDelete]
; 清理运行时数据（默认保留用户数据目录 ~\.openofficeagent）
Type: filesandordirs; Name: "{app}\logs"

[Code]
{ 2026-12-07 浏览器兼容性预检（只读，不静默安装/修改系统）。
  Qt 6.12 官方最低 Windows 10 1809 (build 17763)。
  老系统上 WebEngine 会出各种"网页打不开"，与其装完再猜，不如安装时如实告知。 }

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

  { 后续可在软件内「浏览器代理页 → 设置 → 浏览器自检」查看逐项诊断；
    视频站点缺 H.264 时，顶栏「浏览器」按钮会按 Chrome / Edge / 系统默认回退打开。 }
end;
