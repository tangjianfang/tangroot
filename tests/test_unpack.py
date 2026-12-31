"""压缩包安全解压。"""
import os
import zipfile
from pathlib import Path

import pytest

from tangroot import unpack
from tangroot.unpack import decode_zip_name, extract, unsafe


def _zip(path, members: dict[str, bytes]):
    with zipfile.ZipFile(path, "w") as archive:
        for name, data in members.items():
            archive.writestr(name, data)
    return path


def _7z(path, members: dict[str, bytes], **kwargs):
    import py7zr

    with py7zr.SevenZipFile(path, "w", **kwargs) as archive:
        for name, data in members.items():
            archive.writestr(data, name)
    return path


def test_越界路径判定():
    assert unsafe("../evil.txt") and unsafe("/abs.txt") and unsafe("C:/x.txt") and unsafe("a\\..\\b")
    assert not unsafe("谱书/IMG_001.jpg")


def test_越界路径判定_win32_会静默改写的名字():
    # Windows 建文件时去掉段尾的点/空格（".. " 落地即 ".."）、把 a:b 当数据流、把设备名改向设备
    for bad in [".. ", ".. .", "a/.. /b", "...", ".", "名字 ", "a:b.txt", "CON", "con.txt", "COM1", "NUL.tar.gz", "a/LPT9"]:
        assert unsafe(bad), bad
    for good in ["档案 2015.jpg", "a.b.c.txt", "谱书/", "COM10", "console.txt"]:
        assert not unsafe(good), good


def test_zip_正常解压(tmp_path):
    path = _zip(tmp_path / "谱书.zip", {"谱书/a.txt": b"hello", "b.txt": b"world"})
    result = extract(path, "zip", tmp_path / "out")
    assert sorted(p.name for p in result.files) == ["a.txt", "b.txt"]
    assert (tmp_path / "out" / "谱书" / "a.txt").read_bytes() == b"hello"
    assert result.skipped == []


def test_zip_越界成员被跳过并记录(tmp_path):
    path = _zip(tmp_path / "bad.zip", {"../evil.txt": b"x", "ok.txt": b"y"})
    result = extract(path, "zip", tmp_path / "out")
    assert not (tmp_path / "evil.txt").exists()
    assert [p.name for p in result.files] == ["ok.txt"]
    assert len(result.skipped) == 1 and "越界" in result.skipped[0]


def test_zip_尾空格点点成员不落盘_真实归档(tmp_path):
    # 评审复现：".. " 不是精确的 ".."，旧判定放过；Windows 落地时尾空格被去掉即成 ".."
    path = _zip(tmp_path / "bad.zip", {".. /evil.txt": b"x", ".. ./evil2.txt": b"x", "ok.txt": b"y"})
    result = extract(path, "zip", tmp_path / "out")
    assert not (tmp_path / "evil.txt").exists() and not (tmp_path / "evil2.txt").exists()
    assert not (tmp_path / "out" / "evil.txt").exists()
    assert [p.name for p in result.files] == ["ok.txt"]
    assert len(result.skipped) == 2 and all("越界" in s for s in result.skipped)


def test_zip_越界目录条目也被记录(tmp_path):
    path = _zip(tmp_path / "d.zip", {"../evildir/": b"", "ok.txt": b"y"})
    result = extract(path, "zip", tmp_path / "out")
    assert not (tmp_path / "evildir").exists()
    assert [p.name for p in result.files] == ["ok.txt"]
    assert len(result.skipped) == 1 and "越界" in result.skipped[0]


def test_zip_兜底包含检查_unsafe_失手也不越界(tmp_path, monkeypatch):
    # 第二道闸门：即便 unsafe() 误判，写盘前的 abspath 包含检查仍把 ../evil.txt 拦下
    monkeypatch.setattr(unpack, "unsafe", lambda name: False)
    path = _zip(tmp_path / "bad.zip", {"../evil.txt": b"x"})
    result = extract(path, "zip", tmp_path / "out")
    assert not (tmp_path / "evil.txt").exists()
    assert result.files == []
    assert len(result.skipped) == 1 and "越界" in result.skipped[0]


