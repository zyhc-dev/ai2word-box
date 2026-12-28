"""AI2Word 现代浅色商务风 Qt6 桌面主界面。"""

from __future__ import annotations

import os
import sys
import time
from pathlib import Path
from typing import List, Optional

from PySide6.QtCore import QEvent, QMimeData, Qt, QTimer, QUrl, Signal
from PySide6.QtGui import QColor, QDesktopServices, QDragEnterEvent, QDropEvent, QFont, QIcon, QPainter, QPixmap
from PySide6.QtWidgets import (
    QApplication,
    QButtonGroup,
    QCheckBox,
    QComboBox,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMainWindow,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QStackedWidget,
    QStatusBar,
    QVBoxLayout,
    QWidget,
)

from ai2word_box import __version__
from ai2word_box.batch import (
    SUPPORTED_INPUT_SUFFIXES,
    collect_input_files,
    convert_files,
    convert_markdown_text,
    read_text_auto_encoding,
)
from ai2word_box.converter import ConversionOptions
from ai2word_box.parser import (
    CodeBlock,
    HeadingBlock,
    InlineMathSpan,
    MathBlock,
    ParagraphBlock,
    TableBlock,
    parse_markdown,
)
from ai2word_box.templates import StyleTemplate, list_templates

DEFAULT_DEMO_MARKDOWN = """# 基于注意力机制的轻量级时序预测模型研究

> 摘要：本文针对工业传感器数据中的非平稳波动与长程依赖问题，提出一种融合稀疏注意力与残差卷积的混合预测架构，在多个公开数据集上显著降低了均方根误差。

## 1. 引言与问题定义

给定历史观测序列 $X = \\{x_1, x_2, \\dots, x_T\\} \\in \\mathbb{R}^{T \\times d}$，我们的目标是预测未来 $H$ 步的系统状态 \\(\\hat{Y} = \\{\\hat{y}_{T+1}, \\dots, \\hat{y}_{T+H}\\}\\)。相较于传统循环神经网络，注意力机制能够直接建立任意时刻间的全局关联。

## 2. 核心数学模型

### 2.1 缩放点积注意力

在多头自注意力层中，查询矩阵 $Q$、键矩阵 $K$ 与值矩阵 $V$ 满足如下映射关系：

$$
\\mathrm{Attention}(Q, K, V) = \\mathrm{softmax}\\left(\\frac{Q K^{\\top}}{\\sqrt{d_k}}\\right) V
$$

### 2.2 复合损失函数与正则项

为兼顾趋势拟合精度与极端异常值鲁棒性，定义带 $L_2$ 权重衰减的复合优化目标：

$$
\\mathcal{L}(\\theta) = \\frac{1}{N} \\sum_{i=1}^{N} \\sqrt{(y_i - \\hat{y}_i)^2 + \\epsilon^2} + \\lambda \\int_{0}^{T} \\| \\nabla f_\\theta(t) \\|_2^2 \\, dt
$$

## 3. 实验对比结果（学术三线表）

| 模型名称 | MAE ↓ | RMSE ↓ | 推理延迟 (ms) | 参数量 ($M$) |
| :--- | :---: | :---: | :---: | :---: |
| ARIMA 基线 | 0.418 | 0.562 | **1.2** | 0.01 |
| LSTM-Attention | 0.285 | 0.391 | 8.6 | 4.82 |
| **本文方法 (Sparse-TS)** | **0.214** | **0.298** | 3.4 | **1.95** |

## 4. 关键推理代码片段

```python
import math

def scaled_dot_product(q, k, v, d_k: int):
    scale = 1.0 / math.sqrt(d_k)
    return (q @ k.T) * scale @ v
```

## 5. 主要结论

1. 原生公式排版：所有行内公式与独立方程均直接输出为 Word **原生可编辑 OMML 公式对象**。
2. 一键三线表：自动识别 Markdown 表格并渲染为符合高校学位论文规范的三线表。
3. 隐私安全保障：100% 本地离线运算，论文初稿与公文数据绝不触网。
"""


def _create_app_icon() -> QIcon:
    """绘制简洁现代的深海蓝白底应用图标（无需外部 .ico 文件）。"""
    pix = QPixmap(64, 64)
    pix.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pix)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.setBrush(QColor("#1D4ED8"))
    painter.setPen(Qt.PenStyle.NoPen)
    painter.drawRoundedRect(2, 2, 60, 60, 14, 14)

    painter.setPen(QColor("#FFFFFF"))
    font = QFont("Microsoft YaHei UI", 22, QFont.Weight.Bold)
    painter.setFont(font)
    painter.drawText(pix.rect(), Qt.AlignmentFlag.AlignCenter, "W")
    painter.end()
    return QIcon(pix)


