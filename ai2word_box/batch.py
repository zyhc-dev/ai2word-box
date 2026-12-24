"""单文件、纯文本与多文件批量转换辅助接口。"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Iterable, List, Optional, Tuple, Union

from .converter import ConversionOptions, ConversionStats, MarkdownToDocxConverter

SUPPORTED_INPUT_SUFFIXES = {".md", ".markdown", ".txt"}


@dataclass
class BatchItemResult:
    source: Path
    output: Optional[Path]
    success: bool
    stats: Optional[ConversionStats] = None
    error: Optional[str] = None


@dataclass
class BatchResult:
    items: List[BatchItemResult] = field(default_factory=list)

    @property
    def total(self) -> int:
        return len(self.items)

    @property
    def succeeded(self) -> int:
        return sum(1 for item in self.items if item.success)

    @property
    def failed(self) -> int:
        return sum(1 for item in self.items if not item.success)

    @property
    def total_maths(self) -> int:
        return sum(item.stats.total_maths for item in self.items if item.stats)


def read_text_auto_encoding(file_path: Path) -> str:
    """自动识别 UTF-8 / UTF-8-BOM / GB18030 读取中文文档，杜绝编码崩溃。"""
    raw = file_path.read_bytes()
    for enc in ("utf-8-sig", "utf-8", "gb18030", "gbk"):
        try:
            return raw.decode(enc)
        except UnicodeDecodeError:
            continue
    return raw.decode("utf-8", errors="replace")


def convert_markdown_text(
    markdown_text: str,
    output_path: Union[str, Path],
    options: Optional[ConversionOptions] = None,
) -> ConversionStats:
    """直接将 Markdown 字符串转换为指定 `.docx` 文件。"""
    converter = MarkdownToDocxConverter(options=options)
    return converter.convert_to_file(markdown_text, output_path)


def convert_markdown_file(
    input_path: Union[str, Path],
    output_path: Optional[Union[str, Path]] = None,
    options: Optional[ConversionOptions] = None,
) -> Tuple[Path, ConversionStats]:
    """将单个 `.md` / `.txt` 文件转换为 `.docx`。"""
    src = Path(input_path)
    if not src.exists():
        raise FileNotFoundError(f"输入文件不存在：{src}")
    out = Path(output_path) if output_path else src.with_suffix(".docx")
    text = read_text_auto_encoding(src)
    stats = convert_markdown_text(text, out, options=options)
    return out, stats


def collect_input_files(paths: Iterable[Union[str, Path]]) -> List[Path]:
    """展开传入的文件与文件夹列表，收集所有受支持的 `.md` / `.txt` 文件。"""
    result: List[Path] = []
    seen = set()
    for raw in paths:
        p = Path(raw)
        if p.is_dir():
            for child in sorted(p.rglob("*")):
                if child.is_file() and child.suffix.lower() in SUPPORTED_INPUT_SUFFIXES:
                    resolved = child.resolve()
                    if resolved not in seen:
                        seen.add(resolved)
                        result.append(child)
        elif p.is_file():
            resolved = p.resolve()
            if resolved not in seen:
                seen.add(resolved)
                result.append(p)
    return result


def convert_files(
    input_paths: Iterable[Union[str, Path]],
    output_dir: Optional[Union[str, Path]] = None,
    options: Optional[ConversionOptions] = None,
    progress_callback: Optional[Callable[[int, int, Path], None]] = None,
) -> BatchResult:
    """批量转换多个 `.md` / `.txt` 文件到 `.docx`。"""
    files = collect_input_files(input_paths)
    out_root = Path(output_dir) if output_dir else None
    if out_root:
        out_root.mkdir(parents=True, exist_ok=True)

    batch_result = BatchResult()
    total = len(files)
    for idx, src in enumerate(files, start=1):
        if progress_callback:
            progress_callback(idx, total, src)
        try:
            target = (out_root / f"{src.stem}.docx") if out_root else src.with_suffix(".docx")
            out_path, stats = convert_markdown_file(src, target, options=options)
            batch_result.items.append(
                BatchItemResult(source=src, output=out_path, success=True, stats=stats)
            )
        except Exception as exc:  # noqa: BLE001
            batch_result.items.append(
                BatchItemResult(source=src, output=None, success=False, error=str(exc))
            )

    return batch_result
