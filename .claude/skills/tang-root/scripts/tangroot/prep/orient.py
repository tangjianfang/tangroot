"""判向与小角度偏斜校正：文字行投影能量。判不可靠的标记出来，交给粗筛用缩略图判。"""
from __future__ import annotations

import cv2
import numpy as np
from PIL import Image

from tangroot.prep.metrics import ink_mask


def _row_energy(binary: np.ndarray) -> float:
    """行投影的周期强度：投影相邻差分的均方根。文字行整齐时投影呈锯齿周期，差分能量大。"""
    projection = binary.sum(axis=1, dtype=np.float64)
    if projection.max() <= 0:
        return 0.0
    projection /= projection.max()
    diff = np.diff(projection)
    return float(np.sqrt(np.mean(diff * diff)))


def _median_aspect(binary: np.ndarray) -> float | None:
    """plausible 连通域的中位宽高比（宽/高）。字块太少返回 None。"""
    count, _, stats, _ = cv2.connectedComponentsWithStats(binary)
    if count <= 1:
        return None
    widths = stats[1:, cv2.CC_STAT_WIDTH].astype(float)
    heights = stats[1:, cv2.CC_STAT_HEIGHT].astype(float)
    median_h = float(np.median(heights))
    plausible = (heights >= max(5.0, median_h * 0.4)) & (heights <= median_h * 2.5) & (widths <= median_h * 6)
    if plausible.sum() < 8:
        return None
    return float(np.median(widths[plausible] / heights[plausible]))


def detect_rotation(image: Image.Image) -> tuple[int, str]:
    """返回 (顺时针旋转度数 0/90/180/270, 置信度)。横排竖排通吃：文字行总有一个轴向呈周期。

    行结构选不出轴向、或墨迹沿行堆叠方向均匀（分不清正倒）时返回 (0, "low")，不旋转。
    直立竖排页（连笔字列内连续、y 向无周期，列结构却呈周期）与横躺的横排页一样先选中 axis=90，
    靠连通域中位宽高比区分：字块高>宽的是直立竖排页，不旋转，正倒沿竖直质心判。
    """
    gray = image.convert("L")
    scale = 600 / max(gray.size)  # 保持宽高比、长边缩到 600：压成正方形会让横竖两向投影几乎对称，旋转后分不开
    small = gray.resize((round(gray.size[0] * scale), round(gray.size[1] * scale)), Image.Resampling.LANCZOS)
    binary = ink_mask(np.asarray(small))
    if binary is None:
        return 0, "low"
    ink = binary > 0
    if _row_energy(binary) >= _row_energy(binary.T):
        axis = 0  # 行已水平：正倒 ∈ {0, 180}，页首在上或下 → 沿行堆叠方向（竖直）取质心
    else:
        axis = 90  # 行竖着：顺时针转 90 可归正，正倒 ∈ {90, 270}，页首在左或右 → 沿列堆叠方向（水平）取质心
        # axis=90：可能是「横躺的横排页」（字块宽≥高），也可能是「直立的竖排页」（字/列条高>宽，页面其实正立）
        aspect = _median_aspect(binary)
        if aspect is not None and aspect < 1.0:
            axis = 0  # 直立竖排页：不旋转；正倒沿 y 质心判（页眉/鱼尾在上部）
    profile = (ink.sum(axis=1) if axis == 0 else ink.sum(axis=0)).astype(np.float64)
    total = profile.sum()
    if total <= 0:
        return 0, "low"
    centroid = float((profile * np.arange(len(profile))).sum() / total) / len(profile)  # 0..1，墨迹沿堆叠方向的质心
    if 0.42 <= centroid <= 0.58:
        return 0, "low"  # 沿堆叠方向均匀（满页表格/地图/均匀文字），分不清正倒
    flipped = centroid > 0.5  # 质心偏向页尾侧：axis=0 时页首在下（倒置），axis=90 时页首在右
    if axis == 0:
        return (180 if flipped else 0), "high"
    return (270 if flipped else 90), "high"


def deskew(image: Image.Image, max_degrees: float = 5.0) -> tuple[Image.Image, float]:
    """小角度偏斜校正：±max 内搜 0.5° 步长，取行投影方差最大的角度。返回 (图, 顺时针校正角)，顺时针为正。"""
    gray = image.convert("L")
    scale = 700 / max(gray.size)  # 保持宽高比：压成正方形会把斜率缩放 W/H 倍，搜出的角度套回原图不足/过度
    size = (round(gray.size[0] * scale), round(gray.size[1] * scale))
    small = np.asarray(gray.resize(size, Image.Resampling.LANCZOS))
    binary = ink_mask(small)
    if binary is None:
        return image, 0.0

    def projection_variance(angle: float) -> float:
        matrix = cv2.getRotationMatrix2D((size[0] / 2, size[1] / 2), angle, 1.0)
        rotated = cv2.warpAffine(binary, matrix, size, flags=cv2.INTER_NEAREST, borderValue=0)
        return float(rotated.sum(axis=1, dtype=np.float64).var())

    base = projection_variance(0.0)
    best = max(np.arange(-max_degrees, max_degrees + 0.01, 0.5), key=projection_variance)
    if abs(float(best)) < 0.25 or projection_variance(float(best)) <= base * 1.05:
        return image, 0.0  # 不足半度或改善不明显：不动
    correction_cw = -float(best)  # best 是 cv2/PIL 的逆时针角；等比缩放不改斜率角，直接取负换成顺时针
    corrected = image.rotate(-correction_cw, resample=Image.Resampling.BICUBIC,
                             expand=True, fillcolor="white")
    return corrected, correction_cw
