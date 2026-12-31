"""墨迹包围盒裁边：按 Otsu 墨迹掩码的连通域求内容包围盒，裁掉四周亮色背景与边缘空白，留边距。

注意：暗色黑边、装订阴影同样会被 Otsu 当成墨迹而纳入包围盒——后果是少裁（撑大包围盒），不是错裁。
本模块只保证裁掉亮色背景与空白；暗边交给后续流程处理。
"""
from __future__ import annotations

import cv2
import numpy as np
from PIL import Image

from tangroot.prep.metrics import ink_mask


def ink_bbox(image: Image.Image, margin_ratio: float = 0.015) -> tuple[int, int, int, int] | None:
    """内容包围盒 (x0, y0, x1, y1)，四周留 margin_ratio 比例边距并 clip 到图内。

    噪点过滤：连通域面积 >= max(16, 面积中位数 × 0.1) 才算内容——尺度取中位数而非最大值，
    这样一条大块暗带（也是 Otsu 眼中的「墨迹」）只是众多连通域之一，抬不高阈值、不会反过来
    把正文当噪点滤掉。暗色黑边/装订阴影会撑大包围盒（少裁不错裁），不在本步处理。
    纯色图或只有零星噪点（滤完为空）返回 None。
    """
    gray = np.asarray(image.convert("L"))
    mask = ink_mask(gray)
    if mask is None:
        return None
    count, labels, stats, _ = cv2.connectedComponentsWithStats(mask)
    areas = stats[1:, cv2.CC_STAT_AREA]
    if areas.size == 0 or areas.max() < mask.size * 0.0002:
        return None  # 只有零星噪点，不算内容
    threshold = max(16.0, np.median(areas) * 0.1)
    keep_ids = np.arange(1, count)[areas >= threshold]
    if keep_ids.size == 0:
        return None  # 极小图：过了占比守卫却低于绝对下限，滤完为空
    keep = np.isin(labels, keep_ids)
    ys, xs = np.nonzero(keep)
    x0, x1 = int(xs.min()), int(xs.max()) + 1
    y0, y1 = int(ys.min()), int(ys.max()) + 1
    mx, my = round(image.width * margin_ratio), round(image.height * margin_ratio)
    return max(0, x0 - mx), max(0, y0 - my), min(image.width, x1 + mx), min(image.height, y1 + my)


def autocrop(image: Image.Image, margin_ratio: float = 0.015) -> Image.Image:
    bbox = ink_bbox(image, margin_ratio)
    return image if bbox is None else image.crop(bbox)
