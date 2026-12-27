"""原生 LaTeX -> OMML 公式转换引擎单元测试。"""

from __future__ import annotations

import pytest

from ai2word_box.omml import M_NS, latex_to_omml, omml_to_xml_string


def _has_tag(el, local_name: str) -> bool:
    return bool(el.xpath(f".//m:{local_name}", namespaces={"m": M_NS}))


@pytest.mark.parametrize(
    "latex,expected_tags",
    [
        (r"\frac{a+b}{c+d}", ["f", "num", "den"]),
        (r"\sqrt{x^2 + y^2}", ["rad", "sSup"]),
        (r"\sqrt[3]{27} = 3", ["rad", "deg"]),
        (r"\sum_{i=1}^{n} x_i^2", ["nary", "sub", "sup"]),
        (r"\int_{0}^{\infty} e^{-x^2} \, dx = \frac{\sqrt{\pi}}{2}", ["nary", "f", "rad"]),
        (r"\left(\frac{Q K^\top}{\sqrt{d_k}}\right)", ["d", "f", "rad"]),
        (r"\begin{pmatrix} a & b \\ c & d \end{pmatrix}", ["m", "mr"]),
        (r"\hat{y}_i + \vec{v} + \bar{x}", ["acc", "bar"]),
        (r"\lim_{x \to 0} \frac{\sin x}{x} = 1", ["limLow", "f"]),
    ],
)
def test_common_academic_formulas_to_omml(latex: str, expected_tags: list[str]) -> None:
    res = latex_to_omml(latex, display=False)
    assert not res.fallback_used, f"不应降级：{res.warning}"
    assert res.element.tag == f"{{{M_NS}}}oMath"
    for tag in expected_tags:
        assert _has_tag(res.element, tag), f"公式 {latex} 缺少 OMML 节点 <m:{tag}>:\n{omml_to_xml_string(res.element)}"


def test_display_formula_wraps_omath_para() -> None:
    res = latex_to_omml(r"E = mc^2", display=True)
    assert not res.fallback_used
    assert res.element.tag == f"{{{M_NS}}}oMathPara"
    assert _has_tag(res.element, "oMath")
    assert _has_tag(res.element, "sSup")


def test_strips_outer_delimiters_and_macros() -> None:
    res = latex_to_omml(r"$$\displaystyle \operatorname{argmin}_\theta \mathcal{L}(\theta)$$", display=True)
    assert not res.fallback_used
    xml = omml_to_xml_string(res.element)
    assert "argmin" in xml
    assert "oMathPara" in xml


def test_unusual_latex_graceful_fallback_stays_valid_omml() -> None:
    res = latex_to_omml(r"\completelyUnknownMacroThatBreaks{1}{2}{3", display=False)
    assert res.element.tag == f"{{{M_NS}}}oMath"
    assert _has_tag(res.element, "r")
    assert _has_tag(res.element, "t")
