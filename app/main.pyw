"""PigHoush Fly 入口（无控制台窗口，原名 PigHoush Proxy）。

支持：
  --version   打印版本后退出（pythonw 下没有 stdout，改写 runtime\\version.txt）
  --selftest  不建窗口，只查依赖与文件（结果同时写 runtime\\selftest.txt）
"""
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import cfg as C  # noqa: E402


def _emit(text: str) -> None:
    """pythonw.exe 下 sys.stdout 是 None，直接 print 会抛 AttributeError，
    静默退出且看不到版本号。没有控制台就落到 runtime\\version.txt。"""
    if sys.stdout is not None:
        print(text)
        return
    try:
        out = pathlib.Path(C.ROOT) / "runtime" / "version.txt"
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(text + "\n", encoding="utf-8")
    except Exception:                                        # noqa: BLE001
        pass


if __name__ == "__main__":
    args = [a.lower() for a in sys.argv[1:]]
    if "--version" in args:
        _emit(f"PigHoush Fly {C.VERSION}")
        sys.exit(0)
    if "--selftest" in args:
        import selftest  # noqa: E402
        sys.exit(selftest.run())

    from ui import main  # noqa: E402
    sys.exit(main())
