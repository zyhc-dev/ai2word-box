"""Markdown + LaTeX 混合文档解析器。

专为 DeepSeek / ChatGPT / Gemini / Kimi 等大模型输出优化，精确分离：
- 多级标题 (# ~ ######)
- 块级数学公式 ($$...$$ 与 \\[...\\])
- 行内数学公式 ($...$ 与 \\(...\\))，避免公式中的 _ 与 * 被误解析为斜体/粗体
- 围栏代码块 (``` / ~~~)
- 标准 Markdown 表格（支持表头对齐与单元格内行内公式/加粗）
- 有序 / 无序列表（支持缩进层级）
- 引用块 (> ...) 与分隔线 (---)
- 行内粗体、斜体、粗斜体、删除线、行内代码、链接
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import List, Optional, Tuple, Union


# ------------------------ 行内 AST 节点 ------------------------


@dataclass
class TextSpan:
    text: str
    bold: bool = False
    italic: bool = False
    strike: bool = False


@dataclass
class CodeSpan:
    code: str


@dataclass
class InlineMathSpan:
    latex: str


@dataclass
class LinkSpan:
    text: str
    url: str


InlineNode = Union[TextSpan, CodeSpan, InlineMathSpan, LinkSpan]


# ------------------------ 块级 AST 节点 ------------------------


@dataclass
class HeadingBlock:
    level: int
    inlines: List[InlineNode]


@dataclass
class ParagraphBlock:
    inlines: List[InlineNode]


@dataclass
class MathBlock:
    latex: str


@dataclass
class CodeBlock:
    language: str
    code: str


@dataclass
class TableBlock:
    headers: List[List[InlineNode]]
    alignments: List[str]  # left | center | right
    rows: List[List[List[InlineNode]]]


@dataclass
class ListItem:
    level: int
    marker: str
    inlines: List[InlineNode]


@dataclass
class ListBlock:
    ordered: bool
    items: List[ListItem] = field(default_factory=list)


@dataclass
class QuoteBlock:
    paragraphs: List[List[InlineNode]]


@dataclass
class HorizontalRuleBlock:
    pass


BlockNode = Union[
    HeadingBlock,
    ParagraphBlock,
    MathBlock,
    CodeBlock,
    TableBlock,
    ListBlock,
    QuoteBlock,
    HorizontalRuleBlock,
]


# ------------------------ 正则模式 ------------------------

_HEADING_RE = re.compile(r"^(#{1,6})\s+(.*?)\s*#*\s*$")
_FENCE_RE = re.compile(r"^(\s*)(`{3,}|~{3,})(.*)$")
_HR_RE = re.compile(r"^\s*([-*_])(?:\s*\1){2,}\s*$")
_UNORDERED_RE = re.compile(r"^(\s*)([-*+])\s+(.*)$")
_ORDERED_RE = re.compile(r"^(\s*)(\d+[.)])\s+(.*)$")
_QUOTE_RE = re.compile(r"^\s*>\s?(.*)$")
_TABLE_SEP_RE = re.compile(r"^\s*\|?\s*:?-{2,}:?\s*(\|\s*:?-{2,}:?\s*)+\|?\s*$")
_TABLE_SEP_SINGLE_RE = re.compile(r"^\s*\|\s*:?-{2,}:?\s*\|\s*$")


# ------------------------ 行内解析 ------------------------


def _find_closing_dollar(text: str, start: int) -> int:
    """从 start（开头的 '$' 后一位）查找合法的闭合单个 '$'。"""
    n = len(text)
    if start >= n:
        return -1
    # 行内 $...$ 不能以空白开头（防止 "$ 100 ... $ 200" 误伤）
    if text[start].isspace():
        return -1

    i = start
    while i < n:
        ch = text[i]
        if ch == "\\":
            i += 2
            continue
        if ch == "$":
            # 闭合 $ 前不能是空白，且不能紧跟另一个 $
            if i > start and not text[i - 1].isspace():
                if i + 1 >= n or text[i + 1] != "$":
                    # 防止把 "$100 和 $200" 中间的大段中文当作数学公式：
                    # 如果紧跟数字且内容里包含明显长中文句子且无反斜杠/数学符号则拒绝
                    inner = text[start:i]
                    if _looks_like_currency_pair(inner, text, i):
                        return -1
                    return i
            return -1
        i += 1
    return -1


def _looks_like_currency_pair(inner: str, full_text: str, close_idx: int) -> bool:
    """避免把如 '$50 美元，另加 $30' 误判为数学公式。"""
    if "\\" in inner or any(op in inner for op in ("=", "^", "_", "{", "}", "+", "<", ">", "/")):
        return False
    # 紧跟闭合 $ 的如果是数字，很可能是第二个金额
    if close_idx + 1 < len(full_text) and full_text[close_idx + 1].isdigit():
        return True
    # 含中文字符且开头是纯数字
    if re.match(r"^\d+(\.\d+)?\s*[\u4e00-\u9fff]", inner):
        return True
    return False


def parse_inlines(
    text: str,
    *,
    bold: bool = False,
    italic: bool = False,
    strike: bool = False,
) -> List[InlineNode]:
    """将一行文本解析为结构化行内节点列表。"""
    nodes: List[InlineNode] = []
    buf: List[str] = []
    i = 0
    n = len(text)

    def flush() -> None:
        if buf:
            content = "".join(buf)
            if content:
                nodes.append(TextSpan(text=content, bold=bold, italic=italic, strike=strike))
            buf.clear()

    while i < n:
        ch = text[i]

        # 1) 反斜杠转义与 \( ... \) 行内公式
        if ch == "\\" and i + 1 < n:
            nxt = text[i + 1]
            if nxt == "(":
                end = text.find(r"\)", i + 2)
                if end != -1:
                    flush()
                    latex = text[i + 2 : end].strip()
                    if latex:
                        nodes.append(InlineMathSpan(latex=latex))
                    i = end + 2
                    continue
            if nxt == "[":
                end = text.find(r"\]", i + 2)
                if end != -1:
                    flush()
                    latex = text[i + 2 : end].strip()
                    if latex:
                        nodes.append(InlineMathSpan(latex=latex))
                    i = end + 2
                    continue
            if nxt in r"\`*_{}[]()#+-.!$|~":
                buf.append(nxt)
                i += 2
                continue

        # 2) 行内代码 `...`
        if ch == "`":
            ticks = 1
            while i + ticks < n and text[i + ticks] == "`":
                ticks += 1
            marker = "`" * ticks
            end = text.find(marker, i + ticks)
            if end != -1:
                flush()
                code_text = text[i + ticks : end]
                if code_text.startswith(" ") and code_text.endswith(" ") and code_text.strip():
                    code_text = code_text[1:-1]
                nodes.append(CodeSpan(code=code_text))
                i = end + ticks
                continue

        # 3) 行内数学公式 $$...$$（行内偶发写法）或 $...$
        if ch == "$":
            if i + 1 < n and text[i + 1] == "$":
                end = text.find("$$", i + 2)
                if end != -1:
                    flush()
                    latex = text[i + 2 : end].strip()
                    if latex:
                        nodes.append(InlineMathSpan(latex=latex))
                    i = end + 2
                    continue
            else:
                end = _find_closing_dollar(text, i + 1)
                if end != -1:
                    flush()
                    latex = text[i + 1 : end].strip()
                    if latex:
                        nodes.append(InlineMathSpan(latex=latex))
                    i = end + 1
                    continue

        # 4) 链接 [text](url)
        if ch == "[":
            close_br = text.find("]", i + 1)
            if close_br != -1 and close_br + 1 < n and text[close_br + 1] == "(":
                close_paren = text.find(")", close_br + 2)
                if close_paren != -1:
                    link_text = text[i + 1 : close_br]
                    link_url = text[close_br + 2 : close_paren].strip()
                    if link_text and link_url and "\n" not in link_url:
                        flush()
                        nodes.append(LinkSpan(text=link_text, url=link_url))
                        i = close_paren + 1
                        continue

        # 5) 粗斜体 ***...***
        if text.startswith("***", i):
            end = text.find("***", i + 3)
            if end != -1 and end > i + 3:
                flush()
                nodes.extend(parse_inlines(text[i + 3 : end], bold=True, italic=True, strike=strike))
                i = end + 3
                continue

        # 6) 粗体 **...** 或 __...__
        if text.startswith("**", i):
            end = text.find("**", i + 2)
            if end != -1 and end > i + 2:
                flush()
                nodes.extend(parse_inlines(text[i + 2 : end], bold=True, italic=italic, strike=strike))
                i = end + 2
                continue

        if text.startswith("__", i):
            end = text.find("__", i + 2)
            if end != -1 and end > i + 2:
                flush()
                nodes.extend(parse_inlines(text[i + 2 : end], bold=True, italic=italic, strike=strike))
                i = end + 2
                continue

        # 7) 删除线 ~~...~~
        if text.startswith("~~", i):
            end = text.find("~~", i + 2)
            if end != -1 and end > i + 2:
                flush()
                nodes.extend(parse_inlines(text[i + 2 : end], bold=bold, italic=italic, strike=True))
                i = end + 2
                continue

        # 8) 斜体 *...*（避免匹配孤立乘号）
        if ch == "*" and (i + 1 < n and not text[i + 1].isspace()):
            end = text.find("*", i + 1)
            if end != -1 and end > i + 1 and not text[end - 1].isspace():
                flush()
                nodes.extend(parse_inlines(text[i + 1 : end], bold=bold, italic=True, strike=strike))
                i = end + 1
                continue

        buf.append(ch)
        i += 1

    flush()
    return nodes


# ------------------------ 表格解析辅助 ------------------------


def _split_table_row(line: str) -> List[str]:
    """按未转义的 '|' 拆分 Markdown 表格行（保护行内公式与代码中的 '|'）。"""
    s = line.strip()
    if s.startswith("|"):
        s = s[1:]
    if s.endswith("|") and not s.endswith(r"\|"):
        s = s[:-1]

    cells: List[str] = []
    cur: List[str] = []
    in_code = False
    in_math = False
    i = 0
    n = len(s)
    while i < n:
        ch = s[i]
        if ch == "\\" and i + 1 < n:
            if s[i + 1] == "|":
                cur.append("|")
            else:
                cur.append(ch)
                cur.append(s[i + 1])
            i += 2
            continue
        if ch == "`":
            in_code = not in_code
            cur.append(ch)
        elif ch == "$" and not in_code:
            in_math = not in_math
            cur.append(ch)
        elif ch == "|" and not in_code and not in_math:
            cells.append("".join(cur).strip())
            cur.clear()
        else:
            cur.append(ch)
        i += 1

    cells.append("".join(cur).strip())
    return cells


def _is_table_separator(line: str) -> bool:
    return bool(_TABLE_SEP_RE.match(line) or _TABLE_SEP_SINGLE_RE.match(line))


def _parse_alignments(sep_line: str) -> List[str]:
    raw_cells = _split_table_row(sep_line)
    aligns: List[str] = []
    for c in raw_cells:
        c = c.strip()
        left = c.startswith(":")
        right = c.endswith(":")
        if left and right:
            aligns.append("center")
        elif right:
            aligns.append("right")
        else:
            aligns.append("left")
    return aligns


# ------------------------ 块级主解析器 ------------------------


def _is_block_starter(lines: List[str], idx: int) -> bool:
    """判断 idx 行是否是新的块级结构起始行，用于正确截断普通段落。"""
    line = lines[idx]
    stripped = line.strip()
    if not stripped:
        return True
    if _HEADING_RE.match(line):
        return True
    if _FENCE_RE.match(line):
        return True
    if _HR_RE.match(line):
        return True
    if _QUOTE_RE.match(line):
        return True
    if _UNORDERED_RE.match(line) or _ORDERED_RE.match(line):
        return True
    if stripped.startswith("$$") or stripped.startswith(r"\["):
        return True
    # 检测表格起始（当前行含 '|' 且下一行为分隔线）
    if "|" in line and idx + 1 < len(lines) and _is_table_separator(lines[idx + 1]):
        return True
    return False


def parse_markdown(text: str) -> List[BlockNode]:
    """将完整 Markdown + LaTeX 文本解析为块级 AST 节点列表。"""
    normalized = text.replace("\r\n", "\n").replace("\r", "\n")
    lines = normalized.split("\n")
    blocks: List[BlockNode] = []
    i = 0
    n = len(lines)

    while i < n:
        line = lines[i]
        stripped = line.strip()

        # 跳过空行
        if not stripped:
            i += 1
            continue

        # 1) 围栏代码块 ``` 或 ~~~
        fence_m = _FENCE_RE.match(line)
        if fence_m:
            fence_str = fence_m.group(2)
            fence_char = fence_str[0]
            fence_len = len(fence_str)
            lang = fence_m.group(3).strip()
            code_lines: List[str] = []
            i += 1
            while i < n:
                close_m = _FENCE_RE.match(lines[i])
                if (
                    close_m
                    and close_m.group(2)[0] == fence_char
                    and len(close_m.group(2)) >= fence_len
                    and not close_m.group(3).strip()
                ):
                    i += 1
                    break
                code_lines.append(lines[i])
                i += 1
            blocks.append(CodeBlock(language=lang, code="\n".join(code_lines)))
            continue

        # 2) 块级数学公式 $$...$$ 或 \[...\]
        if stripped.startswith("$$"):
            rest = stripped[2:]
            if rest.endswith("$$") and len(rest) >= 2:
                latex = rest[:-2].strip()
                if latex:
                    blocks.append(MathBlock(latex=latex))
                i += 1
                continue
            math_lines: List[str] = []
            if rest.strip():
                math_lines.append(rest)
            i += 1
            while i < n:
                cur_s = lines[i].strip()
                if cur_s.endswith("$$"):
                    before = cur_s[:-2].strip()
                    if before:
                        math_lines.append(before)
                    i += 1
                    break
                math_lines.append(lines[i])
                i += 1
            latex = "\n".join(math_lines).strip()
            if latex:
                blocks.append(MathBlock(latex=latex))
            continue

        if stripped.startswith(r"\["):
            rest = stripped[2:]
            if rest.endswith(r"\]") and len(rest) >= 2:
                latex = rest[:-2].strip()
                if latex:
                    blocks.append(MathBlock(latex=latex))
                i += 1
                continue
            math_lines = []
            if rest.strip():
                math_lines.append(rest)
            i += 1
            while i < n:
                cur_s = lines[i].strip()
                if cur_s.endswith(r"\]"):
                    before = cur_s[:-2].strip()
                    if before:
                        math_lines.append(before)
                    i += 1
                    break
                math_lines.append(lines[i])
                i += 1
            latex = "\n".join(math_lines).strip()
            if latex:
                blocks.append(MathBlock(latex=latex))
            continue

        # 3) 多级标题 # ~ ######
        head_m = _HEADING_RE.match(line)
        if head_m:
            level = len(head_m.group(1))
            content = head_m.group(2).strip()
            blocks.append(HeadingBlock(level=level, inlines=parse_inlines(content)))
            i += 1
            continue

        # 4) 分隔线 --- / *** / ___
        if _HR_RE.match(line):
            blocks.append(HorizontalRuleBlock())
            i += 1
            continue

        # 5) Markdown 表格
        if "|" in line and i + 1 < n and _is_table_separator(lines[i + 1]):
            header_raw = _split_table_row(line)
            aligns = _parse_alignments(lines[i + 1])
            col_count = max(len(header_raw), len(aligns))
            while len(header_raw) < col_count:
                header_raw.append("")
            while len(aligns) < col_count:
                aligns.append("left")

            headers = [parse_inlines(c) for c in header_raw]
            rows: List[List[List[InlineNode]]] = []
            i += 2
            while i < n:
                row_line = lines[i]
                if not row_line.strip() or "|" not in row_line:
                    break
                if _is_table_separator(row_line):
                    i += 1
                    continue
                row_raw = _split_table_row(row_line)
                while len(row_raw) < col_count:
                    row_raw.append("")
                row_raw = row_raw[:col_count]
                rows.append([parse_inlines(c) for c in row_raw])
                i += 1
            blocks.append(TableBlock(headers=headers, alignments=aligns, rows=rows))
            continue

        # 6) 引用块 > ...
        if _QUOTE_RE.match(line):
            quote_paras: List[List[InlineNode]] = []
            cur_lines: List[str] = []
            while i < n:
                qm = _QUOTE_RE.match(lines[i])
                if not qm:
                    break
                qtext = qm.group(1).strip()
                if not qtext:
                    if cur_lines:
                        quote_paras.append(parse_inlines(" ".join(cur_lines)))
                        cur_lines.clear()
                else:
                    cur_lines.append(qtext)
                i += 1
            if cur_lines:
                quote_paras.append(parse_inlines(" ".join(cur_lines)))
            if quote_paras:
                blocks.append(QuoteBlock(paragraphs=quote_paras))
            continue

        # 7) 无序列表
        if _UNORDERED_RE.match(line):
            items: List[ListItem] = []
            while i < n:
                um = _UNORDERED_RE.match(lines[i])
                if not um:
                    break
                indent = len(um.group(1).replace("\t", "    "))
                level = indent // 2
                marker = um.group(2)
                item_text = um.group(3).strip()
                items.append(ListItem(level=level, marker=marker, inlines=parse_inlines(item_text)))
                i += 1
            blocks.append(ListBlock(ordered=False, items=items))
            continue

        # 8) 有序列表
        if _ORDERED_RE.match(line):
            items = []
            while i < n:
                om = _ORDERED_RE.match(lines[i])
                if not om:
                    break
                indent = len(om.group(1).replace("\t", "    "))
                level = indent // 2
                marker = om.group(2)
                item_text = om.group(3).strip()
                items.append(ListItem(level=level, marker=marker, inlines=parse_inlines(item_text)))
                i += 1
            blocks.append(ListBlock(ordered=True, items=items))
            continue

        # 9) 普通段落（合并连续非块起始行；如果两行都是中文，不强加多余空格）
        para_lines: List[str] = [stripped]
        i += 1
        while i < n and not _is_block_starter(lines, i):
            para_lines.append(lines[i].strip())
            i += 1

        merged = _join_paragraph_lines(para_lines)
        blocks.append(ParagraphBlock(inlines=parse_inlines(merged)))

    return blocks


def _join_paragraph_lines(lines: List[str]) -> str:
    """智能拼接软换行：中英文衔接不产生多余空格，纯英文之间补单空格。"""
    if len(lines) == 1:
        return lines[0]
    result = lines[0]
    for nxt in lines[1:]:
        if not nxt:
            continue
        if result and nxt:
            last_ch = result[-1]
            first_ch = nxt[0]
            if _is_cjk(last_ch) or _is_cjk(first_ch):
                result += nxt
            else:
                result += " " + nxt
        else:
            result += nxt
    return result


def _is_cjk(ch: str) -> bool:
    code = ord(ch)
    return (
        0x4E00 <= code <= 0x9FFF
        or 0x3400 <= code <= 0x4DBF
        or 0x3000 <= code <= 0x303F
        or 0xFF00 <= code <= 0xFFEF
    )
