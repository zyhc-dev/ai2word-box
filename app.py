"""AI2Word 本地离线论文/公文公式排版器统一启动入口。

- 双击或无参数运行：启动 PySide6 浅色商务桌面端界面
- 传入 `--cli ...`：转发至命令行批量转换接口
"""

from __future__ import annotations

import sys


def main() -> int:
    if len(sys.argv) > 1 and sys.argv[1] == "--cli":
        from ai2word_box.cli import main as cli_main

        return cli_main(sys.argv[2:])

    from gui.main_window import launch_gui

    return launch_gui()


if __name__ == "__main__":
    raise SystemExit(main())
