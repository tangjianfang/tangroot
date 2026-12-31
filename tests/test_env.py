"""环境自检：依赖可导入，命令行入口可用。"""


def test_依赖可导入():
    import cv2  # noqa: F401
    import docx  # noqa: F401
    import numpy  # noqa: F401
    import olefile  # noqa: F401
    import openpyxl  # noqa: F401
    import pymupdf  # noqa: F401
    import py7zr  # noqa: F401
    import striprtf  # noqa: F401
    import xlrd  # noqa: F401
    import yaml  # noqa: F401
    from PIL import Image, ImageFont  # noqa: F401


def test_无参数时打印用法(cli):
    result = cli()
    assert result.returncode == 0, result.stderr
    assert "用法" in result.stdout


def test_bootstrap_自检报告无缺失(cli):
    result = cli("bootstrap")
    assert result.returncode == 0, result.stderr
    assert "缺失 0 项" in result.stdout
    assert "word-extractor" in result.stdout and "tar.exe" in result.stdout
