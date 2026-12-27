"""纯 Python 零外部依赖 LaTeX -> MathML -> Word 原生可编辑 OMML 转换引擎。

将 DeepSeek / ChatGPT / Gemini / Kimi 生成的 LaTeX 数学公式转为标准 ECMA-376
Office Math Markup Language (<m:oMath> / <m:oMathPara>) XML 节点，写入 .docx 后
在 Microsoft Word / WPS 中双击即可直接原生编辑，完全无需 pandoc 或网络。
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Dict, List, Optional, Tuple

import latex2mathml.converter as l2m
from lxml import etree

M_NS = "http://schemas.openxmlformats.org/officeDocument/2006/math"
W_NS = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
XML_NS = "http://www.w3.org/XML/1998/namespace"

NSMAP = {"m": M_NS, "w": W_NS}

# Word 识别的大型 N-ary 运算符集合
NARY_OPERATORS = {
    "\u2211",  # ∑ sum
    "\u220f",  # ∏ prod
    "\u2210",  # ∐ coprod
    "\u222b",  # ∫ int
    "\u222c",  # ∬ iint
    "\u222d",  # ∭ iiint
    "\u222e",  # ∮ oint
    "\u222f",  # ∯ oiint
    "\u2230",  # ∰ oiiint
    "\u22c0",  # ⋀ bigwedge
    "\u22c1",  # ⋁ bigvee
    "\u22c2",  # ⋂ bigcap
    "\u22c3",  # ⋃ bigcup
    "\u2a00",  # ⨀ bigodot
    "\u2a01",  # ⨁ bigoplus
    "\u2a02",  # ⨂ bigotimes
}

# 常见极限/下限运算符文本
LIMIT_FUNCTIONS = {
    "lim",
    "liminf",
    "limsup",
    "max",
    "min",
    "sup",
    "inf",
    "argmax",
    "argmin",
    "det",
    "Pr",
}

# 常见成对定界符（自动转为可伸缩 <m:d>）
DELIM_PAIRS: Dict[str, str] = {
    "(": ")",
    "[": "]",
    "{": "}",
    "|": "|",
    "\u2016": "\u2016",  # ‖
    "\u2308": "\u2309",  # ⌈ ⌉
    "\u230a": "\u230b",  # ⌊ ⌋
    "\u27e8": "\u27e9",  # ⟨ ⟩
}

# 上方重音/修饰符映射（MathML mover -> OMML m:acc / m:bar）
ACCENT_CHAR_MAP: Dict[str, str] = {
    "^": "\u0302",
    "\u02c6": "\u0302",  # ˆ -> combining circumflex
    "\u0302": "\u0302",
    "~": "\u0303",
    "\u02dc": "\u0303",  # ˜ -> combining tilde
    "\u0303": "\u0303",
    "\u02d9": "\u0307",  # ˙ -> combining dot above
    "\u0307": "\u0307",
    "\u00a8": "\u0308",  # ¨ -> combining diaeresis
    "\u0308": "\u0308",
    "\u02c7": "\u030c",  # ˇ -> combining caron
    "\u030c": "\u030c",
    "\u02d8": "\u0306",  # ˘ -> combining breve
    "\u0306": "\u0306",
    "\u2192": "\u20d7",  # → -> combining right arrow above (\vec)
    "\u20d7": "\u20d7",
    "\u2190": "\u20d6",  # ←
    "\u20d6": "\u20d6",
}

BAR_CHARS = {"\u00af", "\u203e", "\u0304", "\u0305", "_", "\u0332", "\u2015", "\u2500", "-"}


@dataclass
class OmmlConvertResult:
    """单次公式转换结果。"""

    element: etree._Element
    fallback_used: bool = False
    warning: Optional[str] = None


def _m(tag: str) -> etree._Element:
    return etree.Element(f"{{{M_NS}}}{tag}", nsmap=NSMAP)


def _m_sub(parent: etree._Element, tag: str, **attrib: str) -> etree._Element:
    el = etree.SubElement(parent, f"{{{M_NS}}}{tag}")
    for k, v in attrib.items():
        if k == "val":
            el.set(f"{{{M_NS}}}val", v)
        else:
            el.set(k, v)
    return el


def _local_tag(el: etree._Element) -> str:
    tag = el.tag
    if not isinstance(tag, str):
        return ""
    if "}" in tag:
        return tag.split("}", 1)[1]
    return tag


def _get_text(el: etree._Element) -> str:
    return "".join(el.itertext()).strip()


def _create_math_run(
    text: str,
    *,
    math_size_pt: float = 12.0,
    style: Optional[str] = None,  # "p" plain, "b" bold, "i" italic, "bi" bold-italic
    normal_text: bool = False,
) -> etree._Element:
    """构造 OMML <m:r> 文本单元，自带 Cambria Math + 宋体回退字体。"""
    r = _m("r")
    rpr = _m_sub(r, "rPr")
    if normal_text:
        _m_sub(rpr, "nor")
    elif style and style != "i":
        _m_sub(rpr, "sty", val=style)

    # Word 渲染属性，确保中文变量/符号与 Cambria Math 协同不乱码
    w_rpr = etree.SubElement(r, f"{{{W_NS}}}rPr")
    w_fonts = etree.SubElement(w_rpr, f"{{{W_NS}}}rFonts")
    w_fonts.set(f"{{{W_NS}}}ascii", "Cambria Math")
    w_fonts.set(f"{{{W_NS}}}hAnsi", "Cambria Math")
    w_fonts.set(f"{{{W_NS}}}cs", "Cambria Math")
    w_fonts.set(f"{{{W_NS}}}eastAsia", "宋体")

    half_pts = str(int(round(math_size_pt * 2)))
    w_sz = etree.SubElement(w_rpr, f"{{{W_NS}}}sz")
    w_sz.set(f"{{{W_NS}}}val", half_pts)
    w_szcs = etree.SubElement(w_rpr, f"{{{W_NS}}}szCs")
    w_szcs.set(f"{{{W_NS}}}val", half_pts)

    t = _m_sub(r, "t")
    t.set(f"{{{XML_NS}}}space", "preserve")
    t.text = text
    return r


def _preprocess_latex(raw_latex: str) -> str:
    """规范化大模型常见 LaTeX 方言，提升 latex2mathml 兼容性。"""
    s = raw_latex.strip()

    # 剥离可能残留的外层分隔符
    if s.startswith("$$") and s.endswith("$$") and len(s) >= 4:
        s = s[2:-2].strip()
    elif s.startswith("$") and s.endswith("$") and len(s) >= 2:
        s = s[1:-1].strip()
    elif s.startswith(r"\[") and s.endswith(r"\]"):
        s = s[2:-2].strip()
    elif s.startswith(r"\(") and s.endswith(r"\)"):
        s = s[2:-2].strip()

    # 移除仅控制 TeX 排版的无害修饰符，防止解析器报错
    s = re.sub(r"\\(displaystyle|textstyle|scriptstyle|scriptscriptstyle)\b", "", s)
    s = re.sub(r"\\(nolimits|limits)\b", "", s)
    s = s.replace(r"\tag*", r"\text").replace(r"\notag", "").replace(r"\nonumber", "")

    # 兼容 \operatorname{argmin} -> \text{argmin}（保持单词整体不拆字母）
    s = re.sub(r"\\operatorname\*?\{([^{}]+)\}", r"\\text{\1}", s)

    # 兼容 \bm{x} -> \mathbf{x}，\boldsymbol{x} -> \mathbf{x}
    s = re.sub(r"\\(bm|boldsymbol)\{", r"\\mathbf{", s)

    # 兼容 \mathbb{R} 等黑板粗体常见字符（保留给 latex2mathml，但处理 \R \N 等无定义宏不强改）
    # 兼容 \begin{align*} / \begin{align} / \begin{equation} / \begin{gather}
    for env in ("align*", "align", "equation*", "equation", "gather*", "gather", "eqnarray*", "eqnarray"):
        s = s.replace(f"\\begin{{{env}}}", r"\begin{aligned}")
        s = s.replace(f"\\end{{{env}}}", r"\end{aligned}")

    # 兼容 \begin{split}
    s = s.replace(r"\begin{split}", r"\begin{aligned}").replace(r"\end{split}", r"\end{aligned}")

    # 兼容 \substack{a \\ b} -> {a, b}
    s = re.sub(r"\\substack\{([^{}]+)\}", lambda m: "{" + m.group(1).replace(r"\\", ", ") + "}", s)

    # 清理 \label{...}
    s = re.sub(r"\\label\{[^{}]*\}", "", s)

    # 兼容 \dfrac / \tfrac -> \frac
    s = re.sub(r"\\[dt]frac\b", r"\\frac", s)

    # 兼容 \implies / \iff / \to
    s = re.sub(r"\\implies\b", r"\\Rightarrow ", s)
    s = re.sub(r"\\iff\b", r"\\Leftrightarrow ", s)

    # 兼容 \; \: \, \! \quad \qquad
    s = re.sub(r"\\qquad\b", r"\\;\\;", s)
    s = re.sub(r"\\quad\b", r"\\;", s)

    return s.strip()


def _fallback_clean_latex(s: str) -> str:
    """二次宽松清洗：去除极少数 latex2mathml 不认识的宏，尽量保全核心数学结构。"""
    cleaned = s
    # 剥离 \color{...} \textcolor{...}{...}
    cleaned = re.sub(r"\\textcolor\{[^{}]*\}\{([^{}]*)\}", r"\1", cleaned)
    cleaned = re.sub(r"\\color\{[^{}]*\}", "", cleaned)
    # \big / \Big / \bigg / \Bigg 修饰符去掉保留括号
    cleaned = re.sub(r"\\(big|Big|bigg|Bigg)[lr]?\b", "", cleaned)
    # 去掉 \boxed{...} 外壳
    cleaned = re.sub(r"\\boxed\{([^{}]*)\}", r"\1", cleaned)
    # 去掉对齐符 &（当不在矩阵环境中时）
    if r"\begin{" not in cleaned:
        cleaned = cleaned.replace("&", " ")
    return cleaned.strip()


def _variant_to_style(variant: Optional[str], inherited_style: Optional[str]) -> Optional[str]:
    if not variant:
        return inherited_style
    v = variant.lower()
    if v in ("normal", "roman"):
        return "p"
    if v in ("bold", "double-struck", "bold-sans-serif", "bold-fraktur", "bold-script"):
        return "b"
    if v in ("bold-italic", "sans-serif-bold-italic"):
        return "bi"
    if v in ("italic", "sans-serif-italic"):
        return "i"
    return inherited_style


def _extract_nary_operator(base_el: etree._Element) -> Optional[str]:
    """若节点本质是单个大型 N-ary 运算符，返回其 Unicode 字符。"""
    tag = _local_tag(base_el)
    if tag == "mo":
        txt = _get_text(base_el)
        if txt in NARY_OPERATORS:
            return txt
    elif tag in ("mrow", "mstyle"):
        children = [c for c in base_el if isinstance(c.tag, str)]
        if len(children) == 1:
            return _extract_nary_operator(children[0])
    return None


def _is_delim_mo(el: etree._Element) -> Optional[str]:
    if _local_tag(el) == "mo":
        txt = _get_text(el)
        if txt in DELIM_PAIRS or txt in DELIM_PAIRS.values() or txt in {"|", "."}:
            return txt
    return None


class _MathMLToOmmlConverter:
    """将标准 MathML DOM 递归转换为 Word 原生 OMML DOM。"""

    def __init__(self, math_size_pt: float = 12.0) -> None:
        self.math_size_pt = math_size_pt

    def convert_root(self, math_el: etree._Element, display: bool) -> etree._Element:
        omath = _m("oMath")
        for child in self._convert_children(math_el, style=None):
            omath.append(child)

        if display:
            para = _m("oMathPara")
            pr = _m_sub(para, "oMathParaPr")
            _m_sub(pr, "jc", val="center")
            para.append(omath)
            return para
        return omath

    def _convert_children(
        self,
        parent: etree._Element,
        style: Optional[str],
    ) -> List[etree._Element]:
        elements = [c for c in parent if isinstance(c.tag, str)]
        return self._convert_sequence(elements, style)

    def _convert_sequence(
        self,
        nodes: List[etree._Element],
        style: Optional[str],
    ) -> List[etree._Element]:
        """转换平级 MathML 节点列表，自动识别 N-ary 运算符作用域与可伸缩定界符。"""
        out: List[etree._Element] = []
        i = 0
        n = len(nodes)
        while i < n:
            node = nodes[i]
            tag = _local_tag(node)

            # 1) 识别 <msub>/<msup>/<msubsup>/<munder>/<mover>/<munderover> 的 N-ary 运算符，
            #    将紧随其后的被积/被求和表达式纳入 <m:nary><m:e> 中（取下一项或直到关系符）
            if tag in ("msub", "msup", "msubsup", "munder", "mover", "munderover"):
                children = [c for c in node if isinstance(c.tag, str)]
                if children:
                    nary_char = _extract_nary_operator(children[0])
                    if nary_char is not None:
                        # 收集被运算项直到遇到顶级关系/加减运算符或结束
                        expr_nodes: List[etree._Element] = []
                        j = i + 1
                        while j < n:
                            nxt = nodes[j]
                            if _local_tag(nxt) == "mo":
                                op_txt = _get_text(nxt)
                                if op_txt in {"=", "+", "-", "\u2212", ",", ";", "<", ">", "\u2264", "\u2265", "\u2248", "\u2260", "\u21d2", "\u21d4"}:
                                    break
                            expr_nodes.append(nxt)
                            j += 1
                        nary_el = self._build_nary(tag, children, nary_char, expr_nodes, style)
                        out.append(nary_el)
                        i = j
                        continue

            out.extend(self._convert_node(node, style))
            i += 1
        return out

    def _build_nary(
        self,
        tag: str,
        children: List[etree._Element],
        nary_char: str,
        expr_nodes: List[etree._Element],
        style: Optional[str],
    ) -> etree._Element:
        nary = _m("nary")
        pr = _m_sub(nary, "naryPr")
        _m_sub(pr, "chr", val=nary_char)

        # 积分默认上下标在右侧 subSup，求和/连乘在上下 undOvr
        is_integral = nary_char in {"\u222b", "\u222c", "\u222d", "\u222e", "\u222f", "\u2230"}
        lim_loc = "subSup" if is_integral else "undOvr"
        _m_sub(pr, "limLoc", val=lim_loc)

        sub_node: Optional[etree._Element] = None
        sup_node: Optional[etree._Element] = None
        if tag in ("msub", "munder") and len(children) >= 2:
            sub_node = children[1]
        elif tag in ("msup", "mover") and len(children) >= 2:
            sup_node = children[1]
        elif tag in ("msubsup", "munderover") and len(children) >= 3:
            sub_node = children[1]
            sup_node = children[2]

        _m_sub(pr, "subHide", val="0" if sub_node is not None else "1")
        _m_sub(pr, "supHide", val="0" if sup_node is not None else "1")

        sub_el = _m_sub(nary, "sub")
        if sub_node is not None:
            for c in self._convert_node(sub_node, style):
                sub_el.append(c)

        sup_el = _m_sub(nary, "sup")
        if sup_node is not None:
            for c in self._convert_node(sup_node, style):
                sup_el.append(c)

        e_el = _m_sub(nary, "e")
        for c in self._convert_sequence(expr_nodes, style):
            e_el.append(c)

        return nary

    def _convert_node(
        self,
        node: etree._Element,
        style: Optional[str],
    ) -> List[etree._Element]:
        tag = _local_tag(node)

        if tag in ("annotation", "annotation-xml", "merror"):
            return []

        if tag in ("math", "semantics", "mpadded", "mphantom", "menclose"):
            return self._convert_children(node, style)

        if tag == "mstyle":
            next_style = _variant_to_style(node.get("mathvariant"), style)
            return self._convert_children(node, next_style)

        if tag == "mrow":
            return self._convert_mrow(node, style)

        if tag == "mi":
            txt = node.text or ""
            if not txt:
                return []
            variant = node.get("mathvariant")
            eff_style = _variant_to_style(variant, style)
            # 多字符函数名（sin/cos/log/lim 等）按直立处理，单字符拉丁字母默认斜体
            if eff_style is None and len(txt) > 1:
                eff_style = "p"
            return [_create_math_run(txt, math_size_pt=self.math_size_pt, style=eff_style)]

        if tag == "mn":
            txt = node.text or ""
            if not txt:
                return []
            eff_style = _variant_to_style(node.get("mathvariant"), style) or "p"
            return [_create_math_run(txt, math_size_pt=self.math_size_pt, style=eff_style)]

        if tag == "mo":
            txt = node.text or ""
            if not txt:
                return []
            # 替换不可见乘号/函数应用符为合法空或标准符号
            if txt in ("\u2061", "\u2062", "\u2063", "\u2064"):
                return []
            eff_style = _variant_to_style(node.get("mathvariant"), style) or "p"
            return [_create_math_run(txt, math_size_pt=self.math_size_pt, style=eff_style)]

        if tag in ("mtext", "ms"):
            txt = "".join(node.itertext())
            if not txt:
                return []
            return [
                _create_math_run(
                    txt,
                    math_size_pt=self.math_size_pt,
                    style="p",
                    normal_text=True,
                )
            ]

        if tag == "mspace":
            return [_create_math_run(" ", math_size_pt=self.math_size_pt, style="p")]

        if tag == "mfrac":
            children = [c for c in node if isinstance(c.tag, str)]
            if len(children) < 2:
                return self._convert_children(node, style)
            f = _m("f")
            fpr = _m_sub(f, "fPr")
            thickness = (node.get("linethickness") or "").strip()
            ftype = "noBar" if thickness in ("0", "0px", "0pt", "0em") else "bar"
            _m_sub(fpr, "type", val=ftype)
            num = _m_sub(f, "num")
            for c in self._convert_node(children[0], style):
                num.append(c)
            den = _m_sub(f, "den")
            for c in self._convert_node(children[1], style):
                den.append(c)
            return [f]

        if tag == "msqrt":
            rad = _m("rad")
            pr = _m_sub(rad, "radPr")
            _m_sub(pr, "degHide", val="1")
            _m_sub(rad, "deg")
            e = _m_sub(rad, "e")
            for c in self._convert_children(node, style):
                e.append(c)
            return [rad]

        if tag == "mroot":
            children = [c for c in node if isinstance(c.tag, str)]
            if len(children) < 2:
                return self._convert_children(node, style)
            rad = _m("rad")
            pr = _m_sub(rad, "radPr")
            _m_sub(pr, "degHide", val="0")
            deg = _m_sub(rad, "deg")
            for c in self._convert_node(children[1], style):
                deg.append(c)
            e = _m_sub(rad, "e")
            for c in self._convert_node(children[0], style):
                e.append(c)
            return [rad]

        if tag == "msup":
            children = [c for c in node if isinstance(c.tag, str)]
            if len(children) < 2:
                return self._convert_children(node, style)
            nary_char = _extract_nary_operator(children[0])
            if nary_char is not None:
                return [self._build_nary("msup", children, nary_char, [], style)]
            el = _m("sSup")
            e = _m_sub(el, "e")
            for c in self._convert_node(children[0], style):
                e.append(c)
            sup = _m_sub(el, "sup")
            for c in self._convert_node(children[1], style):
                sup.append(c)
            return [el]

        if tag == "msub":
            children = [c for c in node if isinstance(c.tag, str)]
            if len(children) < 2:
                return self._convert_children(node, style)
            nary_char = _extract_nary_operator(children[0])
            if nary_char is not None:
                return [self._build_nary("msub", children, nary_char, [], style)]
            if _get_text(children[0]) in LIMIT_FUNCTIONS:
                lim_low = _m("limLow")
                e = _m_sub(lim_low, "e")
                for c in self._convert_node(children[0], style):
                    e.append(c)
                lim = _m_sub(lim_low, "lim")
                for c in self._convert_node(children[1], style):
                    lim.append(c)
                return [lim_low]
            el = _m("sSub")
            e = _m_sub(el, "e")
            for c in self._convert_node(children[0], style):
                e.append(c)
            sub = _m_sub(el, "sub")
            for c in self._convert_node(children[1], style):
                sub.append(c)
            return [el]

        if tag == "msubsup":
            children = [c for c in node if isinstance(c.tag, str)]
            if len(children) < 3:
                return self._convert_children(node, style)
            nary_char = _extract_nary_operator(children[0])
            if nary_char is not None:
                return [self._build_nary("msubsup", children, nary_char, [], style)]
            el = _m("sSubSup")
            e = _m_sub(el, "e")
            for c in self._convert_node(children[0], style):
                e.append(c)
            sub = _m_sub(el, "sub")
            for c in self._convert_node(children[1], style):
                sub.append(c)
            sup = _m_sub(el, "sup")
            for c in self._convert_node(children[2], style):
                sup.append(c)
            return [el]

        if tag == "munder":
            return self._convert_munder(node, style)

        if tag == "mover":
            return self._convert_mover(node, style)

        if tag == "munderover":
            return self._convert_munderover(node, style)

        if tag == "mfenced":
            beg = node.get("open", "(")
            end = node.get("close", ")")
            d = _m("d")
            dpr = _m_sub(d, "dPr")
            _m_sub(dpr, "begChr", val=beg)
            _m_sub(dpr, "endChr", val=end)
            e = _m_sub(d, "e")
            for c in self._convert_children(node, style):
                e.append(c)
            return [d]

        if tag == "mtable":
            return [self._convert_mtable(node, style)]

        # 未知标签安全透传子节点
        return self._convert_children(node, style)

    def _convert_mrow(
        self,
        node: etree._Element,
        style: Optional[str],
    ) -> List[etree._Element]:
        children = [c for c in node if isinstance(c.tag, str)]
        if len(children) >= 2:
            first_op = _is_delim_mo(children[0])
            last_op = _is_delim_mo(children[-1])
            # 识别成对定界符，例如 \left( ... \right) 或 \begin{pmatrix} / \begin{cases}
            if first_op is not None and last_op is not None:
                if DELIM_PAIRS.get(first_op) == last_op or (first_op == "{" and last_op in ("", ".")):
                    inner = children[1:-1]
                    d = _m("d")
                    dpr = _m_sub(d, "dPr")
                    _m_sub(dpr, "begChr", val=first_op)
                    _m_sub(dpr, "endChr", val="" if last_op == "." else last_op)
                    e = _m_sub(d, "e")
                    for c in self._convert_sequence(inner, style):
                        e.append(c)
                    return [d]
            # 兼容 latex2mathml 生成的 \begin{cases}（首节点为 "{"，紧接 mtable，无右括号）
            if first_op == "{" and len(children) == 2 and _local_tag(children[1]) == "mtable":
                d = _m("d")
                dpr = _m_sub(d, "dPr")
                _m_sub(dpr, "begChr", val="{")
                _m_sub(dpr, "endChr", val="")
                e = _m_sub(d, "e")
                e.append(self._convert_mtable(children[1], style))
                return [d]

        return self._convert_sequence(children, style)

    def _convert_munder(
        self,
        node: etree._Element,
        style: Optional[str],
    ) -> List[etree._Element]:
        children = [c for c in node if isinstance(c.tag, str)]
        if len(children) < 2:
            return self._convert_children(node, style)

        base, under = children[0], children[1]
        nary_char = _extract_nary_operator(base)
        if nary_char is not None:
            return [self._build_nary("munder", children, nary_char, [], style)]

        under_txt = _get_text(under)
        if under_txt in BAR_CHARS:
            bar = _m("bar")
            pr = _m_sub(bar, "barPr")
            _m_sub(pr, "pos", val="bot")
            e = _m_sub(bar, "e")
            for c in self._convert_node(base, style):
                e.append(c)
            return [bar]

        lim_low = _m("limLow")
        e = _m_sub(lim_low, "e")
        for c in self._convert_node(base, style):
            e.append(c)
        lim = _m_sub(lim_low, "lim")
        for c in self._convert_node(under, style):
            lim.append(c)
        return [lim_low]

    def _convert_mover(
        self,
        node: etree._Element,
        style: Optional[str],
    ) -> List[etree._Element]:
        children = [c for c in node if isinstance(c.tag, str)]
        if len(children) < 2:
            return self._convert_children(node, style)

        base, over = children[0], children[1]
        nary_char = _extract_nary_operator(base)
        if nary_char is not None:
            return [self._build_nary("mover", children, nary_char, [], style)]

        over_txt = _get_text(over)
        if over_txt in BAR_CHARS:
            bar = _m("bar")
            pr = _m_sub(bar, "barPr")
            _m_sub(pr, "pos", val="top")
            e = _m_sub(bar, "e")
            for c in self._convert_node(base, style):
                e.append(c)
            return [bar]

        if over_txt in ACCENT_CHAR_MAP:
            acc = _m("acc")
            pr = _m_sub(acc, "accPr")
            _m_sub(pr, "chr", val=ACCENT_CHAR_MAP[over_txt])
            e = _m_sub(acc, "e")
            for c in self._convert_node(base, style):
                e.append(c)
            return [acc]

        lim_upp = _m("limUpp")
        e = _m_sub(lim_upp, "e")
        for c in self._convert_node(base, style):
            e.append(c)
        lim = _m_sub(lim_upp, "lim")
        for c in self._convert_node(over, style):
            lim.append(c)
        return [lim_upp]

    def _convert_munderover(
        self,
        node: etree._Element,
        style: Optional[str],
    ) -> List[etree._Element]:
        children = [c for c in node if isinstance(c.tag, str)]
        if len(children) < 3:
            return self._convert_children(node, style)

        base, under, over = children[0], children[1], children[2]
        nary_char = _extract_nary_operator(base)
        if nary_char is not None:
            return [self._build_nary("munderover", children, nary_char, [], style)]

        # 普通底数带上下限：嵌套 limLow + limUpp
        lim_low = _m("limLow")
        e_low = _m_sub(lim_low, "e")
        for c in self._convert_node(base, style):
            e_low.append(c)
        lim_l = _m_sub(lim_low, "lim")
        for c in self._convert_node(under, style):
            lim_l.append(c)

        lim_upp = _m("limUpp")
        e_upp = _m_sub(lim_upp, "e")
        e_upp.append(lim_low)
        lim_u = _m_sub(lim_upp, "lim")
        for c in self._convert_node(over, style):
            lim_u.append(c)
        return [lim_upp]

    def _convert_mtable(
        self,
        node: etree._Element,
        style: Optional[str],
    ) -> etree._Element:
        m_el = _m("m")
        rows = [c for c in node if isinstance(c.tag, str) and _local_tag(c) in ("mtr", "mlabeledtr")]
        max_cols = 0
        parsed_rows: List[List[etree._Element]] = []
        for row in rows:
            cells = [c for c in row if isinstance(c.tag, str) and _local_tag(c) == "mtd"]
            max_cols = max(max_cols, len(cells))
            parsed_rows.append(cells)

        if max_cols > 0:
            mpr = _m_sub(m_el, "mPr")
            mcs = _m_sub(mpr, "mcs")
            mc = _m_sub(mcs, "mc")
            mcpr = _m_sub(mc, "mcPr")
            _m_sub(mcpr, "count", val=str(max_cols))
            _m_sub(mcpr, "mcJc", val="center")

        for cells in parsed_rows:
            mr = _m_sub(m_el, "mr")
            for cell in cells:
                e = _m_sub(mr, "e")
                for c in self._convert_children(cell, style):
                    e.append(c)
            # 补齐列数避免 Word 矩阵校验警告
            for _ in range(max_cols - len(cells)):
                _m_sub(mr, "e")

        return m_el


def latex_to_omml(
    latex: str,
    *,
    display: bool = False,
    math_size_pt: float = 12.0,
) -> OmmlConvertResult:
    r"""将一段 LaTeX 公式转为 Word 原生 OMML 节点。

    Parameters
    ----------
    latex : str
        原始 LaTeX 字符串（可含或不含外层 $/$$/\(...\)/\[...\]）。
    display : bool
        True 生成块级居中公式 `<m:oMathPara><m:oMath>...</m:oMath></m:oMathPara>`；
        False 生成行内公式 `<m:oMath>...</m:oMath>`。
    math_size_pt : float
        公式字号（磅），默认 12pt（小四）。
    """
    normalized = _preprocess_latex(latex)
    if not normalized:
        empty = _m("oMath")
        if display:
            para = _m("oMathPara")
            para.append(empty)
            return OmmlConvertResult(element=para)
        return OmmlConvertResult(element=empty)

    mathml_str: Optional[str] = None
    last_err: Optional[Exception] = None

    for candidate in (normalized, _fallback_clean_latex(normalized)):
        if not candidate:
            continue
        try:
            mathml_str = l2m.convert(candidate)
            break
        except Exception as exc:  # noqa: BLE001
            last_err = exc

    if mathml_str:
        try:
            math_root = etree.fromstring(mathml_str.encode("utf-8"))
            converter = _MathMLToOmmlConverter(math_size_pt=math_size_pt)
            omml_el = converter.convert_root(math_root, display=display)
            return OmmlConvertResult(element=omml_el, fallback_used=False)
        except Exception as exc:  # noqa: BLE001
            last_err = exc

    # 安全兜底：依然生成合法 <m:oMath> 节点，确保 Word 打开不报错
    omath = _m("oMath")
    omath.append(
        _create_math_run(
            normalized,
            math_size_pt=math_size_pt,
            style="p",
            normal_text=True,
        )
    )
    if display:
        para = _m("oMathPara")
        pr = _m_sub(para, "oMathParaPr")
        _m_sub(pr, "jc", val="center")
        para.append(omath)
        out_el = para
    else:
        out_el = omath

    return OmmlConvertResult(
        element=out_el,
        fallback_used=True,
        warning=f"公式降级为纯文本 OMML：{normalized[:60]} ({last_err})",
    )


def omml_to_xml_string(element: etree._Element) -> str:
    """将 OMML 节点序列化为 UTF-8 XML 字符串（便于测试与调试）。"""
    return etree.tostring(element, encoding="unicode")
