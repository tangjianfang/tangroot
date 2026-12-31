"""预处理各步骤的单元测试。测试图用 helpers 造，不依赖真实资料。"""
import numpy as np
from PIL import Image

from tangroot.prep.metrics import ink_mask, is_blank
from tangroot.prep.normalize import load_rgb

from helpers import text_page


def test_load_rgb_按_EXIF_转正(tmp_path):
    stored = text_page(rows=4, cols=8, page=600).crop((0, 0, 600, 400))  # 600×400 非正方形
    exif = Image.Exif()
    exif[274] = 6  # Orientation: 顺时针转 90° 才正
    path = tmp_path / "a.jpg"
    stored.save(path, exif=exif)
    upright = stored.transpose(Image.Transpose.ROTATE_270)  # Orientation=6 的转正参考，400×600
    with load_rgb(path) as loaded:
        assert loaded.mode == "RGB"  # 契约：返回 RGB
        assert loaded.size == (400, 600) == upright.size  # 尺寸随标签互换，不再是旋转态
        # 像素内容与转正参考一致（JPEG 有损，允许小误差；转 int 避免 uint8 相减回绕）
        assert np.abs(np.asarray(loaded, dtype=np.int16)
                      - np.asarray(upright.convert("RGB"), dtype=np.int16)).mean() < 5


def test_load_rgb_超长边时只缩不放(tmp_path):
    image = text_page(rows=4, cols=8, page=2000)
    path = tmp_path / "b.png"
    image.save(path)
    with load_rgb(path, long_side=1000) as loaded:
        assert max(loaded.size) == 1000
    with load_rgb(path, long_side=4000) as loaded:
        assert max(loaded.size) == 2000  # 只缩不放


def test_墨迹掩码_纯色图返回_None():
    flat = np.full((200, 300), 200, dtype=np.uint8)
    assert ink_mask(flat) is None
    page = np.asarray(text_page(rows=4, cols=8, page=600).convert("L"))
    mask = ink_mask(page)
    assert mask is not None and mask.mean() > 0  # 有前景
    assert (mask[80:100, 80:100] == 255).all()  # 墨块内部（块位于 60..100）=255
    assert (mask[10:30, 10:30] == 0).all()  # 边距空白背景=0


def test_空白判定():
    blank = Image.new("L", (600, 400), 245)
    assert is_blank(blank)
    assert not is_blank(text_page(rows=4, cols=8, page=600))


def test_判向_正向横排页():
    from tangroot.prep.orient import detect_rotation

    degrees, confidence = detect_rotation(text_page(rows=10, cols=6, size=(800, 1100), char=40, head_heavy=True))
    assert (degrees, confidence) == (0, "high")


def test_判向_旋转九十度能转回来():
    from tangroot.prep.orient import detect_rotation

    image = text_page(rows=10, cols=6, size=(800, 1100), char=40, head_heavy=True)
    sideways = image.rotate(90, expand=True)  # 逆时针转 90 的图，顺时针转 90 归正
    degrees, confidence = detect_rotation(sideways)
    assert (degrees, confidence) == (90, "high")


def test_判向_倒置页判出一百八十度():
    from tangroot.prep.orient import detect_rotation

    degrees, confidence = detect_rotation(
        text_page(rows=16, cols=6, size=(800, 1100), char=40, head_heavy=True, upside_down=True))
    assert (degrees, confidence) == (180, "high")  # 页眉在页尾、质心偏下，必须判出，不再接受 low 兜底


def test_判向_横竖两个方向都稳定():
    from tangroot.prep.orient import detect_rotation

    for angle, expect in ((0, 0), (90, 90), (180, 180), (270, 270)):
        image = text_page(rows=12, cols=6, size=(800, 1100), char=40, head_heavy=True, rotate=angle)
        degrees, confidence = detect_rotation(image)
        assert (degrees, confidence) == (expect, "high"), f"rotate={angle}"


