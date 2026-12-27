"""Markdown + LaTeX 混合解析器单元测试。"""

from __future__ import annotations

from ai2word_box.parser import (
    CodeBlock,
    CodeSpan,
    HeadingBlock,
    InlineMathSpan,
    ListBlock,
    MathBlock,
    ParagraphBlock,
    QuoteBlock,
    TableBlock,
    TextSpan,
    parse_inlines,
    parse_markdown,
)


def test_inline_math_protects_underscores_and_stars() -> None:
    nodes = parse_inlines(r"已知 $x_{i,1} * y_{j,2} = \alpha_0$ 且 **加粗** 与 `code_val` 共存。")
    math_nodes = [n for n in nodes if isinstance(n, InlineMathSpan)]
    code_nodes = [n for n in nodes if isinstance(n, CodeSpan)]
    bold_nodes = [n for n in nodes if isinstance(n, TextSpan) and n.bold]

    assert len(math_nodes) == 1
    assert math_nodes[0].latex == r"x_{i,1} * y_{j,2} = \alpha_0"
    assert len(code_nodes) == 1 and code_nodes[0].code == "code_val"
    assert any("加粗" in n.text for n in bold_nodes)


def test_inline_paren_math_and_currency_safety() -> None:
    nodes = parse_inlines(r"预算为 $50 美元，另加 $30 美元，而公式为 \(a^2 + b^2 = c^2\)。")
    math_nodes = [n for n in nodes if isinstance(n, InlineMathSpan)]
    assert len(math_nodes) == 1
    assert math_nodes[0].latex == "a^2 + b^2 = c^2"


def test_block_parser_full_structure() -> None:
    sample = """# 一级标题

> 引用说明第一行

## 二级标题

普通段落包含 $E=mc^2$ 行内公式。

$$
\\frac{1}{N} \\sum_{i=1}^{N} x_i
$$

\\[
a^2 + b^2 = c^2
\\]

| 指标 | 公式 | 数值 |
| :--- | :---: | ---: |
| 均方误差 | $MSE$ | **0.21** |

```python
print("hello")
```

1. 第一点
2. 第二点

- 无序 A
  - 子项 A1
"""
    blocks = parse_markdown(sample)
    types = [type(b) for b in blocks]
    assert HeadingBlock in types
    assert QuoteBlock in types
    assert ParagraphBlock in types
    assert types.count(MathBlock) == 2
    assert TableBlock in types
    assert CodeBlock in types
    assert types.count(ListBlock) == 2

    tbl = next(b for b in blocks if isinstance(b, TableBlock))
    assert tbl.alignments == ["left", "center", "right"]
    assert any(isinstance(n, InlineMathSpan) for n in tbl.rows[0][1])
