"""像素度量：前景掩码、空白判定、字高估算、识读方案与 token 估算、缩略档。"""
from __future__ import annotations

import math
from pathlib import Path

import cv2
import numpy as np
from PIL import Image

FLAT_STD = 8.0  # 灰度标准差低于此值视为近乎纯色（空白页或均匀照片背景）


def ink_mask(gray: np.ndarray) -> np.ndarray | None:
    """Otsu 前景掩码（墨迹=255）。近乎纯色（空白或均匀照片背景）返回 None。"""
    if gray.std() < FLAT_STD:
        return None
    _, binary = cv2.threshold(gray, 0, 255, cv2.THRESH_BINARY_INV + cv2.THRESH_OTSU)
    return binary


def is_blank(gray_image: Image.Image, ink_ratio: float = 0.005) -> bool:
    """空白页：整图近乎纯色（ink_mask 返回 None），或墨迹占比过低。"""
    gray = np.asarray(gray_image.convert("L"))
    mask = ink_mask(gray)
    if mask is None:
        return True
    return float((mask > 0).mean()) < ink_ratio


def char_height(gray_image: Image.Image) -> float | None:
    """估算字高（px）：面积加权中位数定基线，再取合理带通的普通中位数。无文字结构返回 None。

    真实扫描页里碎片连通域（背面透字、JPEG 噪声）个数远多于字块，
    按面积加权才能让基线落在字块而不是碎片上；反之暗色桌面、扫描黑边这类巨型域
    面积压过全部字块，会把基线推到上千 px，所以先剔除再加权。
    """
    gray = np.asarray(gray_image.convert("L"))
    mask = ink_mask(gray)
    if mask is None:
        return None
    count, _, stats, _ = cv2.connectedComponentsWithStats(mask)
    if count <= 1:
        return None
    heights = stats[1:, cv2.CC_STAT_HEIGHT].astype(float)
    widths = stats[1:, cv2.CC_STAT_WIDTH]
    areas = stats[1:, cv2.CC_STAT_AREA].astype(float)
    # 巨型域（暗色桌面、扫描黑边、整页大图块）不是文字：面积占比过高的域剔除后再加权
    keep = areas <= areas.sum() * 0.15
    heights, widths, areas = heights[keep], widths[keep], areas[keep]
    if areas.size == 0 or areas.sum() <= 0:
        return None
    order = np.argsort(heights)
    cumulative = np.cumsum(areas[order])
    baseline = float(heights[order[int(np.searchsorted(cumulative, areas.sum() / 2.0))]])
    if baseline < 5.0:
        return None  # 基线自身低于噪点下限：墨迹大半是碎尘而非字块（此时带通 [max(5, 0.4b), 2.5b] 已退化、不含基线）
    plausible = heights[(heights >= max(5.0, baseline * 0.4)) & (heights <= baseline * 2.5)
                        & (widths <= baseline * 6)]
    if plausible.size < 8:
        return None
    return float(np.median(plausible))


def read_plan(width: int, height: int, char_h: float | None, cfg: dict) -> dict:
    """识读方案与 token 估算。预算按手写字高阈值保守取——印刷页粗筛后只会更省。

    mode=read 单页（长边 ≤ read_long_edge）；char_h 为 None（照片/地图）直接缩到上限；
    字高压不到阈值的密页 mode=tiles 二维网格切块。

    tiles 几何：把原图按原分辨率切成 cols×rows 个方块，每块长边 ≤ block_long = limit×char_h/target，
    步长 step = block_long×(1−tile_overlap_ratio)（块间重叠防切行断字），cols=ceil(w/step)、rows=ceil(h/step)。
    块长边不超过 API 上限，入模不再被压缩，块内字高保持原图的 char_h 像素；read_width/read_height 保留原尺寸供下游用。
    tiles_capped：块数超过 tiles_max 时只对前 tiles_max 块计预算，剩余区域读不读由 M2 粗筛决定。
    est_tokens 是保守上限：按手写阈值（块最小、块数最多）计，M2 按印刷阈值与实际读法只会收紧。

    例：3000×4000、char_h=16、target=36 → block_long≈697、step≈641 → cols=5、rows=7 → 35 块
    → 封顶 tiles_max=12 → est = 12×int(697×697/750) = 12×647 = 7764；每块 697² 入模不被压缩、字高保持 16px。
    """
    pre = cfg["preprocess"]
    token_per_px = cfg["budget"]["token_per_px"]
    limit = pre["read_long_edge"]

    def tokens_of(w: int, h: int) -> int:
        return max(1, int(w * h / token_per_px))

    if char_h is None:
        ratio = min(1.0, limit / max(width, height))
        return {"mode": "read", "read_width": round(width * ratio), "read_height": round(height * ratio),
                "tiles": 0, "tile_long": None, "tiles_capped": False,
                "est_tokens": tokens_of(round(width * ratio), round(height * ratio))}
    long_edge = max(width, height)
    ratio = min(1.0, limit / long_edge)
    read_w, read_h = round(width * ratio), round(height * ratio)
    scaled_char = char_h * ratio
    if scaled_char >= pre["char_height_target"]["handwritten"]:
        return {"mode": "read", "read_width": read_w, "read_height": read_h,
                "tiles": 0, "tile_long": None, "tiles_capped": False,
                "est_tokens": tokens_of(read_w, read_h)}
    # 密页：二维网格切块，每块长边 ≤ block_long，入模后不被压缩、字高保持原样
    block_long = min(limit, limit * char_h / pre["char_height_target"]["handwritten"])
    step = block_long * (1.0 - pre["tile_overlap_ratio"])   # 块间重叠防切行断字
    cols = math.ceil(width / step)
    rows = math.ceil(height / step)
    tiles_raw = cols * rows
    tiles_capped = tiles_raw > pre["tiles_max"]
    tiles = min(tiles_raw, pre["tiles_max"])
    tile_w, tile_h = min(round(block_long), width), min(round(block_long), height)
    est_tokens = tiles * tokens_of(tile_w, tile_h)
    return {"mode": "tiles", "read_width": width, "read_height": height,
            "tiles": tiles, "tile_long": tile_w if tile_w >= tile_h else tile_h,
            "tiles_capped": tiles_capped, "est_tokens": est_tokens}


def save_thumb(gray_image: Image.Image, dst: Path, long_side: int = 420) -> Path:
    """缩略档：供粗筛拼贴，只缩不放。"""
    dst.parent.mkdir(parents=True, exist_ok=True)
    image = gray_image.convert("L")
    image.thumbnail((long_side, long_side), Image.Resampling.LANCZOS)
    image.save(dst, "JPEG", quality=85)
    return dst
