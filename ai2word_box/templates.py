"""国内高频 Word 排版预设样式模板定义。

内置 3 套国内高频场景模板：
1. academic（高校学术论文）：黑体标题 + 宋体小四正文 + 1.5倍行距 + 首行缩进 + 学术三线表
2. official（机关标准公文）：方正/仿宋风 + 规范党政机关层级与固定行距 + 公文框线表
3. business（现代商务汇报）：微软雅黑 + 深海蓝灰配色 + 现代商务斑马纹表格
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple


@dataclass(frozen=True)
class HeadingSpec:
    """各级标题样式配置。"""

    font_cn: str
    font_en: str
    size_pt: float
    bold: bool = True
    color_hex: str = "1F2937"
    align: str = "left"  # left | center | right
    space_before_pt: float = 12.0
    space_after_pt: float = 6.0
    first_line_indent_pt: float = 0.0
    bottom_border_hex: Optional[str] = None


@dataclass(frozen=True)
class StyleTemplate:
    """完整 Word 文档样式模板。"""

    key: str
    name: str
    short_name: str
    tagline: str
    description: str
    accent_hex: str
    # 页面边距（厘米）
    margin_top_cm: float
    margin_bottom_cm: float
    margin_left_cm: float
    margin_right_cm: float
    # 正文字体与段落
    body_font_cn: str
    body_font_en: str
    body_size_pt: float
    body_color_hex: str
    line_spacing_rule: str  # multiple | exact
    line_spacing_value: float  # 倍数或磅值
    first_line_indent_pt: float
    paragraph_space_before_pt: float
    paragraph_space_after_pt: float
    justify_body: bool
    # 代码块与行内代码
    code_font: str
    code_size_pt: float
    code_bg_hex: str
    code_border_hex: str
    code_text_hex: str
    inline_code_bg_hex: str
    inline_code_text_hex: str
    # 引用块
    quote_border_hex: str
    quote_bg_hex: str
    quote_text_hex: str
    # 表格风格
    table_style: str  # three_line | grid | business
    table_font_size_pt: float
    table_header_bg_hex: Optional[str]
    table_header_text_hex: str
    table_stripe_bg_hex: Optional[str]
    table_border_hex: str
    # 公式字体大小（默认跟随正文或微调）
    math_size_pt: float
    # 1~4 级标题规范
    headings: Dict[int, HeadingSpec] = field(default_factory=dict)
    # 适合标签（用于 UI 展示）
    badges: Tuple[str, ...] = ()


TEMPLATES: Dict[str, StyleTemplate] = {
    "academic": StyleTemplate(
        key="academic",
        name="高校学术论文（三线表）",
        short_name="高校学术论文",
        tagline="黑体标题 · 宋体小四 · 1.5倍行距 · 规范三线表",
        description="贴合国内本科/硕博毕业论文与课程论文规范：一级大标题居中黑体，正文宋体小四配 Times New Roman，首行缩进 2 字符，表格默认渲染学术三线表。",
        accent_hex="1E3A8A",
        margin_top_cm=2.54,
        margin_bottom_cm=2.54,
        margin_left_cm=3.17,
        margin_right_cm=3.17,
        body_font_cn="宋体",
        body_font_en="Times New Roman",
        body_size_pt=12.0,  # 小四
        body_color_hex="000000",
        line_spacing_rule="multiple",
        line_spacing_value=1.5,
        first_line_indent_pt=24.0,  # 2 字符
        paragraph_space_before_pt=0.0,
        paragraph_space_after_pt=2.0,
        justify_body=True,
        code_font="Consolas",
        code_size_pt=9.5,
        code_bg_hex="F6F8FA",
        code_border_hex="D0D7DE",
        code_text_hex="24292F",
        inline_code_bg_hex="F1F5F9",
        inline_code_text_hex="B91C1C",
        quote_border_hex="94A3B8",
        quote_bg_hex="F8FAFC",
        quote_text_hex="334155",
        table_style="three_line",
        table_font_size_pt=10.5,  # 五号
        table_header_bg_hex=None,
        table_header_text_hex="000000",
        table_stripe_bg_hex=None,
        table_border_hex="000000",
        math_size_pt=12.0,
        headings={
            1: HeadingSpec(
                font_cn="黑体",
                font_en="Times New Roman",
                size_pt=16.0,  # 三号
                bold=True,
                color_hex="000000",
                align="center",
                space_before_pt=14.0,
                space_after_pt=10.0,
            ),
            2: HeadingSpec(
                font_cn="黑体",
                font_en="Times New Roman",
                size_pt=14.0,  # 四号
                bold=True,
                color_hex="000000",
                align="left",
                space_before_pt=12.0,
                space_after_pt=6.0,
            ),
            3: HeadingSpec(
                font_cn="黑体",
                font_en="Times New Roman",
                size_pt=12.0,  # 小四
                bold=True,
                color_hex="000000",
                align="left",
                space_before_pt=8.0,
                space_after_pt=4.0,
            ),
            4: HeadingSpec(
                font_cn="宋体",
                font_en="Times New Roman",
                size_pt=12.0,
                bold=True,
                color_hex="000000",
                align="left",
                space_before_pt=6.0,
                space_after_pt=2.0,
            ),
        },
        badges=("毕业/期末论文", "学术三线表", "宋体小四"),
    ),
    "official": StyleTemplate(
        key="official",
        name="机关标准公文（仿宋风）",
        short_name="机关标准公文",
        tagline="仿宋三号 · 固定28磅行距 · 规范层级结构",
        description="参照 GB/T 9704 党政机关公文格式美学：主标题小标宋/黑体二号居中，一级标题黑体三号、二级标题楷体三号，正文仿宋三号配固定 28 磅行距，首行缩进 2 字。",
        accent_hex="991B1B",
        margin_top_cm=3.7,
        margin_bottom_cm=3.5,
        margin_left_cm=2.8,
        margin_right_cm=2.6,
        body_font_cn="仿宋",
        body_font_en="Times New Roman",
        body_size_pt=16.0,  # 三号
        body_color_hex="000000",
        line_spacing_rule="exact",
        line_spacing_value=28.0,
        first_line_indent_pt=32.0,  # 2 字符
        paragraph_space_before_pt=0.0,
        paragraph_space_after_pt=0.0,
        justify_body=True,
        code_font="Consolas",
        code_size_pt=10.5,
        code_bg_hex="F7F7F7",
        code_border_hex="CCCCCC",
        code_text_hex="1F2937",
        inline_code_bg_hex="F3F4F6",
        inline_code_text_hex="7F1D1D",
        quote_border_hex="B91C1C",
        quote_bg_hex="FEF2F2",
        quote_text_hex="374151",
        table_style="grid",
        table_font_size_pt=12.0,
        table_header_bg_hex="F3F4F6",
        table_header_text_hex="000000",
        table_stripe_bg_hex=None,
        table_border_hex="000000",
        math_size_pt=14.0,
        headings={
            1: HeadingSpec(
                font_cn="黑体",
                font_en="Times New Roman",
                size_pt=22.0,  # 二号
                bold=True,
                color_hex="000000",
                align="center",
                space_before_pt=12.0,
                space_after_pt=14.0,
            ),
            2: HeadingSpec(
                font_cn="黑体",
                font_en="Times New Roman",
                size_pt=16.0,  # 三号
                bold=False,
                color_hex="000000",
                align="left",
                space_before_pt=8.0,
                space_after_pt=4.0,
                first_line_indent_pt=32.0,
            ),
            3: HeadingSpec(
                font_cn="楷体",
                font_en="Times New Roman",
                size_pt=16.0,  # 三号楷体
                bold=True,
                color_hex="000000",
                align="left",
                space_before_pt=6.0,
                space_after_pt=2.0,
                first_line_indent_pt=32.0,
            ),
            4: HeadingSpec(
                font_cn="仿宋",
                font_en="Times New Roman",
                size_pt=16.0,
                bold=True,
                color_hex="000000",
                align="left",
                space_before_pt=4.0,
                space_after_pt=0.0,
                first_line_indent_pt=32.0,
            ),
        },
        badges=("红头/通知/报告", "仿宋三号", "28磅固定行距"),
    ),
    "business": StyleTemplate(
        key="business",
        name="现代商务汇报（蓝灰配色）",
        short_name="现代商务汇报",
        tagline="微软雅黑 · 深海蓝灰配色 · 商务斑马纹表格",
        description="适合年终总结、项目复盘、方案汇报与述职材料：微软雅黑现代无衬线层次分明，蓝灰配色沉稳高级，段落呼吸感舒适，表格自带深蓝表头与浅灰隔行底纹。",
        accent_hex="1D4ED8",
        margin_top_cm=2.2,
        margin_bottom_cm=2.2,
        margin_left_cm=2.4,
        margin_right_cm=2.4,
        body_font_cn="微软雅黑",
        body_font_en="Calibri",
        body_size_pt=10.5,  # 五号
        body_color_hex="1F2937",
        line_spacing_rule="multiple",
        line_spacing_value=1.35,
        first_line_indent_pt=0.0,
        paragraph_space_before_pt=0.0,
        paragraph_space_after_pt=6.0,
        justify_body=False,
        code_font="Consolas",
        code_size_pt=9.5,
        code_bg_hex="F1F5F9",
        code_border_hex="CBD5E1",
        code_text_hex="0F172A",
        inline_code_bg_hex="EFF6FF",
        inline_code_text_hex="1D4ED8",
        quote_border_hex="2563EB",
        quote_bg_hex="EFF6FF",
        quote_text_hex="1E3A8A",
        table_style="business",
        table_font_size_pt=9.5,
        table_header_bg_hex="1E3A8A",
        table_header_text_hex="FFFFFF",
        table_stripe_bg_hex="F8FAFC",
        table_border_hex="CBD5E1",
        math_size_pt=11.0,
        headings={
            1: HeadingSpec(
                font_cn="微软雅黑",
                font_en="Calibri",
                size_pt=18.0,
                bold=True,
                color_hex="0F172A",
                align="left",
                space_before_pt=14.0,
                space_after_pt=8.0,
                bottom_border_hex="1D4ED8",
            ),
            2: HeadingSpec(
                font_cn="微软雅黑",
                font_en="Calibri",
                size_pt=14.0,
                bold=True,
                color_hex="1E40AF",
                align="left",
                space_before_pt=12.0,
                space_after_pt=6.0,
            ),
            3: HeadingSpec(
                font_cn="微软雅黑",
                font_en="Calibri",
                size_pt=12.0,
                bold=True,
                color_hex="334155",
                align="left",
                space_before_pt=8.0,
                space_after_pt=4.0,
            ),
            4: HeadingSpec(
                font_cn="微软雅黑",
                font_en="Calibri",
                size_pt=10.5,
                bold=True,
                color_hex="475569",
                align="left",
                space_before_pt=6.0,
                space_after_pt=2.0,
            ),
        },
        badges=("年终总结/述职", "微软雅黑", "蓝灰商务风"),
    ),
}


def get_template(key: str) -> StyleTemplate:
    """按模板键名获取样式模板（支持常见中文别名）。"""
    alias_map = {
        "学术": "academic",
        "论文": "academic",
        "高校学术论文": "academic",
        "公文": "official",
        "机关": "official",
        "机关标准公文": "official",
        "商务": "business",
        "汇报": "business",
        "现代商务汇报": "business",
    }
    normalized = alias_map.get(key.strip(), key.strip().lower())
    if normalized not in TEMPLATES:
        available = ", ".join(TEMPLATES.keys())
        raise ValueError(f"未知样式模板 '{key}'，可用模板：{available}")
    return TEMPLATES[normalized]


def list_templates() -> List[StyleTemplate]:
    """返回所有内置预设模板列表（按推荐顺序）。"""
    return [TEMPLATES["academic"], TEMPLATES["official"], TEMPLATES["business"]]
