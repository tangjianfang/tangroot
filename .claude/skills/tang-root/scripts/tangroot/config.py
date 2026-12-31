"""领域配置与项目路径。配置与引擎分离：换一份 project.yaml 即可服务别的姓氏。"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import yaml

SCRIPTS_DIR = Path(__file__).resolve().parent.parent
SKILL_DIR = SCRIPTS_DIR.parent
_CONFIG: dict | None = None


@dataclass(frozen=True)
class Paths:
    """项目目录布局。所有路径都由项目根目录推出。"""

    root: Path

    def __post_init__(self) -> None:
        if not self.root:  # None 或空串：向上查找含 .git 的目录（与 paths_of 的默认行为一致）
            object.__setattr__(self, "root", find_root())
        object.__setattr__(self, "root", Path(self.root).resolve())

    @property
    def archive(self) -> Path:
        return self.root / "archive"

    @property
    def catalog_yaml(self) -> Path:
        return self.archive / "catalog.yaml"

    @property
    def catalog_csv(self) -> Path:
        return self.archive / "catalog.csv"

    @property
    def work(self) -> Path:
        return self.root / "work"

    @property
    def unpacked(self) -> Path:
        return self.work / "unpacked"

    @property
    def prepared(self) -> Path:
        return self.work / "prepared"

    @property
    def review(self) -> Path:
        return self.work / "review"

    @property
    def transcripts(self) -> Path:
        return self.root / "transcripts"

    @property
    def text_out(self) -> Path:
        return self.transcripts / "text"


def find_root(start: Path | None = None) -> Path:
    """从 start（默认当前目录）向上查找含 .git 的目录；找不到时返回起点。"""
    current = Path(start or Path.cwd()).resolve()
    for directory in (current, *current.parents):
        if (directory / ".git").exists():
            return directory
    return current


def paths_of(args) -> Paths:
    """按命令行参数里的 --root 解析项目路径。"""
    return Paths(args.root) if getattr(args, "root", None) else Paths(find_root())


def load_config() -> dict:
    """读取领域配置（进程内缓存）。"""
    global _CONFIG
    if _CONFIG is None:
        _CONFIG = yaml.safe_load((SKILL_DIR / "config" / "project.yaml").read_text(encoding="utf-8"))
    return _CONFIG


def category_dirs(cfg: dict) -> dict[str, str]:
    """内容类别 ID → 归档子目录名。"""
    return {c["id"]: c["dir"] for c in cfg["categories"]}
