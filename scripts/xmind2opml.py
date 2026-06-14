#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
xmind2opml: Convert an .xmind mind map into OPML format.

Uses Python standard library only (xml.etree.ElementTree + zipfile + json).
Supports XMind 2020/Zen (content.json) and XMind 8 (content.xml).

CLI usage:
    python xmind2opml.py input.xmind -o output.opml [--max-depth N]
    python xmind2opml.py input.xmind -o output.opml [--no-notes] [--no-labels] [--no-markers]
"""
import zipfile
import json
import xml.etree.ElementTree as ET
from xml.dom import minidom
from typing import List, Optional, Dict, Any
import os
import sys
import argparse

# ── reuse parsing helpers from xmind2md ────────────────────────────────────
from xmind2md import (
    _norm_ws,
    _json_get_note, _json_get_labels, _json_get_markers, _json_children,
    _parse_content_json,
    _strip_ns, _find_child, _find_children, _xml_text,
    _xml_get_topic_title, _xml_get_topic_hyperlink,
    _xml_get_topic_labels, _xml_get_topic_notes, _xml_get_topic_markers,
    _xml_topic_children,
    _parse_content_xml,
    Opts,
)


# ── OPML outline builder ────────────────────────────────────────────────────

def _build_outline_attrs(title: str,
                         note: str = "",
                         hyperlink: Optional[str] = None,
                         labels: Optional[List[str]] = None,
                         markers: Optional[List[str]] = None) -> Dict[str, str]:
    """Build attribute dict for an <outline> element."""
    text = title if title else "(untitled)"
    attrs: Dict[str, str] = {"text": text}
    if hyperlink:
        attrs["url"] = hyperlink
    if note:
        attrs["_note"] = note          # non-standard but widely tolerated
    if labels:
        attrs["_labels"] = ", ".join(labels)
    if markers:
        attrs["_markers"] = ", ".join(markers)
    return attrs


# ── JSON (XMind 2020/Zen) walk ──────────────────────────────────────────────

def _walk_json_topic_opml(parent_el,
                          topic: Dict[str, Any],
                          depth: int,
                          opts: Opts) -> None:
    if opts.max_depth is not None and depth > opts.max_depth:
        return
    title = topic.get("title") or ""
    hyperlink = topic.get("hyperlink") or topic.get("href") or None
    note = _json_get_note(topic) if opts.notes else ""
    labels = _json_get_labels(topic) if opts.labels else None
    markers = _json_get_markers(topic) if opts.markers else None

    attrs = _build_outline_attrs(title, note, hyperlink, labels, markers)
    outline = ET.SubElement(parent_el, "outline", **attrs)

    for child in _json_children(topic):
        _walk_json_topic_opml(outline, child, depth + 1, opts)


# ── XML (XMind 8) walk ─────────────────────────────────────────────────────

def _walk_xml_topic_opml(parent_el,
                         topic_el,
                         depth: int,
                         opts: Opts) -> None:
    if opts.max_depth is not None and depth > opts.max_depth:
        return
    title = _xml_get_topic_title(topic_el)
    hyperlink = _xml_get_topic_hyperlink(topic_el)
    note = _xml_get_topic_notes(topic_el) if opts.notes else ""
    labels = _xml_get_topic_labels(topic_el) if opts.labels else None
    markers = _xml_get_topic_markers(topic_el) if opts.markers else None

    attrs = _build_outline_attrs(title, note, hyperlink, labels, markers)
    outline = ET.SubElement(parent_el, "outline", **attrs)

    for child in _xml_topic_children(topic_el):
        _walk_xml_topic_opml(outline, child, depth + 1, opts)


# ── Pretty-print helper ────────────────────────────────────────────────────

def _prettify(elem: ET.Element) -> str:
    """Return indented XML string with UTF-8 declaration and tab indentation."""
    raw = ET.tostring(elem, encoding="unicode")
    parsed = minidom.parseString(raw)
    # encoding="UTF-8" makes toprettyxml add the encoding attribute and return bytes
    result = parsed.toprettyxml(indent="\t", encoding="UTF-8").decode("utf-8")
    # minidom inserts blank lines between elements; remove them
    lines = [ln for ln in result.splitlines() if ln.strip()]
    return "\n".join(lines) + "\n"


# ── Main converter ─────────────────────────────────────────────────────────

def convert_xmind_to_opml(input_path: str,
                           output_path: Optional[str] = None,
                           title: Optional[str] = None,
                           notes: bool = True,
                           labels: bool = True,
                           markers: bool = True,
                           max_depth: Optional[int] = None) -> str:
    """
    Convert a .xmind file to OPML; returns the OPML XML string.
    If output_path is provided, also saves to that file (UTF-8).
    """
    if not os.path.exists(input_path):
        raise FileNotFoundError(f"Input file not found: {input_path}")

    opts = Opts(notes=notes, labels=labels, markers=markers, max_depth=max_depth)

    # Build OPML document root
    opml_el = ET.Element("opml", version="2.0")
    head_el = ET.SubElement(opml_el, "head")
    doc_title = title or os.path.splitext(os.path.basename(input_path))[0]
    ET.SubElement(head_el, "title").text = doc_title
    body_el = ET.SubElement(opml_el, "body")

    with zipfile.ZipFile(input_path, "r") as zf:
        names = set(zf.namelist())
        is_json = "content.json" in names
        is_xml = "content.xml" in names

        if is_json:
            sheets = _parse_content_json(zf)
            for i, sheet in enumerate(sheets, 1):
                stitle = sheet.get("title") or f"Sheet {i}"
                root = sheet.get("rootTopic") or {}
                rtitle = root.get("title") or "Root"

                # Only one sheet → use root topic directly as top-level outline
                if len(sheets) == 1 and stitle == rtitle:
                    sheet_el = ET.SubElement(body_el, "outline", text=rtitle)
                else:
                    sheet_el = ET.SubElement(body_el, "outline", text=stitle)
                    if stitle != rtitle:
                        sheet_el = ET.SubElement(sheet_el, "outline", text=rtitle)

                if opts.notes:
                    note = _json_get_note(root)
                    if note:
                        sheet_el.set("_note", note)

                for child in _json_children(root):
                    _walk_json_topic_opml(sheet_el, child, 1, opts)

        elif is_xml:
            sheets = _parse_content_xml(zf)
            for i, sheet in enumerate(sheets, 1):
                stitle = sheet.get("title") or f"Sheet {i}"
                root_el = sheet.get("root_el")
                if root_el is None:
                    ET.SubElement(body_el, "outline", text=stitle)
                    continue
                rtitle = _xml_get_topic_title(root_el) or "Root"

                if len(sheets) == 1 and stitle == rtitle:
                    sheet_outline = ET.SubElement(body_el, "outline", text=rtitle)
                else:
                    sheet_outline = ET.SubElement(body_el, "outline", text=stitle)
                    if stitle != rtitle:
                        sheet_outline = ET.SubElement(sheet_outline, "outline", text=rtitle)

                if opts.notes:
                    note = _xml_get_topic_notes(root_el)
                    if note:
                        sheet_outline.set("_note", note)

                for child in _xml_topic_children(root_el):
                    _walk_xml_topic_opml(sheet_outline, child, 1, opts)

        else:
            raise ValueError("This .xmind file doesn't contain content.json or content.xml")

    opml_str = _prettify(opml_el)
    if output_path:
        with open(output_path, "w", encoding="utf-8") as f:
            f.write(opml_str)
    return opml_str


# ── CLI ───────────────────────────────────────────────────────────────────

# def main():
#     parser = argparse.ArgumentParser(
#         description="Convert XMind (.xmind) to OPML (.opml)."
#     )
#     parser.add_argument("input", help="Path to input .xmind file")
#     parser.add_argument(
#         "-o", "--output",
#         help="Path to output .opml file (defaults to input name with .opml)"
#     )
#     parser.add_argument(
#         "--title",
#         help="Override the OPML document title (defaults to input filename)"
#     )
#     parser.add_argument(
#         "--max-depth", type=int, default=None,
#         help="Limit output depth (0 = only first-level topics)"
#     )
#     parser.add_argument("--no-notes", action="store_true", help="Do not include topic notes")
#     parser.add_argument("--no-labels", action="store_true", help="Do not include topic labels")
#     parser.add_argument("--no-markers", action="store_true", help="Do not include topic markers")

#     args = parser.parse_args()
#     in_path = args.input
#     out_path = args.output or (os.path.splitext(in_path)[0] + ".opml")

#     opml_text = convert_xmind_to_opml(
#         in_path,
#         output_path=out_path,
#         title=args.title,
#         notes=not args.no_notes,
#         labels=not args.no_labels,
#         markers=not args.no_markers,
#         max_depth=args.max_depth,
#     )
#     print(f"Converted to: {out_path}")
#     preview_lines = opml_text.splitlines()[:30]
#     print("--- Preview (first 30 lines) ---")
#     print("\n".join(preview_lines))


# if __name__ == "__main__":
#     main()
