"""参数解析与命令注册。命令模块用 register() 登记自己的子命令。"""
from __future__ import annotations

import argparse
import sys

COMMANDS: list = []


def register(name: str, add):
    """登记子命令：name 是命令名；add(parser) 负责加参数并 set_defaults(func=...)。"""
    COMMANDS.append((name, add))
    return add


def command_names() -> list[str]:
    return [name for name, _ in COMMANDS]


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="tr.py",
        usage="用法：tr.py [--root 项目目录] <命令> [参数]",
        description="唐根录流水线。各命令的规则见 SKILL.md。",
    )
    parser.add_argument("--root", help="项目根目录（默认：从当前目录向上查找含 .git 的目录）")
    sub = parser.add_subparsers(dest="command", metavar="<命令>")
    for name, add in COMMANDS:
        add(sub.add_parser(name, help=add.__doc__))
    return parser


def main(argv: list[str]) -> int:
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8")
        except (AttributeError, ValueError):
            pass
    parser = build_parser()
    args = parser.parse_args(argv)
    if not getattr(args, "func", None):
        parser.print_help()
        return 0
    return args.func(args) or 0
