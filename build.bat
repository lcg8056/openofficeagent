@echo off
chcp 65001 >nul
REM ============================================================
REM  OOA (Open Office Agent) 一键构建脚本 —— Windows
REM  产物: installer\Output\OOA-Setup-x.x.x.exe
REM  前置: venv + requirements-all.txt + Inno Setup 6
REM  用法: 双击 build.bat（或命令行运行）
REM ============================================================
setlocal
cd /d "%~dp0"

echo [1/4] 检查构建环境...
if not exist "venv\Scripts\python.exe" (
  echo.
  echo 未找到 venv，请先执行:
  echo   python -m venv venv
  echo   venv\Scripts\activate
  echo   pip install -r requirements-all.txt pyinstaller
  echo.
  pause
  exit /b 1
)

echo [2/4] PyInstaller 打包主程序 + 环境搭建器（dist\OpenOfficeAgent\ 与 dist\setup_environment.exe）...
venv\Scripts\python.exe -m PyInstaller installer\ooa.spec --noconfirm
if errorlevel 1 (
  echo PyInstaller 打包失败，请查看上方日志
  pause
  exit /b 1
)

echo [3/4] Inno Setup 编译安装包...
set "ISCC=%ProgramFiles(x86)%\Inno Setup 6\ISCC.exe"
if not exist "%ISCC%" set "ISCC=%ProgramFiles%\Inno Setup 6\ISCC.exe"
if not exist "%ISCC%" (
  echo.
  echo 未找到 ISCC.exe，请先安装 Inno Setup 6（https://jrsoftware.org/isinfo.php）
  echo 并安装中文语言包：https://github.com/kira-96/Inno-Setup-Chinese-Simplified-Translation
  echo.
  pause
  exit /b 1
)
"%ISCC%" installer\installer.iss
if errorlevel 1 (
  echo Inno Setup 编译失败
  pause
  exit /b 1
)

echo [4/4] 生成 SHA256 校验和...
venv\Scripts\python.exe installer\make_checksums.py

echo.
echo ============================================================
echo  构建完成！安装包：
for %%f in (installer\Output\OOA-Setup-*.exe) do echo    %%f  （%~zf 字节）
echo.
echo  发布：把安装包作为 GitHub Releases 附件上传到
echo    https://github.com/lcg8056/openofficeagent/releases
echo  校验和：installer\Output\SHA256SUMS.txt
echo ============================================================
endlocal
pause
