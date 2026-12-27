"""自动化截取 AI2Word Qt6 主界面高清实景图。"""

from __future__ import annotations

import os
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT))

# 允许在无显示器/自动化环境下平稳渲染
os.environ.setdefault("QT_ENABLE_HIGHDPI_SCALING", "1")

from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QApplication

from gui.main_window import AI2WordMainWindow


def main() -> int:
    out_path = REPO_ROOT / "docs" / "assets" / "gui_main_preview.png"
    out_path.parent.mkdir(parents=True, exist_ok=True)

    app = QApplication(sys.argv)
    win = AI2WordMainWindow(preload_demo=True)
    win.resize(1280, 820)
    # 展示真实导出成功后的完整高信息密度状态
    win.input_header.setText("2026年高校学术论文 · AI2Word 本地离线排版")
    win.btn_open_last.setEnabled(True)
    win.btn_open_dir.setEnabled(True)
    win._set_status(
        "导出成功（0.18s）｜已转换 Word 原生可编辑 OMML 公式 10 个、规范三线表 1 个、代码块 1 个。\n"
        "保存路径：C:\\Users\\Desktop\\基于注意力机制的轻量级时序预测模型研究.docx",
        success=True,
    )
    win.show()

    def _capture() -> None:
        app.processEvents()
        pixmap = win.grab()
        ok = pixmap.save(str(out_path), "PNG")
        print(f"Captured GUI preview: {out_path} (ok={ok}, size={pixmap.width()}x{pixmap.height()})")
        win.close()
        app.quit()

    QTimer.singleShot(500, _capture)
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
