import pathlib

P = pathlib.Path(r"D:\PigHoush Tools\PigHoush Proxy")

LOG_ENTRY = """## v0.3.0 — 2026-12-09

**这一版的关键：不再借别人的解释器。**

### 核心变更
- **自带 Python 运行时**（`runtime\\python\\`，269.7 MB）：原来是 `config.json` 里的 `python` 直接指
  `PigHoush Cut\\runtime\\editor-python\\Scripts\\python.exe` —— Cut 一升级、一挪目录，Proxy 就起不来；
  而 Cut 那个 `editor-python` 自己还是个 venv（`pyvenv.cfg` 的 `home` 指 `PigHoush Chat Studio\\python`），
  等于 Proxy → Cut → Chat Studio 两级挂着。
  现在把 CPython 3.13.11 骨架（python.exe / pythonw.exe / DLLs / Lib / tcl / libs，74.5 MB）落进
  Proxy 自己的 `runtime\\python`，再只装它真正用到的两个包：PySide6-Essentials 6.9.3 + PyYAML 6.0.3。
  实测 `sys.prefix` = `D:\\PigHoush Tools\\PigHoush Proxy\\runtime\\python`，`sys.base_prefix` 同值，
  `sys.path` 里只有一个 site-packages（自己的），**不含任何 Cut / Chat Studio 路径**。
- `config.json` 的 `python` 改为 `runtime\\python\\pythonw.exe`；`cfg.py` 的 `DEFAULTS` 同步，新装的人不用填。
- `start.bat` 改成三级回退：`config.json` 的 python → 工程内 `runtime\\python\\pythonw.exe` → PATH 的
  `pythonw`，且会用**绝对路径**启动（原来直接把 config 里的相对路径丢给 `start`，工作目录一变就找不到）。
  config 里的值失效时打印一行 `[WARN]` 并自动改用自带的，不再中止。
- 补回 `start.bat` 的自动提权：`net session` 探管理员，未提权就 `Start-Process -Verb RunAs` 重开自己
  （v0.2.0 的更新日志写过这条，但 bat 里没有，属文档与代码不一致，这次补上）。

### 三件套（基座 D）
- `--version`：`python app\\main.pyw --version` → `PigHoush Proxy 0.3.0`（版本号写在 `app\\cfg.py` 的 `VERSION`）。
- `--selftest`：不建窗口，查 8 项 —— 自带运行时、PySide6/Qt、PyYAML、config.json、mihomo 内核（顺带跑
  `mihomo -v` 读版本）、wintun.dll、订阅 yaml、管理员权限；端口占用只做提示不算缺项。结果同时写
  `runtime\\selftest.txt`（pythonw 没有 stdout 时也能看）。
- `config.json` + `autostart` 本来就是这套（`autostart: true` 则开窗 600 ms 后自动起内核）。

### 验证
- `runtime\\python\\python.exe runtime\\cache\\tools_probe_b.py`（不带 PYTHONPATH，`QT_QPA_PLATFORM=offscreen`）：
  前缀自带、site-packages 唯一、不引用 Cut/Chat Studio、PySide6 6.9.3、yaml 6.0.3、cfg 读到 port 7899、
  `core.Path` 存在、主窗口可构造（标题 `PigHoush Proxy`）—— **PASS=13 FAIL=0**。
- `start.bat` 实起一次：进程命令行 = `"D:\\PigHoush Tools\\PigHoush Proxy\\runtime\\python\\pythonw.exe"
  "D:\\PigHoush Tools\\PigHoush Proxy\\app\\main.pyw"`，6 s 后仍在（说明窗口建完了），随后手动结束。
- `--selftest` 8 项缺 0 项，exit=0。

### 代价
- 体积 0.69 MB → 269.7 MB（含 PySide6）。换来的是 Cut 想怎么改、怎么挪都不影响 Proxy。
- PySide6 用 **Essentials**（不带 WebEngine/Multimedia 那一大坨），界面只用到 QtCore/QtGui/QtWidgets，够用。

"""

README_NOTE = """  runtime\\python\\      自带 CPython 3.13.11 + PySide6-Essentials + PyYAML（不再引用别的工具的解释器）
  runtime\\selftest.txt 最近一次 --selftest 的结果
"""

README_RULE = """6. **解释器自带**：`runtime\\python\\pythonw.exe` 是本工程自己的 Python，`config.json` 的 `python` 默认指它；
   要换就改这一个字段。不再引用 `PigHoush Cut` 或 `PigHoush Chat Studio` 的 python。
"""


def wr(p, s):
    p.write_text(s, encoding="utf-8", newline="\r\n")


log = P / "更新日志.md"
s = log.read_text(encoding="utf-8", newline="")
s = s.replace("# PigHoush Proxy 更新日志\r\n\r\n", "# PigHoush Proxy 更新日志\r\n\r\n" + LOG_ENTRY.replace("\n", "\r\n"), 1)
wr(log, s)

rd = P / "README.md"
s = rd.read_text(encoding="utf-8", newline="")
old = "  runtime\\system_proxy_backup.json  系统代理快照（还原用）\r\n"
assert old in s, "README 目录段没找到锚点"
s = s.replace(old, old + README_NOTE.replace("\n", "\r\n"), 1)
old2 = "5. 启动前会清掉占着端口的僵尸内核（上一轮没退干净时不会再把端口卡死）。\r\n"
assert old2 in s
s = s.replace(old2, old2 + README_RULE.replace("\n", "\r\n"), 1)
wr(rd, s)
print("proxy docs ok")
