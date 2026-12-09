@echo off
setlocal enabledelayedexpansion
cd /d "%~dp0"

rem 未提权则请求管理员（TUN 必需）
net session >nul 2>&1
if errorlevel 1 (
  echo 正在请求管理员权限...
  powershell -NoProfile -Command "Start-Process -FilePath '%~f0' -Verb RunAs"
  exit /b 0
)

rem 端口/策略一律从 config.json 读（app 内部处理），这里只负责找到解释器。
rem 顺序：config.json 的 python → 工程内自带 runtime\python\pythonw.exe → PATH 里的 pythonw
set "CONFIG=%~dp0config.json"
set "PY="
if exist "%CONFIG%" (
  for /f "usebackq delims=" %%P in (`powershell -NoProfile -Command "(Get-Content -Raw -LiteralPath '%CONFIG%' | ConvertFrom-Json).python"`) do set "PY=%%P"
)
if not defined PY goto :builtin
set "PYABS=%PY%"
if not "%PY:~0,1%"=="\" set "PYABS=%~dp0%PY%"
if exist "%PYABS%" goto :run
echo [WARN] config.json 里的 python 不可用：%PY%

:builtin
set "PY=%~dp0runtime\python\pythonw.exe"
if exist "%PY%" goto :run
set "PY=pythonw"

:run
if defined PYABS set "PY=%PYABS%"
start "" "%PY%" "%~dp0app\main.pyw"
exit /b 0