def test_zip_符号链接条目被跳过并记录(tmp_path):
    info = zipfile.ZipInfo("link.txt")
    info.external_attr = 0o120777 << 16  # Unix 模式位：S_IFLNK | 0777
    path = tmp_path / "link.zip"
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr(info, "ok.txt")
        archive.writestr("ok.txt", b"y")
    result = extract(path, "zip", tmp_path / "out")
    assert not (tmp_path / "out" / "link.txt").exists()
    assert [p.name for p in result.files] == ["ok.txt"]
    assert len(result.skipped) == 1 and "符号链接" in result.skipped[0]


def test_zip_解压体积超限(tmp_path, monkeypatch):
    monkeypatch.setattr(unpack, "MAX_TOTAL_BYTES", 2)
    path = _zip(tmp_path / "big.zip", {"a.txt": b"abcdef"})
    with pytest.raises(ValueError, match="上限"):
        extract(path, "zip", tmp_path / "out")


def test_zip_老式_gbk_文件名():
    class Info:  # 模拟未设 UTF-8 标志位的条目
        filename = b"\xd6\xd0.pdf".decode("cp437")
        flag_bits = 0

    assert decode_zip_name(Info()) == "中.pdf"
    Info.flag_bits = 0x800
    assert decode_zip_name(Info()) == Info.filename


def test_zip_老式文件名解码失败时原样返回():
    class Info:  # cp437 字节 0x81 单独出现时不是合法的 GB18030 序列
        filename = bytes([0x81]).decode("cp437")
        flag_bits = 0

    assert decode_zip_name(Info()) == Info.filename


def test_7z_解压(tmp_path):
    import py7zr

    src = tmp_path / "src"
    src.mkdir()
    (src / "谱页.txt").write_text("唐氏", encoding="utf-8")
    path = tmp_path / "book.7z"
    with py7zr.SevenZipFile(path, "w") as archive:
        archive.write(src / "谱页.txt", "book/谱页.txt")
    result = extract(path, "7z", tmp_path / "out")
    assert [p.name for p in result.files] == ["谱页.txt"]
    assert (tmp_path / "out" / "book" / "谱页.txt").read_text(encoding="utf-8") == "唐氏"


def test_7z_加密拒绝(tmp_path):
    path = _7z(tmp_path / "secret.7z", {"a.txt": b"secret"}, password="x")
    with pytest.raises(RuntimeError, match="加密"):
        extract(path, "7z", tmp_path / "out")


def test_7z_加密头拒绝(tmp_path):
    # 连文件头都加密：py7zr 打开即抛 PasswordRequired，要转成统一的 RuntimeError
    path = _7z(tmp_path / "secret2.7z", {"a.txt": b"secret"}, password="x", header_encryption=True)
    with pytest.raises(RuntimeError, match="加密"):
        extract(path, "7z", tmp_path / "out")


def test_7z_越界路径拒绝_真实归档(tmp_path):
    # py7zr 写入器只拦精确的 ".."，夹在中间的 .. 与带尾空格的 ".. " 都能原样存入
    path = _7z(tmp_path / "bad.7z", {"a/../evil.txt": b"x", ".. /evil2.txt": b"x"})
    with pytest.raises(RuntimeError, match="越界"):
        extract(path, "7z", tmp_path / "out")
    assert not (tmp_path / "evil.txt").exists() and not (tmp_path / "evil2.txt").exists()


def test_7z_解压体积超限(tmp_path, monkeypatch):
    monkeypatch.setattr(unpack, "MAX_TOTAL_BYTES", 2)
    path = _7z(tmp_path / "big.7z", {"a.txt": b"abcdef"})
    with pytest.raises(ValueError, match="上限"):
        extract(path, "7z", tmp_path / "out")


