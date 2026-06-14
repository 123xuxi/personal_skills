#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
md2xmind: 将 Markdown 大纲转为 XMind Zen/2020 可用的 .xmind（ZIP）。

解析约定（与 xmind2md 输出对齐，便于往返）：
- 工作表/根主题：`# 工作表标题`；若下一行是 `## 根主题` 则二者分离，否则根主题与表同名。
- 主题树：以 `- ` 开头的无序列表，每级缩进 2 个空格（与 xmind2md 的 _indent 一致）。
- 备注：在某主题下，使用相对该列表项多缩进两格的起始 `>` 行（与 xmind2md 的 blockquote 一致）。
- 链接：`[文本](url)` → 写入主题的 href。
- 标签/标记：行尾 `` `标签` `` 与 `<markerId>` 可选解析（与 xmind2md 导出格式对应）。

依赖：标准库（zipfile / json / re / uuid）。

用法：
  python md2xmind.py input.md -o out.xmind
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
import uuid
import zipfile
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Tuple


def _new_id(prefix: str) -> str:
    return f"{prefix}-{uuid.uuid4().hex[:16]}"


@dataclass
class TopicNode:
    title: str = ""
    href: Optional[str] = None
    notes: str = ""
    labels: List[str] = field(default_factory=list)
    markers: List[str] = field(default_factory=list)
    children: List["TopicNode"] = field(default_factory=list)


@dataclass
class SheetModel:
    sheet_title: str
    root: TopicNode


def _md_unescape_light(text: str) -> str:
    if not text:
        return ""
    return (
        text.replace(r"\[", "[")
        .replace(r"\]", "]")
        .replace(r"\(", "(")
        .replace(r"\)", ")")
        .replace(r"\*", "*")
        .replace(r"\_", "_")
        .replace(r"\#", "#")
    )


def _parse_item_body(raw: str) -> Tuple[str, Optional[str], List[str], List[str]]:
    """
    从列表行正文解析 title、链接、labels（反引号）、markers（尖括号）。
    """
    s = raw.strip()
    labels: List[str] = []
    markers: List[str] = []

    while True:
        m_lab = re.search(r"`([^`]+)`\s*$", s)
        m_mk = re.search(r"<([^>]+)>\s*$", s)
        if m_lab:
            labels.insert(0, _md_unescape_light(m_lab.group(1).strip()))
            s = s[: m_lab.start()].rstrip()
            continue
        if m_mk:
            markers.insert(0, _md_unescape_light(m_mk.group(1).strip()))
            s = s[: m_mk.start()].rstrip()
            continue
        break

    href: Optional[str] = None
    title = s
    m_link = re.match(r"^\[(.+?)\]\((.+)\)$", s)
    if m_link:
        title = _md_unescape_light(m_link.group(1).strip())
        href = m_link.group(2).strip().replace(r"\)", ")")
    else:
        title = _md_unescape_light(s)

    return title, href, labels, markers


_BULLET_RE = re.compile(r"^(\s*)-\s+(.*)$")
_NOTE_RE = re.compile(r"^(\s*)>\s?(.*)$")
_HEAD1_RE = re.compile(r"^#\s+(.+?)\s*$")
_HEAD2_RE = re.compile(r"^##\s+(.+?)\s*$")
_HEADN_RE = re.compile(r"^(#{2,})\s+(.+?)\s*$")  # ## and deeper headings


def _depth_from_spaces(spaces: str) -> int:
    if "\t" in spaces:
        spaces = spaces.replace("\t", "  ")
    return len(spaces) // 2


