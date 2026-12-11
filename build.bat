@echo off
chcp 936 >nul
REM ============================================================
REM  智办 一键构建脚本 —— Windows
REM  产物: installer\Output\智办-Win64-1.0.15.zip（始终）
REM        installer\Output\智办-Setup-1.0.15.exe（装了 Inno Setup 6 才有）
REM  发布前自动执行交付卫生校验：明文密钥/真实数据命中即中止，禁止发布。
REM  前置: .venv + requirements-all.txt（Inno Setup 6 仅 exe 需要）
REM  用法: 双击 build.bat（或命令行运行）
REM ============================================================
setlocal
cd /d "%~dp0"

echo [1/6] 检查构建环境...
REM ?? 统一口径：项目唯一入口是 .venv（README/quickstart 同口径）；
REM    兼容旧版 venv 目录，但优先 .venv，避免三处文档各写一套。
set "PY=.venv\Scripts\python.exe"
if not exist "%PY%" set "PY=venv\Scripts\python.exe"
if not exist "%PY%" (
  echo.
  echo 未找到虚拟环境，请先执行:
  echo   py -3.12 -m venv .venv
  echo   .venv\Scripts\python.exe -m pip install -r requirements-all.txt
  echo.
  pause
  exit /b 1
)
echo   使用解释器: %PY%

echo [1b/6] 发布准入闸门（只读校验：工作区干净 + tag 指向 HEAD + 版本门禁）...
"%PY%" tools\smoke\verify_release_readiness.py
if errorlevel 1 (
  echo.
  echo   [拒绝出包] 发布准入未通过。禁止从脏工作区出包。
  echo   处理顺序：并线改动各自提交 → 合并到发布分支 → 跑全门禁 → 打 tag → 从 tag 出包。
  echo   理由见 docs/DEPLOYMENT-COMMERCIAL.md 与 private-state/versioning/justifications/。
  pause
  exit /b 1
)

echo [2/6] 预下载可选能力工具（capcut-cli 便携包，失败不阻断）...
"%PY%" installer\fetch_optional_tools.py

echo [3/6] PyInstaller 打包主程序（dist\智办\）...
"%PY%" -m PyInstaller installer\ooa.spec --noconfirm
if errorlevel 1 (
  echo PyInstaller 主程序打包失败，请查看上方日志
  pause
  exit /b 1
)
echo [3c/6] 外置私域 private-core（桌面代理/镜像/真人注入依赖）...
"%PY%" installer\stage_private_core.py
if errorlevel 1 (
  echo 私域 private-core 外置失败：装出来的软件会缺桌面代理，终止出包。
  pause
  exit /b 1
)

REM 环境搭建器独立 spec 单独构建（独立进程，秒级；避免同 spec 复用模块图Analyze重型依赖多耗1小时）
echo [3b/6] PyInstaller 打包环境搭建器（独立轻量 spec）...
"%PY%" -m PyInstaller installer\setup_environment.spec --noconfirm
if errorlevel 1 (
  echo   [警告] 环境搭建器打包失败，但主程序已就绪，继续。
)

REM 增量升级器独立 spec 单独构建（轻量，秒级；产出 dist/ooa-updater/ooa-updater.exe）
echo [3d/6] PyInstaller 打包增量升级器（独立轻量 spec）...
"%PY%" -m PyInstaller installer\ooa-updater.spec --noconfirm
if errorlevel 1 (
  echo   [错误] 升级器打包失败：升级能力不可用，中止出包（不放宽）。
  pause
  exit /b 1
)
if exist "dist\ooa-updater\ooa-updater.exe" (
  copy /Y "dist\ooa-updater\ooa-updater.exe" "dist\智办\ooa-updater.exe" >nul
) else (
  REM 2026-12-11 发包前修复：升级器改 onefile，产物在 dist\ooa-updater.exe
  copy /Y "dist\ooa-updater.exe" "dist\智办\ooa-updater.exe" >nul
)
if errorlevel 1 (
  echo   [错误] 升级器 exe 复制失败，中止出包。
  pause
  exit /b 1
)

echo [4/6] 免安装便携版 zip（不依赖 Inno Setup，始终产出）...
if not exist "installer\Output" mkdir "installer\Output"
"%PY%" installer\make_portable_zip.py 1.0.15
if errorlevel 1 (
  echo 便携版 zip 生成失败
  pause
  exit /b 1
)

echo [4b/6] Inno Setup 编译 exe 安装包（可选，未装则跳过并说明）...
set "ISCC=%ProgramFiles(x86)%\Inno Setup 6\ISCC.exe"
if not exist "%ISCC%" set "ISCC=%ProgramFiles%\Inno Setup 6\ISCC.exe"
if not exist "%ISCC%" (
  echo   [跳过] 未找到 Inno Setup 6，exe 安装包不生成。
  echo   便携版 zip 已产出，可直接发布；如需 exe 请安装：
  echo   https://jrsoftware.org/isinfo.php
  goto checksum
)
"%ISCC%" installer\installer.iss
if errorlevel 1 (
  echo   [跳过] Inno Setup 编译失败，但便携版 zip 已产出，继续生成校验和。
)

:checksum
echo [5/6] 生成 SHA256 校验和（写入 installer\Output\SHA256SUMS.txt）...
"%PY%" installer\make_checksums.py installer\Output

echo [6/6] 交付卫生校验（明文密钥/真实数据，失败即禁止发布）...
"%PY%" tools\smoke\verify_delivery_hygiene.py dist\智办
if errorlevel 1 (
  echo   交付卫生校验失败，产物禁止发布；清理后重新构建。
  pause
  exit /b 1
)
for %%z in (installer\Output\*.zip) do (
  "%PY%" tools\smoke\verify_delivery_hygiene.py "%%z"
  if errorlevel 1 (
    echo   压缩包卫生校验失败，禁止发布。
    pause
    exit /b 1
  )
)

echo.
echo ============================================================
echo  构建完成！可交付产物（installer\Output\）：
for %%f in (installer\Output\*.zip installer\Output\*.exe) do echo    %%f  （%~zf 字节）
echo.
echo  发布：把这些产物 + SHA256SUMS.txt 作为 GitHub Releases 附件上传到
echo    https://github.com/lcg8056/openofficeagent/releases
echo  校验和：installer\Output\SHA256SUMS.txt
echo ============================================================
endlocal
pause
