"""PyInstaller 单文件打包、4秒存活冒烟测试与发货 ZIP 组装脚本。"""

from __future__ import annotations

import shutil
import subprocess
import sys
import tempfile
import time
import zipfile
from pathlib import Path

from lxml import etree

REPO_ROOT = Path(__file__).resolve().parent.parent
VENV_PY = REPO_ROOT / ".venv" / "Scripts" / "python.exe"
VENV_PYINSTALLER = REPO_ROOT / ".venv" / "Scripts" / "pyinstaller.exe"

EXE_NAME = "AI2Word_排版助手"
DIST_EXE = REPO_ROOT / "dist" / f"{EXE_NAME}.exe"
RELEASE_ZIP = REPO_ROOT / "release_output" / "AI2Word_排版助手_v1.0_Win64.zip"

M_NS = "http://schemas.openxmlformats.org/officeDocument/2006/math"


def build_exe() -> None:
    print("[1/4] 正在使用 PyInstaller 打包单文件绿色版 .exe ...")
    cmd = [
        str(VENV_PYINSTALLER),
        "--noconfirm",
        "--clean",
        "--onefile",
        "--windowed",
        "--name",
        EXE_NAME,
        "--collect-data",
        "docx",
        "--collect-data",
        "latex2mathml",
        "--exclude-module",
        "pytest",
        "--exclude-module",
        "tkinter",
        "--exclude-module",
        "unittest",
        str(REPO_ROOT / "app.py"),
    ]
    subprocess.run(cmd, cwd=str(REPO_ROOT), check=True)
    if not DIST_EXE.exists():
        raise FileNotFoundError(f"未找到打包产物：{DIST_EXE}")
    size_mb = DIST_EXE.stat().st_size / (1024 * 1024)
    print(f"[OK] 打包完成：{DIST_EXE} ({size_mb:.2f} MB)")


def smoke_test_cli() -> None:
    print("[2/4] 正在对打包后的 .exe 执行离线转换冒烟测试（验证原生 OMML）...")
    with tempfile.TemporaryDirectory() as tmp:
        out_docx = Path(tmp) / "smoke_test.docx"
        sample_md = REPO_ROOT / "examples" / "sample_paper.md"
        res = subprocess.run(
            [str(DIST_EXE), "--cli", str(sample_md), "-t", "academic", "-o", str(out_docx)],
            cwd=str(REPO_ROOT),
            timeout=30,
            check=False,
        )
        if res.returncode != 0:
            raise RuntimeError(f".exe --cli 转换失败，退出码：{res.returncode}")
        if not out_docx.exists() or out_docx.stat().st_size < 5000:
            raise RuntimeError("冒烟测试未生成有效 .docx 文件")
        with zipfile.ZipFile(out_docx, "r") as zf:
            xml = etree.fromstring(zf.read("word/document.xml"))
        omaths = xml.xpath(".//m:oMath", namespaces={"m": M_NS})
        if len(omaths) < 10:
            raise RuntimeError(f"冒烟测试 .docx 中 <m:oMath> 数量异常：{len(omaths)}")
        print(f"[OK] .exe 离线转换校验通过：生成有效 .docx，含 {len(omaths)} 个原生 <m:oMath> 公式节点")


def smoke_test_gui_4s() -> None:
    print("[3/4] 正在对打包后的 .exe 执行 GUI 启动 4 秒存活冒烟测试 ...")
    proc = subprocess.Popen([str(DIST_EXE)], cwd=str(REPO_ROOT))
    try:
        time.sleep(4.2)
        rc = proc.poll()
        if rc is not None:
            raise RuntimeError(f"GUI 进程在 4 秒内提前退出，返回码：{rc}")
        print(f"[OK] GUI 进程存活超过 4 秒 (PID={proc.pid})")
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            proc.kill()


def assemble_release_zip() -> None:
    print("[4/4] 正在组装发货压缩包 ...")
    RELEASE_ZIP.parent.mkdir(parents=True, exist_ok=True)
    if RELEASE_ZIP.exists():
        RELEASE_ZIP.unlink()

    readme_src = REPO_ROOT / "docs" / "30秒快速使用说明书.txt"
    sample_src = REPO_ROOT / "examples" / "sample_paper.md"

    with zipfile.ZipFile(RELEASE_ZIP, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=6) as zf:
        zf.write(DIST_EXE, arcname="AI2Word_排版助手.exe")
        zf.write(readme_src, arcname="30秒快速使用说明书.txt")
        zf.write(sample_src, arcname="示例_带公式学术论文.md")

    zip_mb = RELEASE_ZIP.stat().st_size / (1024 * 1024)
    print(f"[OK] 发货压缩包已生成：{RELEASE_ZIP} ({zip_mb:.2f} MB)")


def main() -> int:
    build_exe()
    smoke_test_cli()
    smoke_test_gui_4s()
    assemble_release_zip()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