def parse_markdown_outline(md_text: str) -> List[SheetModel]:
    """将 Markdown 解析为一个或多个工作表（当前仅支持单表；预留列表）。"""
    lines = md_text.splitlines()
    idx = 0
    sheets: List[SheetModel] = []

    def skip_blank() -> None:
        nonlocal idx
        while idx < len(lines) and lines[idx].strip() == "":
            idx += 1

    skip_blank()
    if idx >= len(lines):
        raise ValueError("Markdown 为空")

    m1 = _HEAD1_RE.match(lines[idx])
    if not m1:
        raise ValueError("应以一级标题 # 工作表/根主题 开头")
    sheet_title = m1.group(1).strip()
    idx += 1
    skip_blank()

    # Detect whether this file uses heading-based hierarchy (XMind software export)
    # or bullet-list hierarchy (our own export). We peek ahead to decide.
    # If a ## heading appears before any "- " bullet, we are in heading mode.
    _heading_mode = False
    for _peek_line in lines[idx:]:
        stripped = _peek_line.strip()
        if not stripped:
            continue
        if _HEADN_RE.match(_peek_line):
            _heading_mode = True
            break
        if _BULLET_RE.match(_peek_line):
            break

    root_title = sheet_title
    if idx < len(lines) and _HEAD2_RE.match(lines[idx]):
        root_title = _HEAD2_RE.match(lines[idx]).group(1).strip()
        idx += 1
        # In heading mode, ## is the root — don't consume it as root unless
        # there really is no bullet content following.

    root = TopicNode(title=root_title or "Root")
    skip_blank()

    note_target: Optional[TopicNode] = root

    # stack entries: (depth, node)
    # For bullet mode: depth = indent level (0, 1, 2, …)
    # For heading mode: ## → depth 0, ### → depth 1, #### → depth 2, etc.
    #   bullets inside headings get depth = (heading_depth + 1 + bullet_indent)
    stack: List[Tuple[int, TopicNode]] = [(-1, root)]

    # Track current heading depth so bullets inside headings nest correctly
    _current_heading_depth: int = -1  # -1 = no heading seen yet

    while idx < len(lines):
        line = lines[idx]
        if line.strip() == "":
            idx += 1
            continue

        m_note = _NOTE_RE.match(line)
        if m_note:
            indent, body = m_note.group(1), m_note.group(2)
            block: List[str] = [body.rstrip()]
            idx += 1
            while idx < len(lines):
                n2 = _NOTE_RE.match(lines[idx])
                if n2 and n2.group(1) == indent:
                    block.append(n2.group(2).rstrip())
                    idx += 1
                    continue
                if lines[idx].strip() == "":
                    idx += 1
                    continue
                break
            text = "\n".join(block).strip()
            if text and note_target is not None:
                prev = (note_target.notes or "").strip()
                note_target.notes = (prev + "\n" + text).strip() if prev else text
            continue

        # ── Heading-based hierarchy (XMind software export style) ──────────
        if _heading_mode:
            m_hn = _HEADN_RE.match(line)
            if m_hn:
                hashes = m_hn.group(1)   # e.g. "##" or "###"
                h_level = len(hashes)    # 2, 3, 4, …
                # Map ## → depth 0, ### → depth 1, etc.
                depth = h_level - 2
                title, href, labels, markers = _parse_item_body(m_hn.group(2))
                while len(stack) > 1 and stack[-1][0] >= depth:
                    stack.pop()
                parent = stack[-1][1]
                node = TopicNode(title=title, href=href, labels=labels, markers=markers)
                parent.children.append(node)
                stack.append((depth, node))
                note_target = node
                _current_heading_depth = depth
                idx += 1
                continue

        # ── Bullet list items ───────────────────────────────────────────────
        m_b = _BULLET_RE.match(line)
        if m_b:
            bullet_indent = _depth_from_spaces(m_b.group(1))
            if _heading_mode:
                # Bullets are children of the current heading node.
                # Offset so that indent=0 bullets sit one level below the heading.
                depth = _current_heading_depth + 1 + bullet_indent
            else:
                depth = bullet_indent
            title, href, labels, markers = _parse_item_body(m_b.group(2))
            while len(stack) > 1 and stack[-1][0] >= depth:
                stack.pop()
            parent = stack[-1][1]
            node = TopicNode(
                title=title,
                href=href,
                labels=labels,
                markers=markers,
            )
            parent.children.append(node)
            stack.append((depth, node))
            note_target = node
            idx += 1
            continue

        idx += 1

    sheets.append(SheetModel(sheet_title=sheet_title or "Sheet 1", root=root))
    return sheets


