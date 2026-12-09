"""PigHoush Fly 入口（无控制台窗口，原名 PigHoush Proxy）。

支持：
  --version   打印版本后退出
  --selftest  不建窗口，只查依赖与文件（结果同时写 runtime\\selftest.txt）
"""
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import cfg as C  # noqa: E402

if __name__ == "__main__":
    args = [a.lower() for a in sys.argv[1:]]
    if "--version" in args:
        print(f"PigHoush Fly {C.VERSION}")
        sys.exit(0)
    if "--selftest" in args:
        import selftest  # noqa: E402
        sys.exit(selftest.run())

    from ui import main  # noqa: E402
    sys.exit(main())