class DropMarkdownEdit(QPlainTextEdit):
    """支持拖拽 .md / .txt 文件的纯文本编辑器。"""

    files_dropped = Signal(list)

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setAcceptDrops(True)

    def dragEnterEvent(self, event: QDragEnterEvent) -> None:
        if event.mimeData().hasUrls():
            urls = event.mimeData().urls()
            if any(Path(u.toLocalFile()).is_dir() or Path(u.toLocalFile()).suffix.lower() in SUPPORTED_INPUT_SUFFIXES for u in urls if u.isLocalFile()):
                event.acceptProposedAction()
                return
        super().dragEnterEvent(event)

    def dropEvent(self, event: QDropEvent) -> None:
        if event.mimeData().hasUrls():
            paths = [u.toLocalFile() for u in event.mimeData().urls() if u.isLocalFile()]
            if paths:
                self.files_dropped.emit(paths)
                event.acceptProposedAction()
                return
        super().dropEvent(event)


class DropFileListWidget(QListWidget):
    """支持批量拖拽多个 .md / .txt 文件或文件夹的队列控件。"""

    files_dropped = Signal(list)

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setAcceptDrops(True)

    def dragEnterEvent(self, event: QDragEnterEvent) -> None:
        if event.mimeData().hasUrls():
            event.acceptProposedAction()
        else:
            super().dragEnterEvent(event)

    def dragMoveEvent(self, event) -> None:
        if event.mimeData().hasUrls():
            event.acceptProposedAction()
        else:
            super().dragMoveEvent(event)

    def dropEvent(self, event: QDropEvent) -> None:
        if event.mimeData().hasUrls():
            paths = [u.toLocalFile() for u in event.mimeData().urls() if u.isLocalFile()]
            if paths:
                self.files_dropped.emit(paths)
                event.acceptProposedAction()
                return
        super().dropEvent(event)


