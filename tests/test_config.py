"""领域配置与项目路径。"""
from tangroot.config import Paths, category_dirs, find_root, load_config


def test_配置含十一个内容类别且归档子目录名唯一():
    dirs = category_dirs(load_config())
    assert len(dirs) == 11
    assert len(set(dirs.values())) == 11
    assert dirs["wuguan"].startswith("99_")


def test_规则与层级默认值只引用已定义的类别():
    cfg = load_config()
    known = set(category_dirs(cfg)) | {cfg["classification"]["unknown_category"]}
    for rule in cfg["classification"]["rules"]:
        assert rule["category"] in known, rule["id"]
    for category in cfg["classification"]["tier_defaults"]:
        assert category in known, category


def test_路径由项目根目录推出(tmp_path):
    paths = Paths(tmp_path / "proj")
    assert paths.catalog_yaml == (tmp_path / "proj").resolve() / "archive" / "catalog.yaml"
    assert paths.text_out.parts[-2:] == ("transcripts", "text")
    assert paths.unpacked.parts[-2:] == ("work", "unpacked")


def test_未给根目录时向上查找含_git的目录(tmp_path):
    (tmp_path / ".git").mkdir()
    assert (find_root(tmp_path / "a" / "b") / ".git").is_dir()


def test_空根目录回退到向上查找(tmp_path, monkeypatch):
    (tmp_path / ".git").mkdir()
    monkeypatch.chdir(tmp_path)
    assert (Paths(None).root / ".git").is_dir()
    assert (Paths("").root / ".git").is_dir()
