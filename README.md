# AI2Word 本地离线论文/公文公式排版器

100% 本地离线运行的 Markdown + LaTeX 转规范 Word (`.docx`) 桌面工具与 Python 库。  
精准解决 DeepSeek / ChatGPT / Gemini / Kimi 回复复制到 Word 时出现的 **数学公式变 `$...$` 乱码、Markdown 符号残留、表格塌陷** 痛点。

![AI2Word 封面](docs/assets/cover_16x9.png)

## 界面实景

![AI2Word 主界面](docs/assets/gui_main_preview.png)

## 获取方式（100% 永久免费）

- **轻效工具箱官网（持续更新 · 含全部 3 款软件 + 15 份学习与 2027 春招简历模板）**：https://zyhc-dev.github.io/
- **开发者 / 有 Python 环境（MIT 开源免费）**：直接克隆本仓库（`https://github.com/zyhc-dev/ai2word-box`）按下方命令运行源码即可，代码完全透明可审计。
- **不想折腾 Python 环境的同学 / 职场办公用户（Windows 10/11 免安装绿色图形界面版 · 免费自取）**：已用 PyInstaller 封装为单文件 `.exe`（双击即用，内含 30 秒图文上手说明 + 示例带公式学术论文 `.md`，100% 永久免费、离线不限次数、绝不上传论文或公文隐私），直接前往网盘合集免费自取（《轻效工具箱-离线效率神器合集》，推荐手机转存不限速）：
  👉 https://pan.quark.cn/s/e5e5b96fdfb4

## 核心亮点

- **原生可编辑 OMML 公式**：纯 Python 零外部依赖（无需 Pandoc、无需联网），将行内 `$...$` / `\(...\)` 与块级 `$$...$$` / `\[...\]` 转为 Word 原生 `<m:oMath>` / `<m:oMathPara>` 对象，双击即可继续编辑。
- **3 套国内高频预设模板**：
  1. **高校学术论文**：黑体标题 + 宋体小四正文 + 1.5 倍行距 + 首行缩进 2 字符 + 规范学术三线表；
  2. **机关标准公文**：仿宋三号 + 固定 28 磅行距 + 规范公文标题层级 + 公文框线表；
  3. **现代商务汇报**：微软雅黑 + 深海蓝灰配色 + 商务斑马纹表格。
- **单篇粘贴 + 批量拖拽**：支持直接粘贴文本，也支持一次拖入多个 `.md` / `.txt` 文件或整个文件夹一键批量导出 `.docx`。
- **隐私安全**：100% 本地离线运算，论文初稿与公文材料绝不离开本机。

## 命令行（CLI）使用

```bash
# 查看内置样式模板
python -m ai2word_box --list-templates

# 单文件转高校学术论文（默认三线表 + 原生 OMML 公式）
python -m ai2word_box examples/sample_paper.md -t academic -o output.docx

# 批量转换整个文件夹为现代商务汇报风格
python -m ai2word_box ./markdown_notes -t business --out-dir ./word_output
```

## 启动桌面端界面

```bash
python app.py
```

## 运行测试

```bash
pytest -v
```

## 开源协议

MIT License
