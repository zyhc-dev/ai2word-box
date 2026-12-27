"""AI2Word 命令行接口（CLI）。

示例：
    python -m ai2word_box paper.md -t academic -o out.docx
    python -m ai2word_box ./notes/ -t business --out-dir ./docx_out
    python -m ai2word_box --list-templates
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import List, Optional

from . import __version__
from .batch import convert_files, convert_markdown_file
from .converter import ConversionOptions
from .templates import list_templates


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="ai2word",
        description="AI2Word 本地离线论文/公文公式排版器（LaTeX 原生可编辑 OMML + 三线表）",
    )
    parser.add_argument(
        "inputs",
        nargs="*",
        help="待转换的 Markdown / TXT 文件或文件夹（支持多个路径一键批量转换）",
    )
    parser.add_argument(
        "-t",
        "--template",
        default="academic",
        help="预设排版模板：academic（高校学术论文）| official（机关标准公文）| business（现代商务汇报）",
    )
    parser.add_argument(
        "-o",
        "--output",
        help="单文件模式下的输出 .docx 路径",
    )
    parser.add_argument(
        "--out-dir",
        help="批量模式下的输出文件夹（省略则默认输出到源文件同目录）",
    )
    parser.add_argument(
        "--table-style",
        choices=["three_line", "grid", "business"],
        default=None,
        help="覆盖模板默认表格风格：three_line（学术三线表）| grid（全框线）| business（蓝灰商务表）",
    )
    parser.add_argument(
        "--no-page-numbers",
        action="store_true",
        help="不在页脚添加自动页码",
    )
    parser.add_argument(
        "--no-indent",
        action="store_true",
        help="关闭正文首行缩进",
    )
    parser.add_argument(
        "--header",
        default="",
        help="自定义页眉文字（例如论文题目或部门名称）",
    )
    parser.add_argument(
        "--list-templates",
        action="store_true",
        help="列出所有内置样式模板并退出",
    )
    parser.add_argument(
        "-V",
        "--version",
        action="version",
        version=f"AI2Word {__version__}",
    )
    return parser


def main(argv: Optional[List[str]] = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.list_templates:
        print("内置样式模板：")
        for tpl in list_templates():
            print(f"  - {tpl.key:<10} | {tpl.name} | {tpl.tagline}")
        return 0

    if not args.inputs:
        parser.print_help()
        return 1

    options = ConversionOptions(
        template=args.template,
        add_page_numbers=not args.no_page_numbers,
        table_style_override=args.table_style,
        first_line_indent_override=False if args.no_indent else None,
        header_text=args.header,
    )

    # 单文件且明确指定 -o
    if len(args.inputs) == 1 and Path(args.inputs[0]).is_file() and args.output:
        try:
            out_path, stats = convert_markdown_file(args.inputs[0], args.output, options=options)
            print(
                f"[成功] {out_path} | 模板：{stats.template_name} | "
                f"原生公式：{stats.total_maths}（行内 {stats.inline_maths} / 块级 {stats.block_maths}）| "
                f"表格：{stats.tables} | 代码块：{stats.code_blocks}"
            )
            for warn in stats.warnings:
                print(f"  [提示] {warn}", file=sys.stderr)
            return 0
        except Exception as exc:  # noqa: BLE001
            print(f"[失败] {exc}", file=sys.stderr)
            return 2

    # 批量文件/目录转换
    result = convert_files(args.inputs, output_dir=args.out_dir, options=options)
    if result.total == 0:
        print("[提示] 未找到可转换的 .md / .txt 文件。", file=sys.stderr)
        return 1

    for item in result.items:
        if item.success and item.stats:
            print(
                f"[成功] {item.source.name} -> {item.output} | "
                f"公式 {item.stats.total_maths} | 表格 {item.stats.tables} | 标题 {item.stats.headings}"
            )
        else:
            print(f"[失败] {item.source} -> {item.error}", file=sys.stderr)

    print(f"批量转换完成：成功 {result.succeeded}/{result.total}，累计转换原生可编辑公式 {result.total_maths} 个。")
    return 0 if result.failed == 0 else 2


if __name__ == "__main__":
    raise SystemExit(main())
