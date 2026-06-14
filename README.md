# xmind-format-convert

XMind 思维导图格式转换 skill，支持 XMind 与 Markdown、图片、文档、大纲等多种格式的互相转换。

## 支持的转换方向

| 输入格式 | 可转换为 |
|---------|---------|
| `.xmind` | Markdown、PNG、JPG、SVG、CSV、Word (.docx)、PDF、Excel (.xlsx)、OPML、TextBundle |
| `.md` | XMind |
| `.opml` | XMind |
| `.textbundle` | XMind |

## 安装到 Claude Code

将本目录（`xmind-format-convert`）放入你的 Claude Code skills 目录，例如：

```
~/.claude/skills/xmind-format-convert/
```

或者按照你的项目 skills 目录约定存放即可。

## 安装依赖

部分格式的转换需要第三方 Python 库。**`convert.py` 会在首次调用时自动检测并安装所需的包**，无需手动操作。

| 格式 | 所需库 | pip 包名 |
|------|--------|---------|
| PNG / JPG | Pillow | `pillow` |
| Word (.docx) | python-docx | `python-docx` |
| PDF | ReportLab | `reportlab` |
| Excel (.xlsx) | openpyxl | `openpyxl` |
| Markdown、SVG、CSV、OPML、TextBundle、XMind | — | 无需额外依赖 |

> 若自动安装失败（如无网络或权限不足），可手动运行：
> ```bash
> pip install pillow python-docx reportlab openpyxl
> ```

## 使用方法

直接用自然语言告诉 Claude 你想做什么转换，例如：

- "把这个 XMind 文件转成 Markdown"
- "把 `项目计划.xmind` 导出为 PNG 图片"
- "把思维导图转成 Word 文档"
- "把 `outline.md` 转成 XMind 格式"
- "把 XMind 同时导出为 CSV 和 PDF"

Claude 会自动调用 `scripts/convert.py` 完成转换，并告知输出文件路径。无需手动执行命令行。

## 文件结构

```
xmind-format-convert/
├── SKILL.md              # Skill 定义（Claude Code 读取）
├── README.md             # 本文件
└── scripts/
    ├── convert.py        # 统一转换入口（所有转换都通过这里）
    ├── xmind2md.py       # XMind → Markdown
    ├── xmind2img.py      # XMind → PNG / JPG / SVG
    ├── xmind2doc.py      # XMind → CSV / Word / PDF / Excel
    ├── xmind2opml.py     # XMind → OPML
    ├── xmind2textbundle.py  # XMind → TextBundle
    ├── md2xmind.py       # Markdown → XMind
    ├── opml2xmind.py     # OPML → XMind
    └── textbundle2xmind.py  # TextBundle → XMind
```

## 转换说明

### XMind → Markdown

按思维导图层级生成 Markdown 标题或无序列表，支持超链接、注释、标签、标记等元素的转换。

### XMind → 图片（PNG / JPG / SVG）

- **SVG**：纯 Python 实现，无额外依赖，支持超链接点击，适合矢量场景
- **PNG / JPG**：使用 Pillow 渲染，支持高分辨率（2× 缩放），自动适配中文字体

### XMind → 文档（CSV / Word / PDF / Excel）

- **CSV**：平铺表格，按层级分列（Level 0、Level 1……）
- **Word**：多级标题 + 缩进列表，使用宋体字体，保留层级结构
- **PDF**：缩进文本大纲，自动注册系统中文字体
- **Excel**：按层级分列，同级单元格自动垂直合并，带颜色区分

### XMind → OPML / TextBundle

标准格式导出，可导入其他大纲工具或 Markdown 编辑器。

### Markdown / OPML / TextBundle → XMind

解析层级结构，生成兼容 XMind Zen 和 XMind 8 的 `.xmind` 文件。

## 注意事项

- 多 Sheet 文件：图片和文档格式会转换所有 Sheet；Markdown、OPML 等仅转换第一个 Sheet
- 输出文件默认保存在与输入文件相同的目录下，文件名相同、扩展名改变
- Windows 路径含中文或空格时，建议将文件路径用引号告知 Claude
- 图片输出中文字体优先查找系统已安装的微软雅黑、黑体等，字体缺失时退用系统默认字体
