---
name: xmind-format-convert
description: >
  XMind 格式转换器：支持将 XMind 思维导图（.xmind）转换为 Markdown、PNG、JPG、SVG、Word（.docx）、Excel（.xlsx）、PDF、CSV、OPML、TextBundle 等格式；
  也支持将 Markdown、OPML、TextBundle 转换为 XMind 格式。
  当用户提到 XMind 文件转换、思维导图导出、xmind 转图片/文档/大纲、md/opml/textbundle 转 xmind，或上传/提供了 .xmind / .md / .opml / .textbundle 文件并想要转换时，必须触发此技能。
  即使用户只说"帮我转一下"、"导出成 PDF"、"生成思维导图"等模糊指令，只要上下文涉及 XMind 相关格式，也应触发。
---

# XMind 格式转换器

将 XMind 思维导图与多种格式互相转换。所有转换通过 `scripts/convert.py` 这一统一入口完成，**不要直接调用其他脚本，也不要展示命令行给用户**。

## 支持的转换方向

| 输入格式 | 输出格式 |
|---------|---------|
| `.xmind` | `md`、`png`、`jpg`、`svg`、`csv`、`word`、`pdf`、`excel`、`opml`、`textbundle` |
| `.md` | `xmind` |
| `.opml` | `xmind` |
| `.textbundle` | `xmind` |

## 工作流程

### 第一步：确认输入与目标格式

1. 从用户消息中获取**输入文件路径**
2. 确认**目标格式**（用户指定，或根据上下文合理推断）
3. 确认**输出路径**：用户指定则使用，否则默认与输入文件同目录、同名、改扩展名

### 第二步：通过 Python 调用 convert.py 执行转换

使用以下方式在 Python 中调用，不要把命令行暴露给用户：

```python
import sys
sys.path.insert(0, r'<skill 目录>/scripts')
from convert import convert

outputs = convert(
    input_path=r'<输入文件路径>',
    target_format='<目标格式>',   # 见下表，多格式用逗号分隔
    output_path=r'<输出路径>',    # 可选，None 则自动生成
)
# outputs 是生成文件的绝对路径列表
```

#### target_format 取值说明

| 目标格式 | target_format 值 | 备注 |
|---------|-----------------|------|
| Markdown | `"md"` | |
| PNG 图片 | `"png"` | 需要 pillow |
| JPG 图片 | `"jpg"` | 需要 pillow |
| SVG 矢量图 | `"svg"` | 无额外依赖 |
| CSV 表格 | `"csv"` | |
| Word 文档 | `"word"` | 需要 python-docx |
| PDF 文档 | `"pdf"` | 需要 reportlab |
| Excel 表格 | `"excel"` | 需要 openpyxl |
| OPML 大纲 | `"opml"` | |
| TextBundle | `"textbundle"` | |
| XMind | `"xmind"` | 仅 md/opml/textbundle 输入时有效 |

多格式示例：`target_format="csv,word,pdf"` 会同时生成三个文件。

### 第三步：向用户反馈结果

- 告知输出文件的**完整路径**，语气自然，不展示任何命令行内容
- 若是 Markdown 输出，展示前 20~30 行内容预览
- 若转换失败，清晰说明原因（文件不存在、缺少依赖库等），并给出解决建议

## 错误处理

| 错误场景 | 处理方式 |
|---------|---------|
| 输入文件不存在 | 请用户确认路径，不要猜测 |
| 格式组合不支持 | 说明支持的输入→输出方向 |
| 缺少 Python 依赖 | 提示用户运行 `pip install pillow` / `python-docx` / `reportlab` / `openpyxl` |
| 编码问题 | 默认 UTF-8；乱码时提示检查文件编码 |

## 路径注意事项

- Windows 路径在 Python 字符串中使用原始字符串 `r"D:\path\to\file.xmind"` 避免转义问题
- 输出路径若用户未指定，`convert()` 会自动生成与输入同目录的文件，无需手动拼接