def _topic_to_json(node: TopicNode) -> Dict[str, Any]:
    tid = _new_id("topic")
    out: Dict[str, Any] = {"id": tid, "title": node.title or ""}
    if node.href:
        out["href"] = node.href
        out["hyperlink"] = node.href
    if node.notes.strip():
        out["notes"] = {"plain": {"content": node.notes.strip()}}
    if node.labels:
        out["labels"] = {"labels": node.labels}
    if node.markers:
        out["markers"] = [{"markerId": m} for m in node.markers]
    if node.children:
        out["children"] = {"attached": [_topic_to_json(c) for c in node.children]}
    return out


def _sheet_to_json(sheet: SheetModel) -> Dict[str, Any]:
    sid = _new_id("sheet")
    root_json = _topic_to_json(sheet.root)
    root_json["structureClass"] = "org.xmind.ui.logic.right"
    return {
        "id": sid,
        "title": sheet.sheet_title or "Sheet 1",
        "rootTopic": root_json,
    }


def _escape_xml(text: str) -> str:
    return (
        (text or "")
        .replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
        .replace('"', "&quot;")
        .replace("'", "&apos;")
    )


def _build_content_xml(sheet: SheetModel) -> str:
    """生成与 Zen 包共存的 content.xml（XMind 8 命名空间），提高兼容性。"""

    def topic_xml(node: TopicNode, tid: str) -> str:
        href_attr = ""
        if node.href:
            href_attr = f' xlink:href="{_escape_xml(node.href)}"'
        notes_xml = ""
        if node.notes.strip():
            notes_xml = (
                "<notes><plain>"
                f"{_escape_xml(node.notes.strip())}"
                "</plain></notes>"
            )
        labels_xml = ""
        if node.labels:
            parts = "".join(f"<label>{_escape_xml(lb)}</label>" for lb in node.labels)
            labels_xml = f"<labels>{parts}</labels>"
        markers_xml = ""
        if node.markers:
            parts = "".join(
                f'<marker marker-id="{_escape_xml(m)}"/>' for m in node.markers
            )
            markers_xml = f"<markers>{parts}</markers>"
        ch_xml = ""
        if node.children:
            inner = "".join(
                topic_xml(c, _new_id("xtopic")) for c in node.children
            )
            ch_xml = f'<children><topics type="attached">{inner}</topics></children>'
        return (
            f'<topic id="{tid}" timestamp="{uuid.uuid4().hex[:12]}"{href_attr}>'
            f"<title>{_escape_xml(node.title or '')}</title>"
            f"{notes_xml}{labels_xml}{markers_xml}{ch_xml}"
            f"</topic>"
        )

    root_id = _new_id("xtopic")
    # Build root topic XML then inject structure-class for logic diagram
    body = topic_xml(sheet.root, root_id)
    body = body.replace(
        f'<topic id="{root_id}"',
        f'<topic id="{root_id}" structure-class="org.xmind.ui.logic.right"',
        1,
    )
    sheet_id = _new_id("xsheet")
    return "\n".join(
        [
            '<?xml version="1.0" encoding="UTF-8" standalone="no"?>',
            '<xmap-content xmlns="urn:xmind:xmap:xmlns:content:2.0" '
            'xmlns:xlink="http://www.w3.org/1999/xlink" '
            'xmlns:fo="http://www.w3.org/1999/XSL/Format" version="2.0">',
            f'<sheet id="{sheet_id}" theme="6i8maplmnbga3jpgttih4ra8c7">',
            body,
            f"<title>{_escape_xml(sheet.sheet_title or '')}</title>",
            "</sheet>",
            "</xmap-content>",
        ]
    )


