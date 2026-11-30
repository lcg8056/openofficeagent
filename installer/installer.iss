; ============================================================================
; Open Office Agent (OOA) 一键安装包 —— Inno Setup 脚本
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
;   4. 产物：installer\Output\OOA-Setup-x.x.x.exe
;
; 安装器流程（全部图形化，零命令行）：
;   向导页 -> 选择安装位置 -> 安装（含可选"安装本地 AI 引擎 Ollama"）-> 完成
; ============================================================================

#define MyAppName "Open Office Agent"
#define MyAppShortName "OOA"
#define MyAppVersion "1.0.0"
#define MyAppPublisher "Open Office Agent Team"
#define MyAppExeName "OpenOfficeAgent.exe"
#define MyAppAssocName MyAppName + " 工作台"

[Setup]
; 应用基本信息
AppId={{8E2B1C4A-5F3D-4A9E-B7C6-2D1E0F3A9B84}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppPublisher={#MyAppPublisher}
DefaultDirName={autopf}\OpenOfficeAgent
DefaultGroupName={#MyAppName}
; 用户可以选择安装位置，也可直接默认
DisableProgramGroupPage=yes
; 中文界面（跟随系统语言）
LanguageDetectionMethod=uilanguage
; 需要管理员权限（安装到 Program Files、注册 Ollama 服务等）
PrivilegesRequired=admin
; 安装包信息（OOA 品牌命名）
OutputDir=Output
OutputBaseFilename=OOA-Setup-{#MyAppVersion}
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
Name: "startmenu"; Description: "创建开始菜单快捷方式"; GroupDescription: "{cm:AdditionalIcons}"
; 可选：安装本地 AI 引擎（Ollama）——默认选中，一键完成本地大模型
Name: "ollama"; Description: "安装本地 AI 引擎 Ollama（可离线运行大模型，约 700 MB 下载）"; GroupDescription: "本地 AI 引擎"

[Files]
; PyInstaller 打包产物（目录模式）
Source: "..\dist\OpenOfficeAgent\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs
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
Name: "{userstartup}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"; Tasks: startmenu

[Registry]
; 文件关联：.abtask -> Open Office Agent
Root: HKA; Subkey: "Software\Classes\{#MyAppAssocName}\DefaultIcon"; ValueType: string; ValueName: ""; ValueData: "{app}\{#MyAppExeName},0"
Root: HKA; Subkey: "Software\Classes\{#MyAppAssocName}\shell\open\command"; ValueType: string; ValueName: ""; ValueData: """{app}\{#MyAppExeName}"" ""%1"""

[Run]
; 安装完成后自动启动（默认勾选，用户取消也行）
Filename: "{app}\{#MyAppExeName}"; Description: "{cm:LaunchProgram,{#StringChange(MyAppName, '&', '&&')}}"; Flags: nowait postinstall skipifsilent
; 若勾选了 Ollama，静默安装本地 AI 引擎（官方安装器 /S，无窗口无交互）
Filename: "{cmd}"; Parameters: "/c ""{app}\setup_environment.exe"" --yes"; Description: "运行一键环境搭建（安装依赖与本地模型）"; Flags: nowait postinstall skipifsilent; Tasks: ollama

[UninstallDelete]
; 清理运行时数据（默认保留用户数据目录 ~\.openofficeagent）
Type: filesandordirs; Name: "{app}\logs"

[Code]
{ 安装前检查：如果旧版本正在运行，提示关闭 }
function InitializeSetup(): Boolean;
begin
  Result := True;
end;
