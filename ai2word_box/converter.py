"""将解析后的 Markdown + LaTeX AST 渲染为规范、高颜值 .docx 文档。

核心特性：
- 原生 Word 可编辑 OMML 公式 (<m:oMath> / <m:oMathPara>)，绝不截图贴糊图
- 精准学术三线表（顶线 1.5pt、表头底线 0.75pt、底线 1.5pt，无竖线）与商务/公文表格
- 等宽字体浅灰底框代码块、左侧色带引用块、多级标题自动带大纲层级（支持 Word 目录）
- 严格区分中文东亚字体与西文字体，杜绝中文乱码和字号错位
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import List, Optional, Union

from docx import Document
from docx.enum.table import WD_ALIGN_VERTICAL, WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_LINE_SPACING
from docx.oxml import OxmlElement, parse_xml
from docx.oxml.ns import nsdecls, qn
from docx.shared import Cm, Pt, RGBColor

from .omml import latex_to_omml
from .parser import (
    BlockNode,
    CodeBlock,
    CodeSpan,
    HeadingBlock,
    HorizontalRuleBlock,
    InlineMathSpan,
    InlineNode,
    LinkSpan,
    ListBlock,
    MathBlock,
    ParagraphBlock,
    QuoteBlock,
    TableBlock,
    TextSpan,
    parse_markdown,
)
from .templates import HeadingSpec, StyleTemplate, get_template


@dataclass
class ConversionOptions:
    """导出排版微调选项。"""

    template: str = "academic"
    add_page_numbers: bool = True
    table_style_override: Optional[str] = None  # None | three_line | grid | business
    first_line_indent_override: Optional[bool] = None  # None=跟随模板
    header_text: str = ""
    math_size_override_pt: Optional[float] = None


@dataclass
class ConversionStats:
    """单次文档转换统计，用于 GUI 反馈与自动化验证。"""

    template_key: str
    template_name: str
    headings: int = 0
    paragraphs: int = 0
    inline_maths: int = 0
    block_maths: int = 0
    tables: int = 0
    code_blocks: int = 0
    list_items: int = 0
    quotes: int = 0
    warnings: List[str] = field(default_factory=list)

    @property
    def total_maths(self) -> int:
        return self.inline_maths + self.block_maths


def _rgb(hex_str: str) -> RGBColor:
    cleaned = hex_str.lstrip("#")
    return RGBColor(int(cleaned[0:2], 16), int(cleaned[2:4], 16), int(cleaned[4:6], 16))


def _set_run_fonts(run, font_cn: str, font_en: str) -> None:
    """同时设置西文字体与东亚中文字体，确保 Word / WPS 显示一致。"""
    run.font.name = font_en
    rpr = run._r.get_or_add_rPr()
    rfonts = rpr.find(qn("w:rFonts"))
    if rfonts is None:
        rfonts = OxmlElement("w:rFonts")
        rpr.insert(0, rfonts)
    rfonts.set(qn("w:ascii"), font_en)
    rfonts.set(qn("w:hAnsi"), font_en)
    rfonts.set(qn("w:cs"), font_en)
    rfonts.set(qn("w:eastAsia"), font_cn)


def _set_run_shading(run, fill_hex: str) -> None:
    rpr = run._r.get_or_add_rPr()
    shd = parse_xml(f'<w:shd {nsdecls("w")} w:val="clear" w:color="auto" w:fill="{fill_hex}"/>')
    rpr.append(shd)


def _set_paragraph_shading(paragraph, fill_hex: str) -> None:
    ppr = paragraph._p.get_or_add_pPr()
    shd = parse_xml(f'<w:shd {nsdecls("w")} w:val="clear" w:color="auto" w:fill="{fill_hex}"/>')
    ppr.append(shd)


def _set_paragraph_border(
    paragraph,
    *,
    bottom: Optional[tuple] = None,
    left: Optional[tuple] = None,
) -> None:
    ppr = paragraph._p.get_or_add_pPr()
    pbdr = OxmlElement("w:pBdr")
    if left is not None:
        color, sz, space = left
        el = OxmlElement("w:left")
        el.set(qn("w:val"), "single")
        el.set(qn("w:sz"), str(sz))
        el.set(qn("w:space"), str(space))
        el.set(qn("w:color"), color)
        pbdr.append(el)
    if bottom is not None:
        color, sz, space = bottom
        el = OxmlElement("w:bottom")
        el.set(qn("w:val"), "single")
        el.set(qn("w:sz"), str(sz))
        el.set(qn("w:space"), str(space))
        el.set(qn("w:color"), color)
        pbdr.append(el)
    ppr.append(pbdr)


def _set_paragraph_outline_level(paragraph, level_zero_based: int) -> None:
    """设置段落大纲级别（0~8），让 Word 导航窗格和自动目录直接识别。"""
    ppr = paragraph._p.get_or_add_pPr()
    lvl = OxmlElement("w:outlineLvl")
    lvl.set(qn("w:val"), str(max(0, min(8, level_zero_based))))
    ppr.append(lvl)


def _set_cell_shading(cell, fill_hex: str) -> None:
    tcpr = cell._tc.get_or_add_tcPr()
    shd = parse_xml(f'<w:shd {nsdecls("w")} w:val="clear" w:color="auto" w:fill="{fill_hex}"/>')
    tcpr.append(shd)


def _set_cell_margins(cell, *, top: int = 80, bottom: int = 80, left: int = 120, right: int = 120) -> None:
    tcpr = cell._tc.get_or_add_tcPr()
    tc_mar = OxmlElement("w:tcMar")
    for side, val in (("top", top), ("bottom", bottom), ("left", left), ("right", right)):
        node = OxmlElement(f"w:{side}")
        node.set(qn("w:w"), str(val))
        node.set(qn("w:type"), "dxa")
        tc_mar.append(node)
    tcpr.append(tc_mar)


def _set_cell_borders(cell, **borders) -> None:
    """为单个单元格设置边框，每项为 (val, sz, color)。"""
    tcpr = cell._tc.get_or_add_tcPr()
    tc_bdr = tcpr.find(qn("w:tcBorders"))
    if tc_bdr is None:
        tc_bdr = OxmlElement("w:tcBorders")
        tcpr.append(tc_bdr)
    for side, spec in borders.items():
        val, sz, color = spec
        el = tc_bdr.find(qn(f"w:{side}"))
        if el is None:
            el = OxmlElement(f"w:{side}")
            tc_bdr.append(el)
        el.set(qn("w:val"), val)
        if val != "none":
            el.set(qn("w:sz"), str(sz))
            el.set(qn("w:space"), "0")
            el.set(qn("w:color"), color)


def _set_table_borders(table, **borders) -> None:
    """为整张表格设置 tblBorders，每项为 (val, sz, color)。"""
    tbl_pr = table._tbl.tblPr
    old = tbl_pr.find(qn("w:tblBorders"))
    if old is not None:
        tbl_pr.remove(old)
    tbl_bdr = OxmlElement("w:tblBorders")
    for side in ("top", "left", "bottom", "right", "insideH", "insideV"):
        spec = borders.get(side, ("none", 0, "auto"))
        val, sz, color = spec
        el = OxmlElement(f"w:{side}")
        el.set(qn("w:val"), val)
        if val != "none":
            el.set(qn("w:sz"), str(sz))
            el.set(qn("w:space"), "0")
            el.set(qn("w:color"), color)
        tbl_bdr.append(el)
    tbl_pr.append(tbl_bdr)


def _set_table_width_pct(table, pct: int = 5000) -> None:
    """设置表格宽度为 100%（5000 表示 100%，单位 1/50 百分比）。"""
    tbl_pr = table._tbl.tblPr
    tbl_w = tbl_pr.find(qn("w:tblW"))
    if tbl_w is None:
        tbl_w = OxmlElement("w:tblW")
        tbl_pr.append(tbl_w)
    tbl_w.set(qn("w:w"), str(pct))
    tbl_w.set(qn("w:type"), "pct")


def _mark_row_as_header(row) -> None:
    """设置表头跨页自动重复。"""
    tr_pr = row._tr.get_or_add_trPr()
    tr_pr.append(OxmlElement("w:tblHeader"))


def _add_page_number_field(paragraph, font_cn: str, font_en: str) -> None:
    """在页脚段落插入 Word 原生 PAGE 域代码。"""
    paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
    run_pre = paragraph.add_run("- ")
    _set_run_fonts(run_pre, font_cn, font_en)
    run_pre.font.size = Pt(9.5)
    run_pre.font.color.rgb = _rgb("64748B")

    run_fld = paragraph.add_run()
    _set_run_fonts(run_fld, font_cn, font_en)
    run_fld.font.size = Pt(9.5)
    run_fld.font.color.rgb = _rgb("64748B")

    fld_begin = OxmlElement("w:fldChar")
    fld_begin.set(qn("w:fldCharType"), "begin")
    instr = OxmlElement("w:instrText")
    instr.set(qn("xml:space"), "preserve")
    instr.text = " PAGE "
    fld_sep = OxmlElement("w:fldChar")
    fld_sep.set(qn("w:fldCharType"), "separate")
    fld_end = OxmlElement("w:fldChar")
    fld_end.set(qn("w:fldCharType"), "end")

    run_fld._r.append(fld_begin)
    run_fld._r.append(instr)
    run_fld._r.append(fld_sep)
    run_fld._r.append(fld_end)

    run_post = paragraph.add_run(" -")
    _set_run_fonts(run_post, font_cn, font_en)
    run_post.font.size = Pt(9.5)
    run_post.font.color.rgb = _rgb("64748B")


class MarkdownToDocxConverter:
    """将 Markdown + LaTeX 文本渲染为排版规范的 Word `.docx` 文档。"""

    def __init__(self, options: Optional[ConversionOptions] = None) -> None:
        self.options = options or ConversionOptions()
        self.template: StyleTemplate = get_template(self.options.template)

    @property
    def _effective_table_style(self) -> str:
        return self.options.table_style_override or self.template.table_style

    @property
    def _effective_math_size(self) -> float:
        return self.options.math_size_override_pt or self.template.math_size_pt

    def convert_to_document(self, markdown_text: str) -> tuple[Document, ConversionStats]:
        """转换并返回内存中的 python-docx Document 对象及统计信息。"""
        doc = Document()
        stats = ConversionStats(
            template_key=self.template.key,
            template_name=self.template.name,
        )
        self._configure_document(doc)

        blocks = parse_markdown(markdown_text)
        for block in blocks:
            self._render_block(doc, block, stats)

        return doc, stats

    def convert_to_file(
        self,
        markdown_text: str,
        output_path: Union[str, Path],
    ) -> ConversionStats:
        """转换并保存至指定 `.docx` 文件路径。"""
        out = Path(output_path)
        out.parent.mkdir(parents=True, exist_ok=True)
        doc, stats = self.convert_to_document(markdown_text)
        doc.save(str(out))
        return stats

    def _configure_document(self, doc: Document) -> None:
        tpl = self.template
        for section in doc.sections:
            section.page_width = Cm(21.0)
            section.page_height = Cm(29.7)
            section.top_margin = Cm(tpl.margin_top_cm)
            section.bottom_margin = Cm(tpl.margin_bottom_cm)
            section.left_margin = Cm(tpl.margin_left_cm)
            section.right_margin = Cm(tpl.margin_right_cm)

            if self.options.header_text.strip():
                hp = section.header.paragraphs[0]
                hp.alignment = WD_ALIGN_PARAGRAPH.RIGHT
                hrun = hp.add_run(self.options.header_text.strip())
                _set_run_fonts(hrun, tpl.body_font_cn, tpl.body_font_en)
                hrun.font.size = Pt(9.0)
                hrun.font.color.rgb = _rgb("64748B")
                _set_paragraph_border(hp, bottom=("CBD5E1", 4, 2))

            if self.options.add_page_numbers:
                fp = section.footer.paragraphs[0]
                _add_page_number_field(fp, tpl.body_font_cn, tpl.body_font_en)

        # 配置默认正文样式 Normal
        normal = doc.styles["Normal"]
        normal.font.name = tpl.body_font_en
        normal.font.size = Pt(tpl.body_size_pt)
        normal.font.color.rgb = _rgb(tpl.body_color_hex)
        rpr = normal.element.get_or_add_rPr()
        rfonts = rpr.find(qn("w:rFonts"))
        if rfonts is None:
            rfonts = OxmlElement("w:rFonts")
            rpr.insert(0, rfonts)
        rfonts.set(qn("w:ascii"), tpl.body_font_en)
        rfonts.set(qn("w:hAnsi"), tpl.body_font_en)
        rfonts.set(qn("w:eastAsia"), tpl.body_font_cn)

    def _apply_body_paragraph_format(self, p, *, indent: bool = True) -> None:
        tpl = self.template
        pf = p.paragraph_format
        pf.space_before = Pt(tpl.paragraph_space_before_pt)
        pf.space_after = Pt(tpl.paragraph_space_after_pt)

        if tpl.line_spacing_rule == "exact":
            pf.line_spacing_rule = WD_LINE_SPACING.EXACTLY
            pf.line_spacing = Pt(tpl.line_spacing_value)
        else:
            pf.line_spacing_rule = WD_LINE_SPACING.MULTIPLE
            pf.line_spacing = tpl.line_spacing_value

        use_indent = indent
        if self.options.first_line_indent_override is not None:
            use_indent = indent and self.options.first_line_indent_override

        if use_indent and tpl.first_line_indent_pt > 0:
            pf.first_line_indent = Pt(tpl.first_line_indent_pt)
        else:
            pf.first_line_indent = Pt(0)

        p.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY if tpl.justify_body else WD_ALIGN_PARAGRAPH.LEFT

    def _render_block(self, doc: Document, block: BlockNode, stats: ConversionStats) -> None:
        if isinstance(block, HeadingBlock):
            self._render_heading(doc, block, stats)
        elif isinstance(block, ParagraphBlock):
            self._render_paragraph(doc, block, stats)
        elif isinstance(block, MathBlock):
            self._render_math_block(doc, block, stats)
        elif isinstance(block, CodeBlock):
            self._render_code_block(doc, block, stats)
        elif isinstance(block, TableBlock):
            self._render_table(doc, block, stats)
        elif isinstance(block, ListBlock):
            self._render_list(doc, block, stats)
        elif isinstance(block, QuoteBlock):
            self._render_quote(doc, block, stats)
        elif isinstance(block, HorizontalRuleBlock):
            self._render_hr(doc)

    def _render_inlines(
        self,
        paragraph,
        inlines: List[InlineNode],
        stats: ConversionStats,
        *,
        font_cn: str,
        font_en: str,
        size_pt: float,
        color_hex: str,
        force_bold: bool = False,
        math_size_pt: Optional[float] = None,
    ) -> None:
        tpl = self.template
        eff_math_pt = math_size_pt or self._effective_math_size

        for node in inlines:
            if isinstance(node, TextSpan):
                run = paragraph.add_run(node.text)
                _set_run_fonts(run, font_cn, font_en)
                run.font.size = Pt(size_pt)
                run.font.color.rgb = _rgb(color_hex)
                if force_bold or node.bold:
                    run.bold = True
                if node.italic:
                    run.italic = True
                if node.strike:
                    run.font.strike = True

            elif isinstance(node, CodeSpan):
                run = paragraph.add_run(f" {node.code} ")
                _set_run_fonts(run, tpl.code_font, tpl.code_font)
                run.font.size = Pt(max(8.5, size_pt - 1.0))
                run.font.color.rgb = _rgb(tpl.inline_code_text_hex)
                _set_run_shading(run, tpl.inline_code_bg_hex)

            elif isinstance(node, LinkSpan):
                run = paragraph.add_run(node.text)
                _set_run_fonts(run, font_cn, font_en)
                run.font.size = Pt(size_pt)
                run.font.color.rgb = _rgb(tpl.accent_hex)
                run.underline = True

            elif isinstance(node, InlineMathSpan):
                res = latex_to_omml(node.latex, display=False, math_size_pt=eff_math_pt)
                paragraph._p.append(res.element)
                stats.inline_maths += 1
                if res.warning:
                    stats.warnings.append(res.warning)

    def _render_heading(self, doc: Document, block: HeadingBlock, stats: ConversionStats) -> None:
        tpl = self.template
        lvl = max(1, min(4, block.level))
        spec: HeadingSpec = tpl.headings.get(lvl, tpl.headings[4])

        p = doc.add_paragraph()
        pf = p.paragraph_format
        pf.space_before = Pt(spec.space_before_pt)
        pf.space_after = Pt(spec.space_after_pt)
        pf.keep_with_next = True
        pf.first_line_indent = Pt(spec.first_line_indent_pt)

        align_map = {
            "left": WD_ALIGN_PARAGRAPH.LEFT,
            "center": WD_ALIGN_PARAGRAPH.CENTER,
            "right": WD_ALIGN_PARAGRAPH.RIGHT,
        }
        p.alignment = align_map.get(spec.align, WD_ALIGN_PARAGRAPH.LEFT)
        _set_paragraph_outline_level(p, block.level - 1)

        if spec.bottom_border_hex:
            _set_paragraph_border(p, bottom=(spec.bottom_border_hex, 12, 4))

        self._render_inlines(
            p,
            block.inlines,
            stats,
            font_cn=spec.font_cn,
            font_en=spec.font_en,
            size_pt=spec.size_pt,
            color_hex=spec.color_hex,
            force_bold=spec.bold,
            math_size_pt=spec.size_pt,
        )
        stats.headings += 1

    def _render_paragraph(self, doc: Document, block: ParagraphBlock, stats: ConversionStats) -> None:
        tpl = self.template
        p = doc.add_paragraph()
        self._apply_body_paragraph_format(p, indent=True)
        self._render_inlines(
            p,
            block.inlines,
            stats,
            font_cn=tpl.body_font_cn,
            font_en=tpl.body_font_en,
            size_pt=tpl.body_size_pt,
            color_hex=tpl.body_color_hex,
        )
        stats.paragraphs += 1

    def _render_math_block(self, doc: Document, block: MathBlock, stats: ConversionStats) -> None:
        p = doc.add_paragraph()
        pf = p.paragraph_format
        pf.space_before = Pt(6.0)
        pf.space_after = Pt(6.0)
        pf.first_line_indent = Pt(0)
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER

        res = latex_to_omml(block.latex, display=True, math_size_pt=self._effective_math_size)
        p._p.append(res.element)
        stats.block_maths += 1
        if res.warning:
            stats.warnings.append(res.warning)

    def _render_code_block(self, doc: Document, block: CodeBlock, stats: ConversionStats) -> None:
        tpl = self.template
        # 用单单元格边框表格包裹代码块，观感整洁不碎裂
        tbl = doc.add_table(rows=1, cols=1)
        tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
        _set_table_width_pct(tbl, 5000)
        _set_table_borders(
            tbl,
            top=("single", 4, tpl.code_border_hex),
            bottom=("single", 4, tpl.code_border_hex),
            left=("single", 12, tpl.accent_hex),
            right=("single", 4, tpl.code_border_hex),
            insideH=("none", 0, "auto"),
            insideV=("none", 0, "auto"),
        )
        cell = tbl.cell(0, 0)
        _set_cell_shading(cell, tpl.code_bg_hex)
        _set_cell_margins(cell, top=110, bottom=110, left=160, right=140)

        first_p = cell.paragraphs[0]
        if block.language:
            first_p.paragraph_format.space_before = Pt(0)
            first_p.paragraph_format.space_after = Pt(4)
            lang_run = first_p.add_run(block.language.upper())
            _set_run_fonts(lang_run, tpl.code_font, tpl.code_font)
            lang_run.font.size = Pt(8.0)
            lang_run.bold = True
            lang_run.font.color.rgb = _rgb("64748B")
            code_p = cell.add_paragraph()
        else:
            code_p = first_p

        code_p.paragraph_format.space_before = Pt(0)
        code_p.paragraph_format.space_after = Pt(0)
        code_p.paragraph_format.line_spacing_rule = WD_LINE_SPACING.MULTIPLE
        code_p.paragraph_format.line_spacing = 1.15

        code_lines = block.code.split("\n")
        for idx, code_line in enumerate(code_lines):
            run = code_p.add_run(code_line)
            _set_run_fonts(run, tpl.code_font, tpl.code_font)
            run.font.size = Pt(tpl.code_size_pt)
            run.font.color.rgb = _rgb(tpl.code_text_hex)
            if idx < len(code_lines) - 1:
                run.add_break()

        # 代码块后增加小呼吸空隙
        spacer = doc.add_paragraph()
        spacer.paragraph_format.space_before = Pt(0)
        spacer.paragraph_format.space_after = Pt(4)
        stats.code_blocks += 1

    def _render_table(self, doc: Document, block: TableBlock, stats: ConversionStats) -> None:
        tpl = self.template
        style_mode = self._effective_table_style
        col_count = len(block.headers)
        if col_count == 0:
            return

        total_rows = 1 + len(block.rows)
        tbl = doc.add_table(rows=total_rows, cols=col_count)
        tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
        _set_table_width_pct(tbl, 5000)

        align_map = {
            "left": WD_ALIGN_PARAGRAPH.LEFT,
            "center": WD_ALIGN_PARAGRAPH.CENTER,
            "right": WD_ALIGN_PARAGRAPH.RIGHT,
        }

        if style_mode == "three_line":
            # 学术三线表：顶线 1.5pt(12)，底线 1.5pt(12)，表头底线 0.75pt(6)，其余无框线
            _set_table_borders(
                tbl,
                top=("single", 12, "000000"),
                bottom=("single", 12, "000000"),
                left=("none", 0, "auto"),
                right=("none", 0, "auto"),
                insideH=("none", 0, "auto"),
                insideV=("none", 0, "auto"),
            )
            header_bg = None
            header_text_hex = "000000"
            stripe_bg = None
        elif style_mode == "business":
            _set_table_borders(
                tbl,
                top=("single", 8, "1E3A8A"),
                bottom=("single", 8, "1E3A8A"),
                left=("none", 0, "auto"),
                right=("none", 0, "auto"),
                insideH=("single", 4, "CBD5E1"),
                insideV=("single", 4, "E2E8F0"),
            )
            header_bg = "1E3A8A"
            header_text_hex = "FFFFFF"
            stripe_bg = "F8FAFC"
        else:
            # 标准全框线（公文/通用）
            _set_table_borders(
                tbl,
                top=("single", 6, "000000"),
                bottom=("single", 6, "000000"),
                left=("single", 6, "000000"),
                right=("single", 6, "000000"),
                insideH=("single", 4, "000000"),
                insideV=("single", 4, "000000"),
            )
            header_bg = "F3F4F6"
            header_text_hex = "000000"
            stripe_bg = None

        # 渲染表头行
        header_row = tbl.rows[0]
        _mark_row_as_header(header_row)
        for c_idx, header_inlines in enumerate(block.headers):
            cell = header_row.cells[c_idx]
            cell.vertical_alignment = WD_ALIGN_VERTICAL.CENTER
            _set_cell_margins(cell, top=80, bottom=80, left=100, right=100)
            if header_bg:
                _set_cell_shading(cell, header_bg)
            if style_mode == "three_line":
                _set_cell_borders(cell, bottom=("single", 6, "000000"))

            p = cell.paragraphs[0]
            p.paragraph_format.space_before = Pt(0)
            p.paragraph_format.space_after = Pt(0)
            p.paragraph_format.first_line_indent = Pt(0)
            p.alignment = (
                WD_ALIGN_PARAGRAPH.CENTER
                if style_mode == "three_line"
                else align_map.get(block.alignments[c_idx], WD_ALIGN_PARAGRAPH.CENTER)
            )
            self._render_inlines(
                p,
                header_inlines,
                stats,
                font_cn=tpl.body_font_cn,
                font_en=tpl.body_font_en,
                size_pt=tpl.table_font_size_pt,
                color_hex=header_text_hex,
                force_bold=True,
                math_size_pt=tpl.table_font_size_pt,
            )

        # 渲染数据行
        for r_idx, row_cells in enumerate(block.rows):
            row = tbl.rows[r_idx + 1]
            use_stripe = bool(stripe_bg and r_idx % 2 == 1)
            for c_idx, cell_inlines in enumerate(row_cells):
                cell = row.cells[c_idx]
                cell.vertical_alignment = WD_ALIGN_VERTICAL.CENTER
                _set_cell_margins(cell, top=65, bottom=65, left=100, right=100)
                if use_stripe and stripe_bg:
                    _set_cell_shading(cell, stripe_bg)

                p = cell.paragraphs[0]
                p.paragraph_format.space_before = Pt(0)
                p.paragraph_format.space_after = Pt(0)
                p.paragraph_format.first_line_indent = Pt(0)
                default_align = WD_ALIGN_PARAGRAPH.CENTER if style_mode == "three_line" else WD_ALIGN_PARAGRAPH.LEFT
                p.alignment = align_map.get(block.alignments[c_idx], default_align)
                self._render_inlines(
                    p,
                    cell_inlines,
                    stats,
                    font_cn=tpl.body_font_cn,
                    font_en=tpl.body_font_en,
                    size_pt=tpl.table_font_size_pt,
                    color_hex=tpl.body_color_hex,
                    math_size_pt=tpl.table_font_size_pt,
                )

        # 表格后留微间距
        spacer = doc.add_paragraph()
        spacer.paragraph_format.space_before = Pt(0)
        spacer.paragraph_format.space_after = Pt(4)
        stats.tables += 1

    def _render_list(self, doc: Document, block: ListBlock, stats: ConversionStats) -> None:
        tpl = self.template
        bullets = ["•", "◦", "▪"]
        for item in block.items:
            p = doc.add_paragraph()
            self._apply_body_paragraph_format(p, indent=False)
            left_indent_pt = 18.0 + item.level * 18.0
            p.paragraph_format.left_indent = Pt(left_indent_pt)
            p.paragraph_format.first_line_indent = Pt(-14.0)
            p.paragraph_format.space_after = Pt(2.0)

            prefix_text = f"{item.marker} " if block.ordered else f"{bullets[item.level % len(bullets)]} "
            prefix_run = p.add_run(prefix_text)
            _set_run_fonts(prefix_run, tpl.body_font_cn, tpl.body_font_en)
            prefix_run.font.size = Pt(tpl.body_size_pt)
            prefix_run.font.color.rgb = _rgb(tpl.accent_hex if tpl.key == "business" else tpl.body_color_hex)
            if block.ordered and tpl.key == "business":
                prefix_run.bold = True

            self._render_inlines(
                p,
                item.inlines,
                stats,
                font_cn=tpl.body_font_cn,
                font_en=tpl.body_font_en,
                size_pt=tpl.body_size_pt,
                color_hex=tpl.body_color_hex,
            )
            stats.list_items += 1

    def _render_quote(self, doc: Document, block: QuoteBlock, stats: ConversionStats) -> None:
        tpl = self.template
        for inlines in block.paragraphs:
            p = doc.add_paragraph()
            self._apply_body_paragraph_format(p, indent=False)
            p.paragraph_format.left_indent = Pt(14.0)
            p.paragraph_format.right_indent = Pt(8.0)
            p.paragraph_format.space_before = Pt(3.0)
            p.paragraph_format.space_after = Pt(4.0)
            _set_paragraph_shading(p, tpl.quote_bg_hex)
            _set_paragraph_border(p, left=(tpl.quote_border_hex, 18, 8))
            self._render_inlines(
                p,
                inlines,
                stats,
                font_cn=tpl.body_font_cn,
                font_en=tpl.body_font_en,
                size_pt=max(10.0, tpl.body_size_pt - 0.5),
                color_hex=tpl.quote_text_hex,
            )
        stats.quotes += 1

    def _render_hr(self, doc: Document) -> None:
        p = doc.add_paragraph()
        p.paragraph_format.space_before = Pt(4)
        p.paragraph_format.space_after = Pt(4)
        _set_paragraph_border(p, bottom=("CBD5E1", 6, 1))