def test_rar_解压_有样本时才跑(tmp_path):
    sample = os.environ.get("TANGROOT_RAR_FIXTURE")
    if not sample:
        pytest.skip("未设置 TANGROOT_RAR_FIXTURE")
    assert extract(Path(sample), "rar", tmp_path / "out").files


def test_rar_链路_借_zip_经_tar_预读并解压(tmp_path):
    # 无 rar 样本时，用 tar.exe 同样能读的 zip 走一遍 rar 分支：预读解析 → -xf → _collect。
    # 老日期（1980-01-01）让 bsdtar 打出 "1月 01  1980"：零填充的日 + 年份列，覆盖日期两种形态
    path = tmp_path / "谱书.zip"
    old = zipfile.ZipInfo("谱书/old.txt", date_time=(1980, 1, 1, 0, 0, 0))
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr(old, b"old")
        archive.writestr("谱书/IMG 001.jpg", b"hello")
        archive.writestr("b.txt", b"world")
    result = extract(path, "rar", tmp_path / "out")
    assert sorted(p.relative_to(tmp_path / "out").as_posix() for p in result.files) == ["b.txt", "谱书/IMG 001.jpg", "谱书/old.txt"]
    assert (tmp_path / "out" / "谱书" / "IMG 001.jpg").read_bytes() == b"hello"
    assert (tmp_path / "out" / "谱书" / "old.txt").read_bytes() == b"old"
    assert result.skipped == []


def test_rar_预读_越界成员整包拒绝(tmp_path):
    path = _zip(tmp_path / "bad.zip", {"../evil.txt": b"x", "ok.txt": b"y"})
    with pytest.raises(RuntimeError, match="越界"):
        extract(path, "rar", tmp_path / "out")
    assert not (tmp_path / "evil.txt").exists() and not (tmp_path / "out" / "ok.txt").exists()


def test_rar_预读_体积超限(tmp_path, monkeypatch):
    monkeypatch.setattr(unpack, "MAX_TOTAL_BYTES", 5)
    path = _zip(tmp_path / "big.zip", {"a.txt": b"abcdef"})
    with pytest.raises(ValueError, match="上限"):
        extract(path, "rar", tmp_path / "out")


def test_rar_非归档文件拒绝(tmp_path):
    path = tmp_path / "fake.rar"
    path.write_text("这不是压缩包", encoding="utf-8")
    with pytest.raises(RuntimeError):
        extract(path, "rar", tmp_path / "out")
    assert not list((tmp_path / "out").iterdir())


def test_collect_目录联接与符号链接被删除并记录(tmp_path):
    if os.name != "nt":
        pytest.skip("目录联接仅 Windows")
    import _winapi

    from tangroot.unpack import _collect

    dest = tmp_path / "out"
    real = dest / "谱书"
    real.mkdir(parents=True)
    (real / "a.txt").write_bytes(b"hello")
    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "secret.txt").write_bytes(b"s")
    _winapi.CreateJunction(str(outside), str(dest / "junc"))  # 指向 dest 之外
    _winapi.CreateJunction(str(real), str(dest / "inner"))  # 指向 dest 之内
    expected = 2
    try:
        os.symlink(outside / "secret.txt", dest / "link.txt")
        expected += 1
    except OSError:
        pass  # 无创建符号链接权限时只验目录联接
    result = _collect(dest)
    assert [p.relative_to(dest).as_posix() for p in result.files] == ["谱书/a.txt"]
    assert not any(os.path.lexists(p) for p in (dest / "junc", dest / "inner", dest / "link.txt"))
    assert (outside / "secret.txt").read_bytes() == b"s" and (real / "a.txt").read_bytes() == b"hello"  # 目标完好
    assert len(result.skipped) == expected and all(s.startswith("符号链接") for s in result.skipped)


def test_不支持的格式抛错(tmp_path):
    with pytest.raises(ValueError):
        extract(tmp_path / "x.zip", "tar", tmp_path / "out")