class TemplateCard(QFrame):
    """现代浅色可单选模板卡片。"""

    clicked = Signal(str)

    def __init__(self, tpl: StyleTemplate, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.template = tpl
        self._selected = False
        self.setObjectName("TemplateCard")
        self.setCursor(Qt.CursorShape.PointingHandCursor)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(14, 11, 14, 11)
        layout.setSpacing(5)

        top_row = QHBoxLayout()
        top_row.setSpacing(8)

        self.dot = QLabel("●")
        self.dot.setStyleSheet(f"color: #{tpl.accent_hex}; font-size: 13px; background: transparent;")
        top_row.addWidget(self.dot)

        self.title_lbl = QLabel(tpl.name)
        self.title_lbl.setStyleSheet(
            "font-size: 13.5px; font-weight: 700; color: #0F172A; background: transparent;"
        )
        top_row.addWidget(self.title_lbl)
        top_row.addStretch()

        self.check_badge = QLabel("已选用")
        self.check_badge.setStyleSheet(
            "font-size: 11px; font-weight: 600; color: #1D4ED8; "
            "background: #DBEAFE; border-radius: 9px; padding: 2px 8px;"
        )
        self.check_badge.hide()
        top_row.addWidget(self.check_badge)
        layout.addLayout(top_row)

        tagline_lbl = QLabel(tpl.tagline)
        tagline_lbl.setWordWrap(True)
        tagline_lbl.setStyleSheet("font-size: 12px; color: #475569; background: transparent;")
        layout.addWidget(tagline_lbl)

        self._refresh_style()

    def set_selected(self, selected: bool) -> None:
        self._selected = selected
        self.check_badge.setVisible(selected)
        self._refresh_style()

    def _refresh_style(self) -> None:
        if self._selected:
            self.setStyleSheet(
                """
                QFrame#TemplateCard {
                    background-color: #EFF6FF;
                    border: 2px solid #2563EB;
                    border-radius: 10px;
                }
                """
            )
        else:
            self.setStyleSheet(
                """
                QFrame#TemplateCard {
                    background-color: #FFFFFF;
                    border: 1px solid #E2E8F0;
                    border-radius: 10px;
                }
                QFrame#TemplateCard:hover {
                    border: 1px solid #93C5FD;
                    background-color: #F8FAFC;
                }
                """
            )

    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self.clicked.emit(self.template.key)
        super().mousePressEvent(event)


class AI2WordMainWindow(QMainWindow):
    """《AI2Word 本地离线论文/公文公式排版器》主窗口。"""

    def __init__(self, preload_demo: bool = True) -> None:
        super().__init__()
        self.setWindowTitle(f"AI2Word 本地离线论文/公文公式排版器 v{__version__}")
        self.setWindowIcon(_create_app_icon())
        self.resize(1240, 800)
        self.setMinimumSize(1020, 680)

        self._selected_template = "academic"
        self._template_cards: dict[str, TemplateCard] = {}
        self._batch_files: List[Path] = []
        self._last_output_path: Optional[Path] = None
        self._last_output_dir: Optional[Path] = None
        self._current_source_name: str = "AI排版文档"

        self._stats_timer = QTimer(self)
        self._stats_timer.setSingleShot(True)
        self._stats_timer.setInterval(260)
        self._stats_timer.timeout.connect(self._update_live_stats)

        self._apply_global_stylesheet()
        self._build_ui()
        self._select_template("academic")

        if preload_demo:
            self.editor.setPlainText(DEFAULT_DEMO_MARKDOWN)
            self._current_source_name = "基于注意力机制的轻量级时序预测模型研究"
            self._update_live_stats()

    def _apply_global_stylesheet(self) -> None:
        self.setStyleSheet(
            """
            QMainWindow, QWidget {
                font-family: "Microsoft YaHei UI", "Microsoft YaHei", "PingFang SC", sans-serif;
                color: #0F172A;
            }
            QMainWindow {
                background-color: #F1F5F9;
            }
            QFrame#Card {
                background-color: #FFFFFF;
                border: 1px solid #E2E8F0;
                border-radius: 12px;
            }
            QFrame#TopBar {
                background-color: #FFFFFF;
                border-bottom: 1px solid #E2E8F0;
            }
            QPlainTextEdit {
                background-color: #F8FAFC;
                border: 1px solid #CBD5E1;
                border-radius: 8px;
                padding: 12px;
                font-family: "Cascadia Mono", "Consolas", "Microsoft YaHei UI", monospace;
                font-size: 13px;
                color: #1E293B;
                selection-background-color: #BFDBFE;
            }
            QPlainTextEdit:focus {
                border: 1.5px solid #2563EB;
                background-color: #FFFFFF;
            }
            QListWidget {
                background-color: #F8FAFC;
                border: 1.5px dashed #94A3B8;
                border-radius: 8px;
                padding: 8px;
                font-size: 13px;
                color: #1E293B;
            }
            QListWidget::item {
                padding: 8px 10px;
                margin-bottom: 4px;
                border-radius: 6px;
                background-color: #FFFFFF;
                border: 1px solid #E2E8F0;
            }
            QListWidget::item:selected {
                background-color: #EFF6FF;
                border: 1px solid #2563EB;
                color: #1E3A8A;
            }
            QPushButton#SecondaryBtn {
                background-color: #FFFFFF;
                border: 1px solid #CBD5E1;
                border-radius: 7px;
                padding: 6px 12px;
                font-size: 12.5px;
                font-weight: 500;
                color: #334155;
            }
            QPushButton#SecondaryBtn:hover {
                background-color: #F8FAFC;
                border-color: #94A3B8;
                color: #0F172A;
            }
            QPushButton#TabBtn {
                background-color: transparent;
                border: none;
                border-radius: 7px;
                padding: 7px 14px;
                font-size: 13px;
                font-weight: 600;
                color: #475569;
            }
            QPushButton#TabBtn:checked {
                background-color: #1D4ED8;
                color: #FFFFFF;
            }
            QPushButton#PrimaryBtn {
                background-color: #1D4ED8;
                border: none;
                border-radius: 10px;
                padding: 13px 18px;
                font-size: 15px;
                font-weight: 700;
                color: #FFFFFF;
            }
            QPushButton#PrimaryBtn:hover {
                background-color: #1E40AF;
            }
            QPushButton#PrimaryBtn:pressed {
                background-color: #1E3A8A;
            }
            QComboBox, QLineEdit {
                background-color: #FFFFFF;
                border: 1px solid #CBD5E1;
                border-radius: 7px;
                padding: 6px 10px;
                font-size: 12.5px;
                color: #0F172A;
            }
            QComboBox:focus, QLineEdit:focus {
                border: 1.5px solid #2563EB;
            }
            QCheckBox {
                font-size: 12.5px;
                color: #334155;
                spacing: 6px;
            }
            """
        )

    def _build_ui(self) -> None:
        central = QWidget()
        self.setCentralWidget(central)
        root_layout = QVBoxLayout(central)
        root_layout.setContentsMargins(0, 0, 0, 0)
        root_layout.setSpacing(0)

        # ---------------- 顶部商务标题栏 + 隐私安全徽章 ----------------
        top_bar = QFrame()
        top_bar.setObjectName("TopBar")
        top_bar.setFixedHeight(68)
        top_layout = QHBoxLayout(top_bar)
        top_layout.setContentsMargins(22, 10, 22, 10)
        top_layout.setSpacing(14)

        logo_badge = QLabel("W")
        logo_badge.setFixedSize(40, 40)
        logo_badge.setAlignment(Qt.AlignmentFlag.AlignCenter)
        logo_badge.setStyleSheet(
            "background-color: #1D4ED8; color: #FFFFFF; font-size: 20px; "
            "font-weight: 800; border-radius: 10px;"
        )
        top_layout.addWidget(logo_badge)

        title_col = QVBoxLayout()
        title_col.setSpacing(2)
        app_title = QLabel("AI2Word 本地离线论文/公文公式排版器")
        app_title.setStyleSheet("font-size: 17px; font-weight: 800; color: #0F172A;")
        app_sub = QLabel("一键解决 DeepSeek / ChatGPT / Gemini / Kimi 复制到 Word 公式乱码、符号残留、表格塌陷")
        app_sub.setStyleSheet("font-size: 12px; color: #64748B;")
        title_col.addWidget(app_title)
        title_col.addWidget(app_sub)
        top_layout.addLayout(title_col)
        top_layout.addStretch()

        privacy_badge = QLabel("🔒 100% 本地离线 · 绝不上传论文/公文隐私")
        privacy_badge.setStyleSheet(
            "background-color: #ECFDF5; color: #047857; border: 1px solid #A7F3D0; "
            "border-radius: 16px; padding: 7px 14px; font-size: 12.5px; font-weight: 700;"
        )
        top_layout.addWidget(privacy_badge)

        root_layout.addWidget(top_bar)

        # ---------------- 主体双栏工作区 ----------------
        body = QWidget()
        body_layout = QHBoxLayout(body)
        body_layout.setContentsMargins(18, 16, 18, 16)
        body_layout.setSpacing(16)

        # === 左侧面板：Markdown 粘贴 / 批量文件队列 ===
        left_card = QFrame()
        left_card.setObjectName("Card")
        left_layout = QVBoxLayout(left_card)
        left_layout.setContentsMargins(16, 14, 16, 14)
        left_layout.setSpacing(10)

        mode_row = QHBoxLayout()
        mode_row.setSpacing(8)

        tab_box = QFrame()
        tab_box.setObjectName("TabBox")
        tab_box.setStyleSheet("QFrame#TabBox { background-color: #F1F5F9; border-radius: 9px; padding: 2px; }")
        tab_box_layout = QHBoxLayout(tab_box)
        tab_box_layout.setContentsMargins(3, 3, 3, 3)
        tab_box_layout.setSpacing(4)

        self.btn_mode_paste = QPushButton("粘贴文本转换")
        self.btn_mode_paste.setObjectName("TabBtn")
        self.btn_mode_paste.setCheckable(True)
        self.btn_mode_paste.setChecked(True)

        self.btn_mode_batch = QPushButton("批量文件队列 (0)")
        self.btn_mode_batch.setObjectName("TabBtn")
        self.btn_mode_batch.setCheckable(True)

        self.mode_group = QButtonGroup(self)
        self.mode_group.setExclusive(True)
        self.mode_group.addButton(self.btn_mode_paste, 0)
        self.mode_group.addButton(self.btn_mode_batch, 1)
        self.btn_mode_paste.clicked.connect(lambda: self._switch_input_mode(0))
        self.btn_mode_batch.clicked.connect(lambda: self._switch_input_mode(1))

        tab_box_layout.addWidget(self.btn_mode_paste)
        tab_box_layout.addWidget(self.btn_mode_batch)
        mode_row.addWidget(tab_box)
        mode_row.addStretch()

        btn_paste = QPushButton("粘贴剪贴板")
        btn_paste.setObjectName("SecondaryBtn")
        btn_paste.clicked.connect(self._paste_from_clipboard)
        mode_row.addWidget(btn_paste)

        btn_import = QPushButton("导入 .md/.txt")
        btn_import.setObjectName("SecondaryBtn")
        btn_import.clicked.connect(self._browse_files)
        mode_row.addWidget(btn_import)

        btn_demo = QPushButton("载入论文示例")
        btn_demo.setObjectName("SecondaryBtn")
        btn_demo.clicked.connect(self._load_demo)
        mode_row.addWidget(btn_demo)

        btn_clear = QPushButton("清空")
        btn_clear.setObjectName("SecondaryBtn")
        btn_clear.clicked.connect(self._clear_current)
        mode_row.addWidget(btn_clear)

        left_layout.addLayout(mode_row)

        # 堆叠视图：0=文本粘贴，1=批量文件队列
        self.input_stack = QStackedWidget()

        # Page 0: Markdown 文本编辑器
        paste_page = QWidget()
        paste_layout = QVBoxLayout(paste_page)
        paste_layout.setContentsMargins(0, 0, 0, 0)
        paste_layout.setSpacing(6)

        hint_lbl = QLabel("提示：直接粘贴 DeepSeek / ChatGPT / Kimi 回复（保留 $...$、$$...$$ 与表格），或直接将 .md / .txt 文件拖入下方")
        hint_lbl.setStyleSheet("font-size: 12px; color: #64748B;")
        paste_layout.addWidget(hint_lbl)

        self.editor = DropMarkdownEdit()
        self.editor.setPlaceholderText("在此粘贴 AI 生成的 Markdown + LaTeX 公式内容，或将 .md / .txt 文件拖入此区域...")
        self.editor.textChanged.connect(self._schedule_stats_update)
        self.editor.files_dropped.connect(self._handle_dropped_paths)
        paste_layout.addWidget(self.editor, 1)

        self.input_stack.addWidget(paste_page)

        # Page 1: 批量文件拖拽队列
        batch_page = QWidget()
        batch_layout = QVBoxLayout(batch_page)
        batch_layout.setContentsMargins(0, 0, 0, 0)
        batch_layout.setSpacing(8)

        batch_hint = QLabel("将多个 .md / .txt 文件或整个文件夹拖入下方列表，一键批量转换为规范 .docx（原文件绝不被修改）")
        batch_hint.setStyleSheet("font-size: 12px; color: #64748B;")
        batch_layout.addWidget(batch_hint)

        self.batch_list = DropFileListWidget()
        self.batch_list.files_dropped.connect(self._add_batch_paths)
        batch_layout.addWidget(self.batch_list, 1)

        batch_tools = QHBoxLayout()
        btn_add_files = QPushButton("添加多个文件")
        btn_add_files.setObjectName("SecondaryBtn")
        btn_add_files.clicked.connect(self._browse_batch_files)
        batch_tools.addWidget(btn_add_files)

        btn_add_dir = QPushButton("添加整个文件夹")
        btn_add_dir.setObjectName("SecondaryBtn")
        btn_add_dir.clicked.connect(self._browse_batch_folder)
        batch_tools.addWidget(btn_add_dir)

        btn_rm_sel = QPushButton("移除选中")
        btn_rm_sel.setObjectName("SecondaryBtn")
        btn_rm_sel.clicked.connect(self._remove_selected_batch)
        batch_tools.addWidget(btn_rm_sel)
        batch_tools.addStretch()
        batch_layout.addLayout(batch_tools)

        self.input_stack.addWidget(batch_page)
        left_layout.addWidget(self.input_stack, 1)

        # 底部实时识别统计条
        stats_bar = QFrame()
        stats_bar.setStyleSheet(
            "background-color: #F8FAFC; border: 1px solid #E2E8F0; border-radius: 8px;"
        )
        stats_layout = QHBoxLayout(stats_bar)
        stats_layout.setContentsMargins(12, 7, 12, 7)

        self.live_stats_lbl = QLabel("实时解析：等待输入内容...")
        self.live_stats_lbl.setStyleSheet("font-size: 12px; font-weight: 600; color: #334155;")
        stats_layout.addWidget(self.live_stats_lbl)
        stats_layout.addStretch()

        omml_tag = QLabel("原生 OMML 可编辑公式引擎已就绪")
        omml_tag.setStyleSheet("font-size: 11.5px; font-weight: 600; color: #1D4ED8;")
        stats_layout.addWidget(omml_tag)

        left_layout.addWidget(stats_bar)

        body_layout.addWidget(left_card, 60)

        # === 右侧面板：模板卡片 + 导出选项 + 生成操作 ===
        right_col = QVBoxLayout()
        right_col.setSpacing(12)

        # 1) 模板选择卡片
        tpl_card = QFrame()
        tpl_card.setObjectName("Card")
        tpl_layout = QVBoxLayout(tpl_card)
        tpl_layout.setContentsMargins(16, 14, 16, 14)
        tpl_layout.setSpacing(9)

        tpl_header = QLabel("1. 选择 Word 预设样式模板")
        tpl_header.setStyleSheet("font-size: 14px; font-weight: 700; color: #0F172A;")
        tpl_layout.addWidget(tpl_header)

        for tpl in list_templates():
            card = TemplateCard(tpl)
            card.clicked.connect(self._select_template)
            self._template_cards[tpl.key] = card
            tpl_layout.addWidget(card)

        right_col.addWidget(tpl_card)

        # 2) 排版微调与导出选项卡片
        opt_card = QFrame()
        opt_card.setObjectName("Card")
        opt_layout = QVBoxLayout(opt_card)
        opt_layout.setContentsMargins(16, 14, 16, 14)
        opt_layout.setSpacing(10)

        opt_header = QLabel("2. 排版微调与导出设置")
        opt_header.setStyleSheet("font-size: 14px; font-weight: 700; color: #0F172A;")
        opt_layout.addWidget(opt_header)

        row_tbl = QHBoxLayout()
        lbl_tbl = QLabel("表格渲染风格：")
        lbl_tbl.setStyleSheet("font-size: 12.5px; color: #334155;")
        self.combo_table = QComboBox()
        self.combo_table.addItem("跟随模板默认（推荐）", None)
        self.combo_table.addItem("学术规范三线表", "three_line")
        self.combo_table.addItem("现代蓝灰商务表", "business")
        self.combo_table.addItem("公文全框线表", "grid")
        row_tbl.addWidget(lbl_tbl)
        row_tbl.addWidget(self.combo_table, 1)
        opt_layout.addLayout(row_tbl)

        row_hdr = QHBoxLayout()
        lbl_hdr = QLabel("可选页眉文字：")
        lbl_hdr.setStyleSheet("font-size: 12.5px; color: #334155;")
        self.input_header = QLineEdit()
        self.input_header.setPlaceholderText("留空则不添加页眉（如：2026年期末论文）")
        row_hdr.addWidget(lbl_hdr)
        row_hdr.addWidget(self.input_header, 1)
        opt_layout.addLayout(row_hdr)

        checks_row = QHBoxLayout()
        self.chk_page_num = QCheckBox("页脚自动页码")
        self.chk_page_num.setChecked(True)
        self.chk_indent = QCheckBox("遵循模板首行缩进")
        self.chk_indent.setChecked(True)
        self.chk_auto_open = QCheckBox("生成后直接打开")
        self.chk_auto_open.setChecked(True)
        checks_row.addWidget(self.chk_page_num)
        checks_row.addWidget(self.chk_indent)
        checks_row.addWidget(self.chk_auto_open)
        checks_row.addStretch()
        opt_layout.addLayout(checks_row)

        right_col.addWidget(opt_card)

        # 3) 一键生成与结果反馈卡片
        action_card = QFrame()
        action_card.setObjectName("Card")
        action_layout = QVBoxLayout(action_card)
        action_layout.setContentsMargins(16, 14, 16, 14)
        action_layout.setSpacing(10)

        self.btn_convert = QPushButton("⚡ 一键生成规范 Word (.docx)")
        self.btn_convert.setObjectName("PrimaryBtn")
        self.btn_convert.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_convert.clicked.connect(self._run_conversion)
        action_layout.addWidget(self.btn_convert)

        quick_row = QHBoxLayout()
        quick_row.setSpacing(8)
        self.btn_open_last = QPushButton("打开最近生成的 Word")
        self.btn_open_last.setObjectName("SecondaryBtn")
        self.btn_open_last.setEnabled(False)
        self.btn_open_last.clicked.connect(self._open_last_file)

        self.btn_open_dir = QPushButton("打开输出文件夹")
        self.btn_open_dir.setObjectName("SecondaryBtn")
        self.btn_open_dir.setEnabled(False)
        self.btn_open_dir.clicked.connect(self._open_last_dir)

        quick_row.addWidget(self.btn_open_last, 1)
        quick_row.addWidget(self.btn_open_dir, 1)
        action_layout.addLayout(quick_row)

        self.result_status_lbl = QLabel("就绪：点击上方按钮，零等待离线生成可编辑 .docx 文档。")
        self.result_status_lbl.setWordWrap(True)
        self.result_status_lbl.setStyleSheet(
            "background-color: #F8FAFC; border: 1px solid #E2E8F0; border-radius: 8px; "
            "padding: 9px 11px; font-size: 12px; color: #475569;"
        )
        action_layout.addWidget(self.result_status_lbl)

        right_col.addWidget(action_card)
        right_col.addStretch()

        body_layout.addLayout(right_col, 40)
        root_layout.addWidget(body, 1)

        # 底部状态栏：克制零弹窗官网与教程入口
        status_bar = QStatusBar()
        self.setStatusBar(status_bar)
        status_bar.showMessage("纯本地离线公式排版引擎就绪 · 100% 免费开源")

        link_style = (
            "QPushButton { border: none; background: transparent; color: #1D4ED8; "
            "font-size: 12px; font-weight: 600; padding: 2px 8px; } "
            "QPushButton:hover { color: #1E40AF; text-decoration: underline; }"
        )
        btn_site = QPushButton("🌐 更多免费工具与模板(官网) ↗")
        btn_site.setCursor(Qt.CursorShape.PointingHandCursor)
        btn_site.setStyleSheet(link_style)
        btn_site.setToolTip("访问轻效工具箱官网获取更新与全部免费学习/求职模板")
        btn_site.clicked.connect(lambda: QDesktopServices.openUrl(QUrl("https://zyhc-dev.github.io/")))

        btn_bili = QPushButton("📺 作者 B 站教程 ↗")
        btn_bili.setCursor(Qt.CursorShape.PointingHandCursor)
        btn_bili.setStyleSheet(link_style)
        btn_bili.setToolTip("前往 B 站查看使用视频与新工具上新通知")
        btn_bili.clicked.connect(lambda: QDesktopServices.openUrl(QUrl("https://space.bilibili.com/357812388")))

        status_bar.addPermanentWidget(btn_site)
        status_bar.addPermanentWidget(btn_bili)

    # ------------------------ 交互逻辑 ------------------------

    def _select_template(self, key: str) -> None:
        self._selected_template = key
        for k, card in self._template_cards.items():
            card.set_selected(k == key)

    def _switch_input_mode(self, mode_idx: int) -> None:
        self.input_stack.setCurrentIndex(mode_idx)
        if mode_idx == 0:
            self.btn_mode_paste.setChecked(True)
            self.btn_convert.setText("⚡ 一键生成规范 Word (.docx)")
        else:
            self.btn_mode_batch.setChecked(True)
            count = len(self._batch_files)
            self.btn_convert.setText(f"⚡ 一键批量转换 ({count} 个文件)")

    def _schedule_stats_update(self) -> None:
        self._stats_timer.start()

    def _update_live_stats(self) -> None:
        text = self.editor.toPlainText()
        if not text.strip():
            self.live_stats_lbl.setText("实时解析：等待粘贴或拖入 Markdown 内容")
            return
        blocks = parse_markdown(text)
        headings = sum(1 for b in blocks if isinstance(b, HeadingBlock))
        block_maths = sum(1 for b in blocks if isinstance(b, MathBlock))
        tables = sum(1 for b in blocks if isinstance(b, TableBlock))
        codes = sum(1 for b in blocks if isinstance(b, CodeBlock))
        inline_maths = 0
        for b in blocks:
            if isinstance(b, (ParagraphBlock, HeadingBlock)):
                inline_maths += sum(1 for n in b.inlines if isinstance(n, InlineMathSpan))
            elif isinstance(b, TableBlock):
                for cell in b.headers:
                    inline_maths += sum(1 for n in cell if isinstance(n, InlineMathSpan))
                for row in b.rows:
                    for cell in row:
                        inline_maths += sum(1 for n in cell if isinstance(n, InlineMathSpan))
        total_math = block_maths + inline_maths
        self.live_stats_lbl.setText(
            f"已识别：标题 {headings} · 原生公式 {total_math}（块级 {block_maths} / 行内 {inline_maths}）· 表格 {tables} · 代码块 {codes}"
        )

    def _paste_from_clipboard(self) -> None:
        clip = QApplication.clipboard()
        txt = clip.text()
        if txt:
            self._switch_input_mode(0)
            self.editor.setPlainText(txt)
            self._current_source_name = "剪贴板AI排版文档"
            self._update_live_stats()

    def _load_demo(self) -> None:
        self._switch_input_mode(0)
        self.editor.setPlainText(DEFAULT_DEMO_MARKDOWN)
        self._current_source_name = "基于注意力机制的轻量级时序预测模型研究"
        self._update_live_stats()

    def _clear_current(self) -> None:
        if self.input_stack.currentIndex() == 0:
            self.editor.clear()
            self._update_live_stats()
        else:
            self._batch_files.clear()
            self._refresh_batch_list()

    def _handle_dropped_paths(self, paths: List[str]) -> None:
        collected = collect_input_files(paths)
        if not collected:
            QMessageBox.information(self, "未检测到支持文件", "请拖入 .md、.markdown 或 .txt 格式的文档。")
            return
        if len(collected) == 1 and self.input_stack.currentIndex() == 0:
            src = collected[0]
            self.editor.setPlainText(read_text_auto_encoding(src))
            self._current_source_name = src.stem
            self._update_live_stats()
            self._set_status(f"已载入文件：{src.name}，点击右侧按钮即可一键转换。", success=True)
        else:
            self._add_batch_paths([str(p) for p in collected])
            self._switch_input_mode(1)

    def _browse_files(self) -> None:
        files, _ = QFileDialog.getOpenFileNames(
            self,
            "选择 Markdown 或文本文件（可多选）",
            "",
            "Markdown / 文本 (*.md *.markdown *.txt);;所有文件 (*.*)",
        )
        if files:
            self._handle_dropped_paths(files)

    def _browse_batch_files(self) -> None:
        files, _ = QFileDialog.getOpenFileNames(
            self,
            "选择要批量转换的 Markdown / 文本文件",
            "",
            "Markdown / 文本 (*.md *.markdown *.txt);;所有文件 (*.*)",
        )
        if files:
            self._add_batch_paths(files)

    def _browse_batch_folder(self) -> None:
        folder = QFileDialog.getExistingDirectory(self, "选择包含 Markdown / TXT 的文件夹")
        if folder:
            self._add_batch_paths([folder])

    def _add_batch_paths(self, paths: List[str]) -> None:
        collected = collect_input_files(paths)
        existing = {p.resolve() for p in self._batch_files}
        added = 0
        for p in collected:
            if p.resolve() not in existing:
                self._batch_files.append(p)
                existing.add(p.resolve())
                added += 1
        self._refresh_batch_list()
        if added > 0:
            self._set_status(f"已添加 {added} 个文件至批量队列，当前共 {len(self._batch_files)} 个。", success=True)

    def _remove_selected_batch(self) -> None:
        rows = sorted((idx.row() for idx in self.batch_list.selectedIndexes()), reverse=True)
        for r in rows:
            if 0 <= r < len(self._batch_files):
                self._batch_files.pop(r)
        self._refresh_batch_list()

    def _refresh_batch_list(self) -> None:
        self.batch_list.clear()
        for p in self._batch_files:
            item = QListWidgetItem(f"📄 {p.name}    ({p.parent})")
            self.batch_list.addItem(item)
        count = len(self._batch_files)
        self.btn_mode_batch.setText(f"批量文件队列 ({count})")
        if self.input_stack.currentIndex() == 1:
            self.btn_convert.setText(f"⚡ 一键批量转换 ({count} 个文件)")

    def _build_options(self) -> ConversionOptions:
        return ConversionOptions(
            template=self._selected_template,
            add_page_numbers=self.chk_page_num.isChecked(),
            table_style_override=self.combo_table.currentData(),
            first_line_indent_override=None if self.chk_indent.isChecked() else False,
            header_text=self.input_header.text().strip(),
        )

    def _set_status(self, message: str, *, success: bool = True) -> None:
        if success:
            self.result_status_lbl.setStyleSheet(
                "background-color: #ECFDF5; border: 1px solid #A7F3D0; border-radius: 8px; "
                "padding: 9px 11px; font-size: 12px; color: #065F46; font-weight: 500;"
            )
        else:
            self.result_status_lbl.setStyleSheet(
                "background-color: #FEF2F2; border: 1px solid #FECACA; border-radius: 8px; "
                "padding: 9px 11px; font-size: 12px; color: #991B1B; font-weight: 500;"
            )
        self.result_status_lbl.setText(message)

    def _run_conversion(self) -> None:
        options = self._build_options()
        if self.input_stack.currentIndex() == 0:
            self._run_single_conversion(options)
        else:
            self._run_batch_conversion(options)

    def _run_single_conversion(self, options: ConversionOptions) -> None:
        text = self.editor.toPlainText().strip()
        if not text:
            QMessageBox.warning(self, "内容为空", "请先粘贴 AI 输出内容或拖入 .md / .txt 文件。")
            return

        safe_name = "".join(ch for ch in self._current_source_name if ch not in r'\/:*?"<>|').strip() or "AI2Word_文档"
        default_dir = str(self._last_output_dir or Path.home() / "Desktop")
        default_path = str(Path(default_dir) / f"{safe_name}.docx")

        out_file, _ = QFileDialog.getSaveFileName(
            self,
            "保存规范 Word 文档",
            default_path,
            "Word 文档 (*.docx)",
        )
        if not out_file:
            return
        if not out_file.lower().endswith(".docx"):
            out_file += ".docx"

        t0 = time.perf_counter()
        try:
            stats = convert_markdown_text(text, out_file, options=options)
            elapsed = time.perf_counter() - t0
        except Exception as exc:  # noqa: BLE001
            self._set_status(f"转换失败：{exc}", success=False)
            QMessageBox.critical(self, "转换失败", f"导出 Word 时出现错误：\n{exc}")
            return

        out_path = Path(out_file)
        self._last_output_path = out_path
        self._last_output_dir = out_path.parent
        self.btn_open_last.setEnabled(True)
        self.btn_open_dir.setEnabled(True)

        self._set_status(
            f"✅ 导出成功（{elapsed:.2f}s）｜已转换原生可编辑公式 {stats.total_maths} 个、"
            f"表格 {stats.tables} 个、代码块 {stats.code_blocks} 个。\n保存路径：{out_path}",
            success=True,
        )

        if self.chk_auto_open.isChecked():
            self._open_path(out_path)

    def _run_batch_conversion(self, options: ConversionOptions) -> None:
        if not self._batch_files:
            QMessageBox.warning(self, "队列为空", "请先向左侧批量队列添加或拖入 .md / .txt 文件。")
            return

        out_dir = QFileDialog.getExistingDirectory(
            self,
            "选择批量导出 .docx 的目标文件夹",
            str(self._last_output_dir or Path.home() / "Desktop"),
        )
        if not out_dir:
            return

        t0 = time.perf_counter()
        result = convert_files(self._batch_files, output_dir=out_dir, options=options)
        elapsed = time.perf_counter() - t0

        self._last_output_dir = Path(out_dir)
        first_ok = next((item.output for item in result.items if item.success and item.output), None)
        if first_ok:
            self._last_output_path = first_ok
            self.btn_open_last.setEnabled(True)
        self.btn_open_dir.setEnabled(True)

        if result.failed == 0:
            self._set_status(
                f"✅ 批量转换完成（{elapsed:.2f}s）｜成功 {result.succeeded}/{result.total} 份文档，"
                f"累计原生 OMML 公式 {result.total_maths} 个。\n输出目录：{out_dir}",
                success=True,
            )
            if self.chk_auto_open.isChecked():
                self._open_path(Path(out_dir))
        else:
            self._set_status(
                f"批量转换完成：成功 {result.succeeded}，失败 {result.failed}。输出目录：{out_dir}",
                success=False,
            )

    def _open_last_file(self) -> None:
        if self._last_output_path and self._last_output_path.exists():
            self._open_path(self._last_output_path)

    def _open_last_dir(self) -> None:
        if self._last_output_dir and self._last_output_dir.exists():
            self._open_path(self._last_output_dir)

    @staticmethod
    def _open_path(target: Path) -> None:
        if sys.platform.startswith("win"):
            os.startfile(str(target))  # type: ignore[attr-defined]
        else:
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(target)))


def launch_gui() -> int:
    """启动 AI2Word Qt6 桌面应用。"""
    app = QApplication.instance() or QApplication(sys.argv)
    app.setApplicationName("AI2Word 排版助手")
    app.setApplicationVersion(__version__)
    win = AI2WordMainWindow(preload_demo=True)
    win.show()
    return app.exec()
