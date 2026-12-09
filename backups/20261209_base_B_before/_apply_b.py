import json
from pathlib import Path

P = Path(r"D:\PigHoush Tools\PigHoush Proxy")

# 1) config.json：python 指向工程内自带 runtime
cfg_path = P / "config.json"
cfg = json.loads(cfg_path.read_text(encoding="utf-8"))
cfg["python"] = "runtime\\python\\pythonw.exe"
cfg_path.write_text(json.dumps(cfg, ensure_ascii=False, indent=2), encoding="utf-8", newline="\r\n")
print("config.json ->", cfg["python"])

# 2) cfg.py：DEFAULTS 同步
cfgp = P / "app" / "cfg.py"
s = cfgp.read_text(encoding="utf-8")
s = s.replace('    "python": "",', '    "python": "runtime\\\\python\\\\pythonw.exe",')
cfgp.write_text(s, encoding="utf-8", newline="\r\n")
print("cfg.py ok:", '"python": "runtime\\\\python\\\\pythonw.exe"' in s)

# 3) start.bat：config → 自带 runtime → PATH，不再提 Cut
bat = r"""@echo off
setlocal enabledelayedexpansion
cd /d "%~dp0"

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
start "" "%PY%" "%~dp0app\main.pyw"
exit /b 0
"""
(P / "start.bat").write_text(bat, encoding="utf-8", newline="\r\n")
print("start.bat ok", len(bat))
