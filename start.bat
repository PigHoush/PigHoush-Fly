@echo off
setlocal enabledelayedexpansion
cd /d "%~dp0"

rem TUN 模式要建虚拟网卡、改路由表，必须提权；没提权就自动请求一次
net session >nul 2>&1
if errorlevel 1 (
  powershell -NoProfile -Command "Start-Process -FilePath '%~f0' -Verb RunAs"
  exit /b 0
)

rem 端口/策略一律从 config.json 读（app 内部处理），此处只负责找到解释器
set "CONFIG=%~dp0config.json"

for /f "usebackq delims=" %%P in (`powershell -NoProfile -Command "(Get-Content -Raw -LiteralPath '%CONFIG%' | ConvertFrom-Json).python"`) do set "PY=%%P"

if not exist "%PY%" (
  echo [ERR] config.json 里的 python 路径无效：
  echo        %PY%
  echo        可用 D:\PigHoush Tools\PigHoush Cut\runtime\editor-python\Scripts\python.exe
  pause
  exit /b 1
)

start "" "%PY%" "%~dp0app\main.pyw"
exit /b 0
