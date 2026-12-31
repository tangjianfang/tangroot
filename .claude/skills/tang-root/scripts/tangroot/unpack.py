"""压缩包安全解压。源文件是不可信数据：拒绝越界路径（含 Win32 建文件时会静默改写的尾点/尾空格、数据流、设备名），
限制解压体积，符号链接与目录联接一律删除并记入 skipped，不执行任何文件；rar 先预读条目清单，预读不了就整体拒绝。"""
from __future__ import annotations

import os
import re
import shutil
import stat
import subprocess
import zipfile
from dataclasses import dataclass, field
from pathlib import Path

from tangroot.bootstrap import TAR

MAX_TOTAL_BYTES = 20 * 1024 ** 3  # 单个压缩包解压上限 20 GB
_DRIVE = re.compile(r"^[A-Za-z]:")
# Windows 保留设备名：带不带扩展名都不能当文件名，写入会被改向设备、数据静默丢弃
_WIN_RESERVED = frozenset({"CON", "PRN", "AUX", "NUL", *(f"COM{i}" for i in range(1, 10)), *(f"LPT{i}" for i in range(1, 10))})
# bsdtar -tv 每行：<mode> <uid> <user> <group> <size> <月> <日> <时间|年份> <名字…>（名字可含空格）
_TAR_MODE = re.compile(r"^[-dlhcbps?].{9}[+-]?$")
_TAR_DAY = re.compile(r"^(?:0?[1-9]|[12]\d|3[01])$")  # bsdtar 用零填充的两位日：01、09、31
_TAR_TIME_OR_YEAR = re.compile(r"^(?:\d{1,2}:\d{2}|\d{4})$")


@dataclass
class ExtractResult:
    files: list[Path] = field(default_factory=list)
    skipped: list[str] = field(default_factory=list)


def unsafe(name: str) -> bool:
    """越界判定：绝对路径、盘符、..，以及 Win32 建文件时会被静默改写的名字。
    Windows 会去掉路径段尾部的点和空格（".. " 落地即 ".."），把 "a:b" 当 NTFS 数据流，
    把 CON/NUL/COM1 等设备名改向设备——这些一律拒绝；段内部的空格、点不受影响。"""
    normalized = name.replace("\\", "/")
    if normalized.startswith("/") or _DRIVE.match(normalized):
        return True
    for part in normalized.split("/"):
        if part == ".." or part != part.rstrip(" .") or ":" in part:
            return True
        if part.split(".", 1)[0].upper() in _WIN_RESERVED:
            return True
    return False


def decode_zip_name(info: zipfile.ZipInfo) -> str:
    """老工具（含 QQ）打的 zip 用 GBK 存文件名且不设 UTF-8 标志位；gb18030 兼容 GBK，解不出的按原样返回。"""
    if info.flag_bits & 0x800:
        return info.filename
    try:
        return info.filename.encode("cp437").decode("gb18030")
    except UnicodeError:
        return info.filename


