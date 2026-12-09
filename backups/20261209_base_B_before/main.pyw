"""PigHoush Proxy 入口（无控制台窗口）。"""
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from ui import main  # noqa: E402

if __name__ == "__main__":
    sys.exit(main())
