"""端到端 Word (.docx) 转换、原生 OMML、三线表、3套模板与 CLI 自动化测试。"""

from __future__ import annotations

import zipfile
from pathlib import Path

import pytest
from lxml import etree

from ai2word_box.batch import convert_files, convert_markdown_file
from ai2word_box.cli import main as cli_main
from ai2word_box.converter import ConversionOptions, MarkdownToDocxConverter
from ai2word_box.omml import M_NS, W_NS

NS = {"m": M_NS, "w": W_NS}
REPO_ROOT = Path(__file__).resolve().parent.parent
SAMPLE_MD = REPO_ROOT / "examples" / "sample_paper.md"


def _read_docx_document_xml(docx_path: Path) -> etree._Element:
    with zipfile.ZipFile(docx_path, "r") as zf:
        assert "word/document.xml" in zf.namelist()
        raw = zf.read("word/document.xml")
    return etree.fromstring(raw)


def test_end_to_end_academic_paper_omml_and_three_line_table(tmp_path: Path) -> None:
    out_docx = tmp_path / "academic_paper.docx"
    _, stats = convert_markdown_file(
        SAMPLE_MD,
        out_docx,
        options=ConversionOptions(template="academic", add_page_numbers=True, header_text="2026期末论文"),
    )

    assert out_docx.exists() and out_docx.stat().st_size > 5000
    assert stats.headings >= 6
    assert stats.block_maths >= 4
    assert stats.inline_maths >= 6
    assert stats.tables == 1
    assert stats.code_blocks == 1
    assert stats.warnings == [], f"示例论文不应有公式降级警告：{stats.warnings}"

    root = _read_docx_document_xml(out_docx)

    # 1) 验证原生 Word 可编辑 OMML 公式节点真实存在
    omaths = root.xpath(".//m:oMath", namespaces=NS)
    omath_paras = root.xpath(".//m:oMathPara", namespaces=NS)
    assert len(omaths) >= 10
    assert len(omath_paras) >= 4
    # 验证复杂数学结构（分式、根式、求和/积分、矩阵）
    assert len(root.xpath(".//m:f", namespaces=NS)) >= 2
    assert len(root.xpath(".//m:rad", namespaces=NS)) >= 1
    assert len(root.xpath(".//m:nary", namespaces=NS)) >= 2
    assert len(root.xpath(".//m:m", namespaces=NS)) >= 1

    # 2) 验证学术三线表 XML 规范（顶线 12、底线 12、竖线 none、表头行底线 6 + tblHeader）
    tables = root.xpath(".//w:tbl", namespaces=NS)
    # 1 张数据三线表 + 1 个代码块容器表
    assert len(tables) == 2
    data_tbl = tables[0]
    top_bdr = data_tbl.xpath("./w:tblPr/w:tblBorders/w:top/@w:sz", namespaces=NS)
    bot_bdr = data_tbl.xpath("./w:tblPr/w:tblBorders/w:bottom/@w:sz", namespaces=NS)
    in_v = data_tbl.xpath("./w:tblPr/w:tblBorders/w:insideV/@w:val", namespaces=NS)
    in_h = data_tbl.xpath("./w:tblPr/w:tblBorders/w:insideH/@w:val", namespaces=NS)
    hdr_mark = data_tbl.xpath("./w:tr[1]/w:trPr/w:tblHeader", namespaces=NS)
    hdr_cell_bot = data_tbl.xpath("./w:tr[1]/w:tc[1]/w:tcPr/w:tcBorders/w:bottom/@w:sz", namespaces=NS)

    assert top_bdr == ["12"]
    assert bot_bdr == ["12"]
    assert in_v == ["none"]
    assert in_h == ["none"]
    assert len(hdr_mark) == 1
    assert hdr_cell_bot == ["6"]

    # 3) 验证代码块浅灰底框与等宽字体 Consolas
    code_tbl = tables[1]
    code_fill = code_tbl.xpath(".//w:shd/@w:fill", namespaces=NS)
    code_fonts = code_tbl.xpath(".//w:rFonts/@w:ascii", namespaces=NS)
    assert "F6F8FA" in code_fill
    assert "Consolas" in code_fonts

    # 4) 验证多级标题大纲级别与学术字体（黑体 + 宋体）
    outline_lvls = set(root.xpath(".//w:outlineLvl/@w:val", namespaces=NS))
    assert {"0", "1", "2"}.issubset(outline_lvls)
    east_asia_fonts = set(root.xpath(".//w:rFonts/@w:eastAsia", namespaces=NS))
    assert "黑体" in east_asia_fonts
    assert "宋体" in east_asia_fonts


@pytest.mark.parametrize(
    "template_key,expected_body_font",
    [
        ("academic", "宋体"),
        ("official", "仿宋"),
        ("business", "微软雅黑"),
    ],
)
def test_all_three_builtin_templates(tmp_path: Path, template_key: str, expected_body_font: str) -> None:
    md = "# 标题测试\n\n正文含公式 $a^2+b^2=c^2$。\n\n| 列A | 列B |\n|---|---|\n| 1 | 2 |\n"
    out = tmp_path / f"{template_key}.docx"
    conv = MarkdownToDocxConverter(ConversionOptions(template=template_key))
    stats = conv.convert_to_file(md, out)
    assert stats.total_maths == 1
    assert stats.tables == 1

    root = _read_docx_document_xml(out)
    fonts = set(root.xpath(".//w:rFonts/@w:eastAsia", namespaces=NS))
    assert expected_body_font in fonts
    assert len(root.xpath(".//m:oMath", namespaces=NS)) == 1


def test_batch_conversion_and_cli(tmp_path: Path, capsys) -> None:
    in_dir = tmp_path / "inputs"
    out_dir = tmp_path / "outputs"
    in_dir.mkdir()
    (in_dir / "doc1.md").write_text("# 文档一\n\n公式 $$\\frac{1}{2}$$\n", encoding="utf-8")
    (in_dir / "doc2.txt").write_text("# 文档二\n\n行内 $x_1 + x_2$\n", encoding="utf-8")

    batch_res = convert_files([in_dir], output_dir=out_dir, options=ConversionOptions(template="business"))
    assert batch_res.total == 2
    assert batch_res.succeeded == 2
    assert batch_res.failed == 0
    assert batch_res.total_maths == 2
    assert (out_dir / "doc1.docx").exists()
    assert (out_dir / "doc2.docx").exists()

    # 测试 CLI --list-templates 与单文件转换
    rc_list = cli_main(["--list-templates"])
    assert rc_list == 0
    captured = capsys.readouterr().out
    assert "academic" in captured and "official" in captured and "business" in captured

    cli_out = tmp_path / "cli_single.docx"
    rc_single = cli_main([str(SAMPLE_MD), "-t", "official", "-o", str(cli_out)])
    assert rc_single == 0
    assert cli_out.exists()
