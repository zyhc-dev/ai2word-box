"""使用 Pillow 合成高质感 16:9 中文宣传封面图 (1920x1080)。

全程使用 Windows 系统内置微软雅黑字体与矢量几何图形，杜绝任何乱码或豆腐块。
"""

from __future__ import annotations

from pathlib import Path
from PIL import Image, ImageDraw, ImageFilter, ImageFont

REPO_ROOT = Path(__file__).resolve().parent.parent
PREVIEW_PATH = REPO_ROOT / "docs" / "assets" / "gui_main_preview.png"
COVER_PATH = REPO_ROOT / "docs" / "assets" / "cover_16x9.png"

FONT_BOLD = r"C:\Windows\Fonts\msyhbd.ttc"
FONT_REG = r"C:\Windows\Fonts\msyh.ttc"


def _font(path: str, size: int) -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(path, size)


def _draw_lock_icon(draw: ImageDraw.ImageDraw, x: int, y: int, color: tuple[int, int, int]) -> None:
    """绘制简洁清晰的矢量安全锁图标（代替 emoji 避免豆腐块）。"""
    # 锁环
    draw.arc([x + 4, y, x + 18, y + 14], start=180, end=360, fill=color, width=3)
    draw.line([x + 4, y + 7, x + 4, y + 11], fill=color, width=3)
    draw.line([x + 18, y + 7, x + 18, y + 11], fill=color, width=3)
    # 锁体
    draw.rounded_rectangle([x, y + 10, x + 22, y + 25], radius=4, fill=color)
    # 锁孔
    draw.ellipse([x + 9, y + 15, x + 13, y + 19], fill=(236, 253, 245))


def _draw_check_circle(draw: ImageDraw.ImageDraw, cx: int, cy: int, r: int, bg: tuple[int, int, int]) -> None:
    draw.ellipse([cx - r, cy - r, cx + r, cy + r], fill=bg)
    draw.line(
        [(cx - r * 0.42, cy + r * 0.02), (cx - r * 0.1, cy + r * 0.36), (cx + r * 0.45, cy - r * 0.32)],
        fill=(255, 255, 255),
        width=4,
        joint="curve",
    )


