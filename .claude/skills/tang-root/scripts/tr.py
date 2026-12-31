"""唐根录命令行入口。用法：python -I tr.py [--root 项目目录] <命令> [参数]"""
import sys
from pathlib import Path

# -I 隔离模式下脚本目录不在 sys.path 里，这里显式加入
sys.path.insert(0, str(Path(__file__).resolve().parent))

from tangroot import commands  # noqa: E402,F401  导入即完成命令注册
from tangroot.cli import main  # noqa: E402

if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
