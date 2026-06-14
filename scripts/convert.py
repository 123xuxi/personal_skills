#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
convert.py — XMind 格式转换统一入口

支持的转换方向：
  xmind → md / markdown
  xmind → png / jpg / svg
  xmind → csv / word / pdf / excel
  xmind → opml
  xmind → textbundle
  md / markdown → xmind
  opml → xmind
  textbundle → xmind

用法：
  python convert.py <input_path> <target_format> [output_path]

示例：
  python convert.py input.xmind md
  python convert.py input.xmind md output.md
  python convert.py input.xmind png
  python convert.py input.xmind png output
  python convert.py input.xmind csv,word,pdf,excel
  python convert.py input.md xmind
  python convert.py input.opml xmind
  python convert.py input.textbundle xmind
"""

import importlib
import os
import subprocess
import sys

# 确保当前目录在 path 中（各转换脚本都在同级目录）
_HERE = os.path.dirname(os.path.abspath(__file__))
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)


# ── 按需安装依赖 ─────────────────────────────────────────────────────────────

# 格式 → 需要的 pip 包（import 名 → pip 包名）
_FORMAT_DEPS: dict = {
    "png":   [("PIL",  "pillow")],
    "jpg":   [("PIL",  "pillow")],
    "word":  [("docx", "python-docx")],
    "pdf":   [("reportlab", "reportlab")],
    "excel": [("openpyxl",  "openpyxl")],
}

def _ensure_deps(formats: list) -> None:
    """检查目标格式所需的库，缺失时自动 pip install。"""
    to_install = []
    for fmt in formats:
        for import_name, pip_name in _FORMAT_DEPS.get(fmt, []):
            if importlib.util.find_spec(import_name) is None:
                to_install.append(pip_name)
    if to_install:
        print(f"[xmind-format-convert] 正在安装依赖：{', '.join(to_install)} ...")
        subprocess.check_call(
            [sys.executable, "-m", "pip", "install"] + to_install
        )
        print("[xmind-format-convert] 依赖安装完成。")


# ── 格式分组 ────────────────────────────────────────────────────────────────

_IMG_FORMATS = {"png", "jpg", "svg"}
_DOC_FORMATS = {"csv", "word", "pdf", "excel"}
_MD_FORMATS  = {"md", "markdown"}

def _ext_to_format(fmt: str) -> str:
    """统一小写，markdown → md。"""
    fmt = fmt.strip().lower().lstrip(".")
    if fmt == "markdown":
        fmt = "md"
    return fmt


# ── 各转换函数 ───────────────────────────────────────────────────────────────

def _xmind_to_md(input_path: str, output_path: str) -> str:
    from xmind2md import convert_xmind_to_markdown
    if not output_path.lower().endswith(".md"):
        output_path = output_path + ".md"
    convert_xmind_to_markdown(input_path, output_path=output_path)
    return output_path


def _xmind_to_img(input_path: str, output_base: str, formats) -> list:
    """返回生成的文件路径列表。"""
    from xmind2img import convert_xmind_to_images
    produced = convert_xmind_to_images(input_path, output_base, formats=tuple(formats))
    return [os.path.abspath(p) for p in produced]


def _xmind_to_doc(input_path: str, output_base: str, formats) -> list:
    from xmind2doc import convert_xmind_to_docs
    produced = convert_xmind_to_docs(input_path, output_base, formats=list(formats))
    return [os.path.abspath(p) for p in produced]


def _xmind_to_opml(input_path: str, output_path: str) -> str:
    from xmind2opml import convert_xmind_to_opml
    if not output_path.lower().endswith(".opml"):
        output_path = output_path + ".opml"
    return convert_xmind_to_opml(input_path, output_path=output_path)


def _xmind_to_textbundle(input_path: str, output_path: str) -> str:
    from xmind2textbundle import convert_xmind_to_textbundle
    if not output_path.lower().endswith(".textbundle"):
        output_path = output_path + ".textbundle"
    return convert_xmind_to_textbundle(input_path, output_path=output_path)


def _md_to_xmind(input_path: str, output_path: str) -> str:
    from md2xmind import convert_markdown_to_xmind
    if not output_path.lower().endswith(".xmind"):
        output_path = output_path + ".xmind"
    return convert_markdown_to_xmind(input_path, output_xmind_path=output_path)


def _opml_to_xmind(input_path: str, output_path: str) -> str:
    from opml2xmind import convert_opml_to_xmind
    if not output_path.lower().endswith(".xmind"):
        output_path = output_path + ".xmind"
    return convert_opml_to_xmind(input_path, output_path=output_path)


def _textbundle_to_xmind(input_path: str, output_path: str) -> str:
    from textbundle2xmind import convert_textbundle_to_xmind
    if not output_path.lower().endswith(".xmind"):
        output_path = output_path + ".xmind"
    return convert_textbundle_to_xmind(input_path, output_path=output_path)


# ── 公共入口 ─────────────────────────────────────────────────────────────────

def convert(input_path: str, target_format: str, output_path: str = None) -> list:
    """
    执行格式转换，返回生成的文件路径列表。

    Parameters
    ----------
    input_path    : 输入文件/目录路径
    target_format : 目标格式，支持逗号分隔多格式（如 "csv,word,pdf"）
    output_path   : 输出路径（可选）；多格式输出时视为 base 路径（不含扩展名）

    Returns
    -------
    生成的文件绝对路径列表
    """
    if not os.path.exists(input_path):
        raise FileNotFoundError(f"输入文件不存在：{input_path}")

    # 解析目标格式（支持逗号分隔）
    formats = [_ext_to_format(f) for f in target_format.split(",")]
    _ensure_deps(formats)

    input_ext = os.path.splitext(input_path)[1].lower().lstrip(".")
    if input_ext == "textbundle" or (os.path.isdir(input_path) and input_path.endswith(".textbundle")):
        input_ext = "textbundle"

    # 默认输出 base（不含扩展名）
    if output_path is None:
        stem = os.path.splitext(os.path.basename(input_path))[0]
        output_base = os.path.join(os.path.dirname(input_path) or ".", stem)
    else:
        output_base = os.path.splitext(output_path)[0] if "." in os.path.basename(output_path) else output_path

    results = []

    # ── XMind 作为输入 ──
    if input_ext == "xmind":
        img_fmts = [f for f in formats if f in _IMG_FORMATS]
        doc_fmts = [f for f in formats if f in _DOC_FORMATS]

        for fmt in formats:
            if fmt in _MD_FORMATS:
                out = output_path if (output_path and len(formats) == 1) else output_base + ".md"
                results.append(os.path.abspath(_xmind_to_md(input_path, out)))
            elif fmt == "opml":
                out = output_path if (output_path and len(formats) == 1) else output_base + ".opml"
                results.append(os.path.abspath(_xmind_to_opml(input_path, out)))
            elif fmt == "textbundle":
                out = output_path if (output_path and len(formats) == 1) else output_base + ".textbundle"
                results.append(os.path.abspath(_xmind_to_textbundle(input_path, out)))

        if img_fmts:
            results.extend(_xmind_to_img(input_path, output_base, img_fmts))
        if doc_fmts:
            results.extend(_xmind_to_doc(input_path, output_base, doc_fmts))

    # ── Markdown 作为输入 ──
    elif input_ext in ("md", "markdown"):
        for fmt in formats:
            if fmt == "xmind":
                out = output_path if (output_path and len(formats) == 1) else output_base + ".xmind"
                results.append(os.path.abspath(_md_to_xmind(input_path, out)))

    # ── OPML 作为输入 ──
    elif input_ext == "opml":
        for fmt in formats:
            if fmt == "xmind":
                out = output_path if (output_path and len(formats) == 1) else output_base + ".xmind"
                results.append(os.path.abspath(_opml_to_xmind(input_path, out)))

    # ── TextBundle 作为输入 ──
    elif input_ext == "textbundle":
        for fmt in formats:
            if fmt == "xmind":
                out = output_path if (output_path and len(formats) == 1) else output_base + ".xmind"
                results.append(os.path.abspath(_textbundle_to_xmind(input_path, out)))

    else:
        raise ValueError(f"不支持的输入格式：.{input_ext}")

    if not results:
        raise ValueError(f"未执行任何转换，请检查输入格式（.{input_ext}）与目标格式（{target_format}）的组合是否支持。")

    return results


# ── CLI（仅供调试，正常由 skill 通过 Python API 调用）──────────────────────

def main():
    if len(sys.argv) < 3:
        print(__doc__)
        sys.exit(1)

    input_path    = sys.argv[1]
    target_format = sys.argv[2]
    output_path   = sys.argv[3] if len(sys.argv) > 3 else None

    try:
        outputs = convert(input_path, target_format, output_path)
    except Exception as e:
        print(f"错误：{e}", file=sys.stderr)
        sys.exit(1)

    for p in outputs:
        print(f"已生成：{p}")


if __name__ == "__main__":
    main()