def test_判向_近纯色图标记不可靠():
    from tangroot.prep.orient import detect_rotation

    degrees, confidence = detect_rotation(Image.new("L", (600, 400), 240))
    assert (degrees, confidence) == (0, "low")


def test_判向_直立竖排页不被旋转():
    from tangroot.prep.orient import detect_rotation

    image = text_page(rows=12, cols=10, size=(800, 1100), char=40, head_heavy=True, vertical=True)
    degrees, confidence = detect_rotation(image)
    assert (degrees, confidence) == (0, "high")


def test_判向_竖排页倒置判出一百八十度():
    from tangroot.prep.orient import detect_rotation

    image = text_page(rows=12, cols=10, size=(800, 1100), char=40, head_heavy=True,
                      vertical=True, upside_down=True)
    degrees, confidence = detect_rotation(image)
    assert (degrees, confidence) == (180, "high")


def test_偏斜校正_零点五度歪斜被拉直():
    from tangroot.prep.orient import deskew

    skewed = text_page(rows=10, cols=6, page=800, skew=1.5)
    corrected, angle = deskew(skewed, max_degrees=5.0)
    assert abs(angle) >= 0.75  # 找到了明显歪角
    assert corrected.size[0] >= skewed.size[0]  # expand=True 画布不缩
    _, angle = deskew(text_page(rows=10, cols=6, size=(800, 1100), char=40, skew=1.5), max_degrees=5.0)
    assert abs(angle) >= 1.25  # 非正方形页：压成正方形再搜会把 1.5° 报成 1.0°，等比缩放后应接近 1.5°


def test_裁边_去掉四周背景留边距():
    from tangroot.prep.crop import autocrop, ink_bbox

    page = text_page(rows=6, cols=4, page=600)
    framed = Image.new("L", (900, 900), 250)  # 大幅白背景
    framed.paste(page, (200, 250))
    x0, y0, x1, y1 = ink_bbox(framed)
    assert 150 <= x0 <= 250 and 200 <= y0 <= 300  # 内容包围盒附近
    cropped = autocrop(framed)
    assert cropped.width < 700 and cropped.height < 700  # 背景被裁掉
    assert cropped.width > 380  # 但留了边距，内容没被切


def test_裁边_零星噪点不参与包围盒():
    from tangroot.prep.crop import ink_bbox
    from PIL import ImageDraw

    page = text_page(rows=6, cols=4, page=600)
    framed = Image.new("L", (1200, 1200), 250)
    framed.paste(page, (300, 300))
    draw = ImageDraw.Draw(framed)
    draw.point((50, 50), fill=0)  # 单像素噪点
    draw.rectangle([1100, 1100, 1102, 1102], fill=0)  # 3×3 噪点
    x0, y0, x1, y1 = ink_bbox(framed)
    assert x0 > 150 and y0 > 150  # 噪点没有被当成内容
    assert x1 < 1000 and y1 < 1000  # 右下角的 3×3 噪点同样不在包围盒内


def test_裁边_暗带不吞掉正文():
    from PIL import ImageDraw

    from tangroot.prep.crop import ink_bbox

    page = text_page(rows=6, cols=4, page=600)
    framed = Image.new("L", (1600, 1200), 250)
    framed.paste(page, (150, 100))
    draw = ImageDraw.Draw(framed)
    draw.rectangle([850, 0, 1600, 1200], fill=30)  # 右侧整条黑边 900 000 px：旧阈值 max*0.002=1800 下字块(1681)全被滤成「噪点」
    x0, y0, x1, y1 = ink_bbox(framed)
    assert x0 <= 210 and y0 <= 160  # 正文墨迹左上 (210,160) 仍在包围盒内；若正文被滤 x0 会跳到 ~826