def _metadata_json() -> Dict[str, Any]:
    return {
        "dataStructureVersion": "2",
        "layoutEngineVersion": "3",
        "creator": {"name": "md2xmind", "version": "1.0"},
    }


def _manifest_json() -> Dict[str, Any]:
    return {
        "file-entries": {
            "content.json": {},
            "content.xml": {},
            "metadata.json": {},
            "Thumbnails/thumbnail.png": {},
        }
    }


_TINY_PNG = bytes(
    [
        0x89,
        0x50,
        0x4E,
        0x47,
        0x0D,
        0x0A,
        0x1A,
        0x0A,
        0x00,
        0x00,
        0x00,
        0x0D,
        0x49,
        0x48,
        0x44,
        0x52,
        0x00,
        0x00,
        0x00,
        0x01,
        0x00,
        0x00,
        0x00,
        0x01,
        0x08,
        0x02,
        0x00,
        0x00,
        0x00,
        0x90,
        0x77,
        0x53,
        0xDE,
        0x00,
        0x00,
        0x00,
        0x0C,
        0x49,
        0x44,
        0x41,
        0x54,
        0x78,
        0x9C,
        0x63,
        0xF8,
        0x0F,
        0x00,
        0x00,
        0x01,
        0x01,
        0x00,
        0x05,
        0x18,
        0xD4,
        0x63,
        0x00,
        0x00,
        0x00,
        0x00,
        0x49,
        0x45,
        0x4E,
        0x44,
        0xAE,
        0x42,
        0x60,
        0x82,
    ]
)


def convert_markdown_to_xmind(
    input_md_path: str,
    output_xmind_path: Optional[str] = None,
    *,
    encoding: str = "utf-8",
) -> str:
    """
    读取 Markdown 文件并写入 .xmind；返回输出路径字符串。
    若未指定 output_xmind_path，默认与输入同目录、同名 .xmind。
    """
    if not os.path.isfile(input_md_path):
        raise FileNotFoundError(f"未找到 Markdown 文件: {input_md_path}")

    out_path = output_xmind_path or (
        os.path.splitext(input_md_path)[0] + ".xmind"
    )

    with open(input_md_path, "r", encoding=encoding) as f:
        md_text = f.read()

    sheets = parse_markdown_outline(md_text)
    payload: List[Dict[str, Any]] = [_sheet_to_json(s) for s in sheets]

    os.makedirs(os.path.dirname(out_path) or ".", exist_ok=True)
    with zipfile.ZipFile(out_path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr(
            "content.json",
            json.dumps(payload, ensure_ascii=False, indent=2),
        )
        zf.writestr("content.xml", _build_content_xml(sheets[0]))
        zf.writestr(
            "metadata.json",
            json.dumps(_metadata_json(), ensure_ascii=False, indent=2),
        )
        zf.writestr(
            "manifest.json",
            json.dumps(_manifest_json(), ensure_ascii=False, indent=2),
        )
        zf.writestr("Thumbnails/thumbnail.png", _TINY_PNG)

    return out_path


# def main(argv: Optional[List[str]] = None) -> int:
#     parser = argparse.ArgumentParser(description="将 Markdown 大纲转为 .xmind")
#     parser.add_argument("input", help="输入 .md 路径")
#     parser.add_argument(
#         "-o",
#         "--output",
#         default=None,
#         help="输出 .xmind 路径（默认同名 .xmind）",
#     )
#     parser.add_argument(
#         "--encoding",
#         default="utf-8",
#         help="读取 Markdown 的文件编码（默认 utf-8）",
#     )
#     args = parser.parse_args(argv)

#     try:
#         out = convert_markdown_to_xmind(
#             args.input,
#             args.output,
#             encoding=args.encoding,
#         )
#     except Exception as e:
#         print(f"错误: {e}", file=sys.stderr)
#         return 1
#     print(f"已写入: {out}")
#     return 0


# if __name__ == "__main__":
#     raise SystemExit(main())
