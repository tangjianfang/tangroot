"""增强：灰度化、背景拉平（消除黄化与阴影）、对比度拉伸。默认产增强灰度图，二值图留给备选。"""
from __future__ import annotations

import cv2
import numpy as np
from PIL import Image


def enhance(image: Image.Image) -> Image.Image:
    gray = np.asarray(image.convert("L")).astype(np.float32)
    # 大核闭运算估计纸面亮场：先降采样提速，再放大回去
    scale = 500.0 / max(gray.shape)
    small = cv2.resize(gray, None, fx=scale, fy=scale) if scale < 1 else gray
    kernel = max(3, (max(small.shape) // 15) | 1)
    background = cv2.morphologyEx(small, cv2.MORPH_CLOSE,
                                  cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (kernel, kernel)))
    background = cv2.resize(background, (gray.shape[1], gray.shape[0]),
                            interpolation=cv2.INTER_LINEAR)
    background = np.maximum(background, 0.7 * float(np.median(background)))  # 背景下限：保护印章等实心暗区——闭运算填不平的大块暗区 background≈自身，不设下限会被归一化成白
    flattened = np.clip(gray / np.maximum(background, 1.0) * 255.0, 0, 255)
    low, high = np.percentile(flattened, 1), np.percentile(flattened, 99.5)
    if high - low < 10:  # 几乎单色：不拉伸
        low, high = 0, 255
    stretched = (flattened - low) / max(high - low, 1.0) * 255.0
    return Image.fromarray(np.clip(np.round(stretched), 0, 255).astype(np.uint8), "L")  # round 而非截断：截断整体偏暗 0.5 级