def test_裁边_无墨迹返回_None():
    from PIL import ImageDraw

    from tangroot.prep.crop import ink_bbox

    assert ink_bbox(Image.new("L", (400, 300), 240)) is None
    # 亮底 + 零星小噪点、无大连通域：全是噪点不算内容（噪点要够 ink_mask 的 std≥8 守卫，掩码才不是 None）
    noisy = Image.new("L", (300, 300), 250)
    draw = ImageDraw.Draw(noisy)
    for i in range(4):
        for j in range(4):
            draw.rectangle([20 + 70 * i, 20 + 70 * j, 22 + 70 * i, 22 + 70 * j], fill=0)  # 16 个 3×3 噪点
    assert ink_bbox(noisy) is None
    # 极小图：单个 3×3 点过了「最大域占比」守卫，但低于噪点绝对下限，滤完为空也要返回 None 而不是抛 ValueError
    tiny = Image.new("L", (60, 60), 250)
    ImageDraw.Draw(tiny).rectangle([20, 20, 22, 22], fill=0)
    assert ink_bbox(tiny) is None


def test_增强_黄化背景拉平且墨迹保留():
    from tangroot.prep.enhance import enhance

    page = np.asarray(text_page(rows=6, cols=4).convert("L"))  # 默认 page=2000：41px 墨块在 500px 小图上仅 ~10px，远小于核(33)，闭运算填得平
    yellowed = (page * 0.72 + 55).astype(np.uint8)  # 整体压暗发黄：黑字变 77、白纸变 224
    result = np.asarray(enhance(Image.fromarray(yellowed, "L")))
    ink = page < 128  # 用原图掩码断言，不用结果自身筛选：否则被抹白的墨迹会落进 paper 一侧，断言循环成立
    paper = ~ink
    assert result[ink].mean() < 60  # 墨迹仍深
    assert (result[ink] > 128).mean() < 0.05  # 墨迹几乎没被抹白
    assert result[paper].mean() > 200  # 纸面接近白
    assert result.shape[:2] == page.shape[:2] and result.dtype == np.uint8
    assert enhance(Image.new("L", (400, 300), 200)).mode == "L"  # 近纯色图也返回 L 模式


def test_增强_非均匀光照暗侧也拉平():
    from tangroot.prep.enhance import enhance

    page = np.asarray(text_page(rows=6, cols=4).convert("L")).astype(np.float32)
    gradient = np.linspace(0, 70, page.shape[1], dtype=np.float32)  # 左暗右亮的横向光梯度
    shaded = np.clip(page * 0.6 + 40 + gradient[None, :], 0, 255).astype(np.uint8)
    result = np.asarray(enhance(Image.fromarray(shaded, "L")))
    ink = page < 128
    half = page.shape[1] // 2
    dark_side_paper = (~ink)[:, :half]  # 暗侧纸面
    assert result[:, :half][dark_side_paper].mean() > 180  # 「只拉伸不拉平」的实现这里过不去
    assert result[ink].mean() < 80


def test_增强_实心印章不被抹白():
    from PIL import ImageDraw

    from tangroot.prep.enhance import enhance

    page = np.asarray(text_page(rows=6, cols=4).convert("L"))
    stamped = Image.fromarray(page, "L")
    ImageDraw.Draw(stamped).rectangle([800, 800, 1000, 1000], fill=110)  # 200px 实心「印章」：小图上 ~50px > 核(33)，闭运算填不平
    result = np.asarray(enhance(stamped))
    seal = np.asarray(stamped) == 110
    assert result[seal].mean() < 170  # 若无背景下限，background≈印面自身 → 比值≈1 → 印面被归一化到 >200


CFG = {
    "preprocess": {
        "thumb_long_edge": 420, "read_long_edge": 1568,
        "char_height_target": {"handwritten": 36, "printed": 24},
        "tiles_max": 12, "tile_overlap_ratio": 0.08,
    },
    "budget": {"token_per_px": 750},
}


def test_字高估算_接近真实字块边长():
    from tangroot.prep.metrics import char_height

    page = text_page(rows=10, cols=6, page=2000, char=40)
    estimated = char_height(page)
    assert estimated is not None and 30 <= estimated <= 52


