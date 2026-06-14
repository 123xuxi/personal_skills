#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
opml2xmind: Convert an OPML outline into XMind (.xmind) format.

Pipeline: OPML → TopicNode tree → XMind ZIP (content.json + content.xml).

Reuses TopicNode/SheetModel and all serialization helpers from md2xmind.py
to avoid code duplication.

Attribute mapping from OPML <outline> to XMind topic:
    text      → title
    url       → href (hyperlink)
    _note     → notes (non-standard but produced by xmind2opml)
    _labels   → labels (comma-separated)
    _markers  → markers (comma-separated)

CLI usage:
    python opml2xmind.py input.opml
    python opml2xmind.py input.opml -o output.xmind
"""
import argparse
import json
import os
import sys
import xml.etree.ElementTree as ET
import zipfile
from typing import List, Optional

# Reuse data structures and serialization helpers from md2xmind
from md2xmind import (
    TopicNode,
    SheetModel,
    _topic_to_json,
    _sheet_to_json,
    _build_content_xml,
    _metadata_json,
    _manifest_json,
    _TINY_PNG,
)


# ── OPML parsing ────────────────────────────────────────────────────────────

def _outline_to_topic(outline_el) -> TopicNode:
    """Convert a single <outline> element (and its descendants) to a TopicNode."""
    attrs = outline_el.attrib

    title = (attrs.get("text") or "").strip() or "(untitled)"
    href: Optional[str] = attrs.get("url") or None
    notes: str = (attrs.get("_note") or "").strip()

    labels: List[str] = []
    raw_labels = attrs.get("_labels") or ""
    if raw_labels:
        labels = [s.strip() for s in raw_labels.split(",") if s.strip()]

    markers: List[str] = []
    raw_markers = attrs.get("_markers") or ""
    if raw_markers:
        markers = [s.strip() for s in raw_markers.split(",") if s.strip()]

    children = [
        _outline_to_topic(child)
        for child in outline_el
        if child.tag == "outline"
    ]

    return TopicNode(
        title=title,
        href=href,
        notes=notes,
        labels=labels,
        markers=markers,
        children=children,
    )


def _parse_opml(opml_text: str) -> List[SheetModel]:
    """
    Parse OPML XML text into a list of SheetModel objects.

    - A single top-level <outline> in <body> → one sheet whose title comes
      from <head><title> (falling back to the outline's text attribute).
    - Multiple top-level <outline> elements → one sheet per outline, each
      sheet title taken from the outline's text attribute.
    """
    root = ET.fromstring(opml_text)

    # Extract document title from <head><title>
    doc_title: str = ""
    head = root.find("head")
    if head is not None:
        title_el = head.find("title")
        if title_el is not None and title_el.text:
            doc_title = title_el.text.strip()

    body = root.find("body")
    if body is None:
        raise ValueError("OPML file has no <body> element")

    top_outlines = [el for el in body if el.tag == "outline"]
    if not top_outlines:
        raise ValueError("OPML <body> contains no <outline> elements")

    sheets: List[SheetModel] = []

    if len(top_outlines) == 1:
        outline = top_outlines[0]
        root_topic = _outline_to_topic(outline)
        sheet_title = doc_title or root_topic.title
        sheets.append(SheetModel(sheet_title=sheet_title, root=root_topic))
    else:
        for outline in top_outlines:
            root_topic = _outline_to_topic(outline)
            sheet_title = root_topic.title
            sheets.append(SheetModel(sheet_title=sheet_title, root=root_topic))

    return sheets


# ── Main converter ───────────────────────────────────────────────────────────

def convert_opml_to_xmind(
    input_path: str,
    output_path: Optional[str] = None,
) -> str:
    """
    Convert an OPML file to a .xmind ZIP archive.

    Parameters
    ----------
    input_path:
        Path to the source .opml file.
    output_path:
        Destination .xmind file. Defaults to the input filename with
        the .xmind extension in the same directory.

    Returns
    -------
    Absolute path to the written .xmind file (str).
    """
    if not os.path.isfile(input_path):
        raise FileNotFoundError(f"Input file not found: {input_path}")

    if output_path is None:
        stem = os.path.splitext(os.path.basename(input_path))[0]
        output_path = os.path.join(os.path.dirname(input_path) or ".", stem + ".xmind")

    with open(input_path, "r", encoding="utf-8") as f:
        opml_text = f.read()

    sheets = _parse_opml(opml_text)
    payload = [_sheet_to_json(s) for s in sheets]

    os.makedirs(os.path.dirname(os.path.abspath(output_path)), exist_ok=True)
    with zipfile.ZipFile(output_path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("content.json", json.dumps(payload, ensure_ascii=False, indent=2))
        zf.writestr("content.xml", _build_content_xml(sheets[0]))
        zf.writestr("metadata.json", json.dumps(_metadata_json(), ensure_ascii=False, indent=2))
        zf.writestr("manifest.json", json.dumps(_manifest_json(), ensure_ascii=False, indent=2))
        zf.writestr("Thumbnails/thumbnail.png", _TINY_PNG)

    return os.path.abspath(output_path)


# ── CLI ──────────────────────────────────────────────────────────────────────

# def main(argv=None) -> int:
#     parser = argparse.ArgumentParser(
#         description="Convert OPML (.opml) to XMind (.xmind)."
#     )
#     parser.add_argument("input", help="Path to input .opml file")
#     parser.add_argument(
#         "-o", "--output",
#         help="Path to output .xmind file (defaults to input name with .xmind)"
#     )
#     args = parser.parse_args(argv)

#     try:
#         out = convert_opml_to_xmind(args.input, args.output)
#     except Exception as e:
#         print(f"Error: {e}", file=sys.stderr)
#         return 1
#     print(f"Converted to: {out}")
#     return 0


# if __name__ == "__main__":
#     raise SystemExit(main())