def _is_link(path: Path) -> bool:
    """符号链接或 NTFS 重解析点。目录联接（junction）的 is_symlink() 为 False，但 rglob/os.walk 会跟进去。"""
    try:
        st = path.lstat()
    except OSError:
        return False
    return stat.S_ISLNK(st.st_mode) or bool(getattr(st, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT)


def _drop_link(path: Path, dest: Path, result: ExtractResult) -> None:
    """只摘掉链接本身，绝不触碰目标：目录联接用 rmdir（RemoveDirectory 不会进入目标），其余用 unlink。"""
    st = path.lstat()
    if stat.S_ISDIR(st.st_mode):
        os.rmdir(path)
        kind = "符号链接（目录联接）"
    else:
        try:
            path.unlink()
        except PermissionError:  # 个别 Windows 版本上目录符号链接要用 RemoveDirectory
            os.rmdir(path)
        kind = "符号链接"
    result.skipped.append(f"{kind}：{path.relative_to(dest)}")


def _collect(dest: Path) -> ExtractResult:
    """列出解出的文件；符号链接、目录联接等重解析点一律删除并记入 skipped，且不进入其中。"""
    result = ExtractResult()
    for root, dirs, files in os.walk(dest, topdown=True, followlinks=False):
        here = Path(root)
        kept = []
        for name in dirs:
            if _is_link(here / name):
                _drop_link(here / name, dest, result)  # 删除并剪枝：os.walk 不把 junction 当链接，不剪会下钻
            else:
                kept.append(name)
        dirs[:] = kept
        for name in files:
            if _is_link(here / name):
                _drop_link(here / name, dest, result)
            elif (here / name).is_file():
                result.files.append(here / name)
    result.files.sort()  # 换成 os.walk 后顺序不再保证，统一排序
    return result


def extract_zip(path: Path, dest: Path) -> ExtractResult:
    result = ExtractResult()
    dest.mkdir(parents=True, exist_ok=True)
    base = Path(os.path.abspath(dest))
    with zipfile.ZipFile(path) as archive:
        if sum(info.file_size for info in archive.infolist()) > MAX_TOTAL_BYTES:
            raise ValueError("解压体积超过上限")
        for info in archive.infolist():
            name = decode_zip_name(info)
            if unsafe(name):  # 先于 is_dir：越界的目录条目也要记下来，不能悄悄丢掉
                result.skipped.append(f"越界路径：{name}")
                continue
            if (info.external_attr >> 16) & 0o170000 == 0o120000:  # Unix 模式位 S_IFLNK
                result.skipped.append(f"符号链接：{name}")
                continue
            if info.is_dir():
                continue
            target = dest.joinpath(*name.replace("\\", "/").split("/"))
            if not Path(os.path.abspath(target)).is_relative_to(base):  # 双保险，主闸门仍是 unsafe()
                result.skipped.append(f"越界路径：{name}")
                continue
            target.parent.mkdir(parents=True, exist_ok=True)
            with archive.open(info) as source, open(target, "wb") as sink:
                shutil.copyfileobj(source, sink)
            result.files.append(target)
    return result


def _parse_tar_listing(stdout: str) -> list[tuple[str, int]]:
    """把 bsdtar -tv 的输出解析成 [(名字, 字节数)]。
    行形如 ``-rw-r--r--  0 0      0      413669  6月 12  2015 path/name``：mode、uid、user、group、size，
    然后是日期三段（月 日 时间或年份），再往后是可含空格的名字。user/group 也可能含空格，故从第 6 段起
    用日期模式锚定，size 取紧挨日期之前那个整数。任一行对不上，就把整个归档视为不可预读。"""
    entries = []
    for line in stdout.splitlines():
        tokens = line.split()
        if not tokens:
            continue
        # 最少 9 段：mode uid user group size 月 日 时间 名字
        if len(tokens) < 9 or not _TAR_MODE.match(tokens[0]) or not tokens[1].isdigit():
            raise RuntimeError("无法预读 rar 条目，请人工检查")
        date_at = next(
            (d for d in range(5, len(tokens) - 3) if _TAR_DAY.match(tokens[d + 1]) and _TAR_TIME_OR_YEAR.match(tokens[d + 2])),
            None,
        )
        if date_at is None or not tokens[date_at - 1].isdigit():
            raise RuntimeError("无法预读 rar 条目，请人工检查")
        name = line.split(None, date_at + 3)[-1]  # 保留名字内部的原始空格与尾部空白
        if tokens[0][0] == "l" and " -> " in name:  # 符号链接行是 "名字 -> 目标"，只审名字本身
            name = name.split(" -> ", 1)[0]
        elif tokens[0][0] == "h" and " link to " in name:  # 硬链接行是 "名字 link to 目标"
            name = name.split(" link to ", 1)[0]
        entries.append((name, int(tokens[date_at - 1])))
    return entries


def extract_rar(path: Path, dest: Path) -> ExtractResult:
    """先 tar -tv 预读清单做体积与越界校验，再 -xf。tar.exe 自身也拒绝 .. 成员，这里是双保险加体积上限。"""
    dest.mkdir(parents=True, exist_ok=True)
    try:
        listing = subprocess.run([str(TAR), "-tvf", str(path)], capture_output=True, encoding="utf-8", errors="replace", timeout=120)
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise RuntimeError(f"无法预读 rar 条目：{exc}") from exc
    if listing.returncode != 0:
        raise RuntimeError(f"tar 预读失败：{listing.stderr.strip()}")
    entries = _parse_tar_listing(listing.stdout)
    bad = [name for name, _ in entries if unsafe(name)]
    if bad:
        raise RuntimeError(f"rar 含越界路径：{bad[:3]}")
    if sum(size for _, size in entries) > MAX_TOTAL_BYTES:
        raise ValueError("解压体积超过上限")
    try:
        run = subprocess.run([str(TAR), "-xf", str(path), "-C", str(dest)], capture_output=True, encoding="utf-8", errors="replace", timeout=600)
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise RuntimeError(f"tar 解压失败：{exc}") from exc
    if run.returncode != 0:
        raise RuntimeError(f"tar 解压失败：{run.stderr.strip()}")
    return _collect(dest)


def extract_7z(path: Path, dest: Path) -> ExtractResult:
    import py7zr  # 延迟导入：只有遇到 7z 才需要

    dest.mkdir(parents=True, exist_ok=True)
    try:
        archive = py7zr.SevenZipFile(path, mode="r")
    except py7zr.PasswordRequired as exc:  # 连文件头都加密的归档：打开即要密码
        raise RuntimeError("7z 已加密") from exc
    with archive:
        if archive.needs_password():
            raise RuntimeError("7z 已加密")
        entries = archive.list()
        bad = [entry.filename for entry in entries if unsafe(entry.filename)]
        if bad:
            raise RuntimeError(f"7z 含越界路径：{bad[:3]}")
        if sum(entry.uncompressed for entry in entries) > MAX_TOTAL_BYTES:
            raise ValueError("解压体积超过上限")
        archive.extractall(path=str(dest))
    return _collect(dest)


def extract(path: Path, real_format: str, dest: Path) -> ExtractResult:
    if real_format == "zip":
        return extract_zip(path, dest)
    if real_format == "rar":
        return extract_rar(path, dest)
    if real_format == "7z":
        return extract_7z(path, dest)
    raise ValueError(f"不支持的压缩格式：{real_format}")
