"""AI2Word 本地离线论文/公文公式排版器核心包。"""

from .batch import BatchResult, convert_files, convert_markdown_file, convert_markdown_text
from .converter import ConversionOptions, ConversionStats, MarkdownToDocxConverter
from .templates import StyleTemplate, get_template, list_templates

__version__ = "1.0.0"

__all__ = [
    "__version__",
    "BatchResult",
    "ConversionOptions",
    "ConversionStats",
    "MarkdownToDocxConverter",
    "StyleTemplate",
    "convert_files",
    "convert_markdown_file",
    "convert_markdown_text",
    "get_template",
    "list_templates",
]
