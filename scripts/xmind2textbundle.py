#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
xmind2textbundle: Convert an .xmind mind map into TextBundle format.

Pipeline: XMind → Markdown (via xmind2md) → TextBundle directory package.

Output is a .textbundle directory containing:
  info.json       — TextBundle metadata
  text.markdown   — Markdown content converted from XMind
  assets/         — Empty directory (images not supported by xmind2md)

CLI usage:
    python xmind2textbundle.py input.xmind
    python xmind2textbundle.py input.xmind -o output.textbundle
    python xmind2textbundle.py input.xmind --max-depth N [--no-notes] [--no-labels] [--no-markers]
"""
import json
import os
import argparse
from pathlib import Path
from typing import Optional

# Reuse the existing XMind → Markdown converter directly
from xmind2md import convert_xmind_to_markdown

# ── TextBundle constants ────────────────────────────────────────────────────

_TEXTBUNDLE_VERSION = 2
_TEXTBUNDLE_UTI = "net.daringfireball.markdown"
_TEXT_FILENAME = "text.markdown"
_INFO_FILENAME = "info.json"
_ASSETS_DIR = "assets"


def _build_info_json() -> str:
    info = {
        "version": _TEXTBUNDLE_VERSION,
        "type": _TEXTBUNDLE_UTI,
        "creatorIdentifier": "xmind2textbundle",
    }
    return json.dumps(info, ensure_ascii=False, indent="\t")


# ── Main converter ──────────────────────────────────────────────────────────

def convert_xmind_to_textbundle(
    input_path: str,
    output_path: Optional[str] = None,
    *,
    notes: bool = True,
    labels: bool = True,
    markers: bool = True,
    max_depth: Optional[int] = None,
) -> str:
    """
    Convert a .xmind file to a .textbundle directory package.

    Parameters
    ----------
    input_path:
        Path to the source .xmind file.
    output_path:
        Destination .textbundle directory. Defaults to the input filename
        with the .textbundle extension in the same directory.
    notes / labels / markers / max_depth:
        Passed through to the Markdown converter.

    Returns
    -------
    Absolute path to the written .textbundle directory (str).
    """
    if not os.path.exists(input_path):
        raise FileNotFoundError(f"Input file not found: {input_path}")

    if output_path is None:
        stem = os.path.splitext(os.path.basename(input_path))[0]
        output_path = os.path.join(os.path.dirname(input_path), stem + ".textbundle")

    out = Path(output_path)
    out.mkdir(parents=True, exist_ok=True)

    # Step 1: XMind → Markdown (reuse existing converter, no intermediate file)
    md_text = convert_xmind_to_markdown(
        input_path,
        output_path=None,
        notes=notes,
        labels=labels,
        markers=markers,
        max_depth=max_depth,
    )

    # Step 2: Write TextBundle structure
    (out / _INFO_FILENAME).write_text(_build_info_json(), encoding="utf-8")
    (out / _TEXT_FILENAME).write_text(md_text, encoding="utf-8")
    (out / _ASSETS_DIR).mkdir(exist_ok=True)

    return str(out.resolve())


# ── CLI ─────────────────────────────────────────────────────────────────────

# def main():
#     parser = argparse.ArgumentParser(
#         description="Convert XMind (.xmind) to TextBundle (.textbundle)."
#     )
#     parser.add_argument("input", help="Path to input .xmind file")
#     parser.add_argument(
#         "-o", "--output",
#         help="Path to output .textbundle directory (defaults to input name with .textbundle)"
#     )
#     parser.add_argument(
#         "--max-depth", type=int, default=None,
#         help="Limit output depth (0 = only first-level topics)"
#     )
#     parser.add_argument("--no-notes", action="store_true", help="Do not include topic notes")
#     parser.add_argument("--no-labels", action="store_true", help="Do not include topic labels")
#     parser.add_argument("--no-markers", action="store_true", help="Do not include topic markers")

#     args = parser.parse_args()

#     out_path = convert_xmind_to_textbundle(
#         args.input,
#         output_path=args.output,
#         notes=not args.no_notes,
#         labels=not args.no_labels,
#         markers=not args.no_markers,
#         max_depth=args.max_depth,
#     )
#     print(f"Converted to: {out_path}")


# if __name__ == "__main__":
#     main()
