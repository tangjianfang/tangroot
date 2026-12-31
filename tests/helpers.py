"""造测试用的各类文件。"""
import io
from pathlib import Path

import pymupdf
from PIL import Image


def make_image(path: Path, color=(255, 255, 255), size=(320, 240), **save_kwargs) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    Image.new("RGB", size, color).save(path, **save_kwargs)
    return path


def jpeg_bytes(color=(255, 255, 255), size=(64, 48)) -> bytes:
    buffer = io.BytesIO()
    Image.new("RGB", size, color).save(buffer, "JPEG")
    return buffer.getvalue()


def make_pdf(path: Path, text: str = "Tang genealogy test page", pages: int = 1, cjk: bool = False,
             fontsize: int = 11) -> Path:
    """生成文字版 PDF。cjk=True 时用内置中文字体，取出的文字层含中文。"""
    path.parent.mkdir(parents=True, exist_ok=True)
    doc = pymupdf.open()
    for _ in range(pages):
        doc.new_page().insert_text((72, 72), text, fontname="china-s" if cjk else "helv", fontsize=fontsize)
    doc.save(path)
    doc.close()
    return path


def text_page(rows=10, cols=6, page=2000, char=40, ink=30, rotate=0.0, upside_down=False, skew=0.0,
              size=None, head_heavy=False, vertical=False):
    """造一张模拟文字页的灰度图：白底、rows×cols 个墨块当「字」，行距均匀。

    char 字块边长（px）；ink 墨色深度 0-255；rotate 额外整图旋转；
    upside_down 上下倒置（供判向测试）；skew 小角度歪斜。
    size 给定时按 (width, height) 造矩形页（默认 page×page）；
    head_heavy=True 造「上密下空」的页——真实谱页页首有页眉/鱼尾、下部留白，墨迹质心偏上，
    判向测试靠它分辨正倒。页眉条的墨量与一行正文相等（cols×char 宽）：更宽的实心条会盖过
    正文行的投影，把横竖轴向判反。
    vertical=True 造竖排页：不画字块网格，改为每列一条连续竖条（模拟连笔字列内连续）——
    列间留空使 x 向投影有周期、y 向平坦，判向会先选 axis=90，再靠连通域宽高比认出页面其实正立。
    竖条纵向范围与横排网格一致（head_heavy 时只排 3/4、下部留白）；rows 在竖排模式下不用。
    """
    from PIL import ImageDraw

    width, height = size if size is not None else (page, page)
    margin = int(min(width, height) * 0.1)
    grid_height = (height - 2 * margin) * 3 // 4 if head_heavy else height - 2 * margin  # 上密下空：正文只排 3/4
    image = Image.new("L", (width, height), 235)
    draw = ImageDraw.Draw(image)
    if vertical:
        for c in range(cols):
            x = margin + c * (width - 2 * margin) // cols
            draw.rectangle([x, margin, x + max(6, char * 3 // 5), margin + grid_height], fill=ink)
    else:
        for r in range(rows):
            y = margin + r * grid_height // rows
            for c in range(cols):
                x = margin + c * (width - 2 * margin) // cols
                draw.rectangle([x, y, x + char, y + char], fill=ink)
    if head_heavy:  # 页眉条先画，再随 upside_down/rotate 一起转
        bar = cols * char
        draw.rectangle([(width - bar) // 2, margin // 2, (width + bar) // 2, margin // 2 + max(6, char // 2)], fill=ink)
    if upside_down:
        image = image.rotate(180)
    if rotate:
        image = image.rotate(rotate, expand=True, fillcolor=235)
    if skew:
        image = image.rotate(skew, resample=Image.Resampling.BICUBIC, fillcolor=235)
    return image