def test_字高估算_碎片噪声不拖垮基线():
    import numpy as np

    from tangroot.prep.metrics import char_height

    page = np.asarray(text_page(rows=10, cols=6, page=2000, char=40).convert("L")).copy()
    rng = np.random.default_rng(11)
    noise = rng.random(page.shape) < 0.004  # 0.4% 像素的孤立碎点：模拟透字与 JPEG 碎片
    page[noise] = 0
    estimated = char_height(Image.fromarray(page, "L"))
    assert estimated is not None and 30 <= estimated <= 52  # 不被 1-3px 碎片拖到个位数


def test_字高估算_巨型暗边不吞掉基线():
    import numpy as np
    from PIL import ImageDraw

    from tangroot.prep.metrics import char_height

    page = np.asarray(text_page(rows=10, cols=6, page=2000, char=40).convert("L")).copy()
    image = Image.fromarray(page, "L")
    ImageDraw.Draw(image).rectangle([0, 0, 2000, 150], fill=20)  # 顶部整条黑边 302k px（75%）：不剔除时基线≈151，带通 [60.4, 377.5] 排除全部 41px 字块
    estimated = char_height(image)
    assert estimated is not None and 30 <= estimated <= 52  # 基线不被黑边推上天


def test_字高估算_照片无文字结构返回_None():
    import numpy as np

    from tangroot.prep.metrics import char_height

    rng = np.random.default_rng(7)
    noisy = Image.fromarray(rng.integers(60, 200, (600, 800), dtype=np.uint8), "L")
    assert char_height(noisy) is None


def test_识读方案_字够大时单页缩档():
    from tangroot.prep.metrics import read_plan

    plan = read_plan(2000, 1500, char_h=60.0, cfg=CFG)
    assert set(plan) == {"mode", "read_width", "read_height", "tiles", "tile_long", "tiles_capped", "est_tokens"}
    assert plan["mode"] == "read" and plan["read_width"] == 1568
    assert plan["est_tokens"] == int(1568 * int(1500 * 1568 / 2000) / 750)


def test_识读方案_密页二维切块与封顶标记():
    from tangroot.prep.metrics import read_plan

    plan = read_plan(3000, 4000, char_h=16.0, cfg=CFG)  # block_long≈697 → cols=5,rows=7=35 → 封顶 12
    assert set(plan) == {"mode", "read_width", "read_height", "tiles", "tile_long", "tiles_capped", "est_tokens"}
    assert plan["mode"] == "tiles" and plan["tiles"] == 12 and plan["tiles_capped"] is True
    assert plan["est_tokens"] == 12 * int(697 * 697 / 750)   # 12 × 647


def test_识读方案_中等密页不封顶():
    from tangroot.prep.metrics import read_plan

    plan = read_plan(2000, 2600, char_h=30.0, cfg=CFG)  # block_long≈1307 → cols=2,rows=3=6
    assert plan["mode"] == "tiles" and plan["tiles"] == 6 and plan["tiles_capped"] is False
    assert plan["tile_long"] == 1307
    assert plan["est_tokens"] == 6 * int(1307 * 1307 / 750)


def test_识读方案_无字高的照片直接缩档():
    from tangroot.prep.metrics import read_plan

    plan = read_plan(3000, 2000, char_h=None, cfg=CFG)
    assert set(plan) == {"mode", "read_width", "read_height", "tiles", "tile_long", "tiles_capped", "est_tokens"}
    assert plan["mode"] == "read" and plan["read_width"] == 1568 and plan["tiles"] == 0


def test_缩略档_长边四百二十(tmp_path):
    from tangroot.prep.metrics import save_thumb

    dst = save_thumb(text_page(rows=10, cols=6, page=2000), tmp_path / "t.jpg")
    with Image.open(dst) as thumb:
        assert max(thumb.size) == 420