def main() -> None:
    W, H = 1920, 1080
    img = Image.new("RGBA", (W, H), (244, 247, 252, 255))
    draw = ImageDraw.Draw(img)

    # 1) 现代浅色商务背景渐变与柔和装饰光斑
    for y in range(H):
        t = y / H
        r = int(246 - 10 * t)
        g = int(249 - 9 * t)
        b = int(255 - 4 * t)
        draw.line([(0, y), (W, y)], fill=(r, g, b, 255))

    # 右上和左下柔和氛围光晕
    glow = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    gdraw = ImageDraw.Draw(glow)
    gdraw.ellipse([1180, -240, 2120, 680], fill=(37, 99, 235, 34))
    gdraw.ellipse([-200, 640, 680, 1340], fill=(16, 185, 129, 26))
    glow = glow.filter(ImageFilter.GaussianBlur(90))
    img = Image.alpha_composite(img, glow)
    draw = ImageDraw.Draw(img)

    # 顶部细强调条
    draw.rectangle([0, 0, W, 10], fill=(29, 78, 216, 255))

    # 2) 左侧高质感中文主视觉文案区 (x: 84 ~ 820)
    left_x = 84

    # 顶部隐私离线徽章
    badge_box = [left_x, 86, left_x + 498, 142]
    draw.rounded_rectangle(badge_box, radius=28, fill=(236, 253, 245, 255), outline=(110, 231, 183, 255), width=2)
    _draw_lock_icon(draw, left_x + 22, 101, (4, 120, 87))
    draw.text(
        (left_x + 56, 98),
        "100% 本地离线运行 · 论文/公文绝不上传",
        font=_font(FONT_BOLD, 23),
        fill=(4, 120, 87, 255),
    )

    # 品牌主标题
    draw.text((left_x, 180), "AI2Word", font=_font(FONT_BOLD, 86), fill=(29, 78, 216, 255))
    draw.text((left_x, 286), "论文 / 公文公式排版助手", font=_font(FONT_BOLD, 56), fill=(15, 23, 42, 255))

    # 痛点副标题
    draw.text(
        (left_x, 376),
        "DeepSeek / ChatGPT / Gemini / Kimi 复制到 Word",
        font=_font(FONT_BOLD, 27),
        fill=(51, 65, 85, 255),
    )
    draw.text(
        (left_x, 420),
        "告别 $...$ 公式乱码 · 消除 Markdown 符号 · 拒绝表格塌陷",
        font=_font(FONT_REG, 25),
        fill=(100, 116, 139, 255),
    )

    # 三大核心卖点白底卡片
    features = [
        ("Word 原生可编辑 OMML 公式", "不是模糊图片！双击直接改分式、矩阵、求和与积分", (29, 78, 216)),
        ("3 套国内高频规范模板", "高校学术三线表 · 机关仿宋公文 · 现代蓝灰商务汇报", (37, 99, 235)),
        ("绿色免安装 · 批量拖拽转换", "单文件双击即用，多篇 .md / .txt 一键秒出 .docx", (5, 150, 105)),
    ]

    card_y = 500
    for title, desc, accent in features:
        card_box = [left_x, card_y, left_x + 716, card_y + 122]
        draw.rounded_rectangle(card_box, radius=18, fill=(255, 255, 255, 245), outline=(226, 232, 240, 255), width=2)
        _draw_check_circle(draw, left_x + 42, card_y + 61, 20, accent)
        draw.text((left_x + 80, card_y + 22), title, font=_font(FONT_BOLD, 27), fill=(15, 23, 42, 255))
        draw.text((left_x + 80, card_y + 68), desc, font=_font(FONT_REG, 21), fill=(71, 85, 105, 255))
        card_y += 144

    # 底部版本与适用平台信息
    draw.text(
        (left_x, 962),
        "Windows 64位免安装绿色版 v1.0  |  零外部依赖（无需 Pandoc / 无需联网）",
        font=_font(FONT_REG, 21),
        fill=(100, 116, 139, 255),
    )

    # 3) 右侧高清软件界面实景展示（带柔和投影和浏览器/应用边框）
    if not PREVIEW_PATH.exists():
        raise FileNotFoundError(f"未找到主界面截图：{PREVIEW_PATH}")

    preview = Image.open(PREVIEW_PATH).convert("RGBA")
    target_w = 1004
    scale = target_w / preview.width
    target_h = int(preview.height * scale)
    preview_resized = preview.resize((target_w, target_h), Image.Resampling.LANCZOS)

    px = 856
    py = int((H - target_h) / 2) + 8

    # 投影层
    shadow_layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    sdraw = ImageDraw.Draw(shadow_layer)
    sdraw.rounded_rectangle(
        [px - 6, py + 16, px + target_w + 14, py + target_h + 28],
        radius=22,
        fill=(15, 23, 42, 58),
    )
    shadow_layer = shadow_layer.filter(ImageFilter.GaussianBlur(24))
    img = Image.alpha_composite(img, shadow_layer)

    # 圆角裁切软件截图
    mask = Image.new("L", (target_w, target_h), 0)
    mdraw = ImageDraw.Draw(mask)
    mdraw.rounded_rectangle([0, 0, target_w, target_h], radius=16, fill=255)
    img.paste(preview_resized, (px, py), mask)

    # 细描边提升锐度
    draw = ImageDraw.Draw(img)
    draw.rounded_rectangle(
        [px, py, px + target_w, py + target_h],
        radius=16,
        outline=(203, 213, 225, 255),
        width=3,
    )

    # 底部右侧小标签
    tag_box = [px + target_w - 310, py + target_h + 26, px + target_w, py + target_h + 74]
    draw.rounded_rectangle(tag_box, radius=24, fill=(29, 78, 216, 255))
    draw.text(
        (px + target_w - 282, py + target_h + 36),
        "软件真实运行界面实拍",
        font=_font(FONT_BOLD, 22),
        fill=(255, 255, 255, 255),
    )

    COVER_PATH.parent.mkdir(parents=True, exist_ok=True)
    img.convert("RGB").save(str(COVER_PATH), "PNG", optimize=True)
    print(f"Generated 16:9 cover: {COVER_PATH} ({W}x{H})")


if __name__ == "__main__":
    main()
