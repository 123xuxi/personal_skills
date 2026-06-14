#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
textbundle2xmind: Convert a TextBundle (.textbundle) into XMind (.xmind) format.

Pipeline: TextBundle directory → text.markdown → XMind ZIP (via md2xmind).

The TextBundle format is a directory package containing:
  info.json       — TextBundle metadata
  text.markdown   — Markdown content (this is what we convert)
  assets/         — Optional assets directory

CLI usage:
    python textbundle2xmind.py input.textbundle
    python textbundle2xmind.py input.textbundle -o output.xmind
"""
import argparse
import os
import sys
from pathlib import Path
from typing import Optional

# Reuse the existing Markdown → XMind converter directly
from md2xmind import convert_markdown_to_xmind

# ── TextBundle constants ────────────────────────────────────────────────────

_TEXT_FILENAME = "text.markdown"
_TEXT_FILENAME_ALT = "text.md"  # Some tools use .md instead of .markdown
_INFO_FILENAME = "info.json"


def _find_markdown_file(bundle_path: Path) -> Path:
    """
    Locate the Markdown file inside the TextBundle directory.
    Prefers 'text.markdown', falls back to 'text.md'.
    Raises FileNotFoundError if neither is found.
    """
    for name in (_TEXT_FILENAME, _TEXT_FILENAME_ALT):
        candidate = bundle_path / name
        if candidate.is_file():
            return candidate
    raise FileNotFoundError(
        f"No Markdown file found in TextBundle '{bundle_path}'. "
        f"Expected '{_TEXT_FILENAME}' or '{_TEXT_FILENAME_ALT}'."
    )


# ── Main converter ──────────────────────────────────────────────────────────

def convert_textbundle_to_xmind(
    input_path: str,
    output_path: Optional[str] = None,
    *,
    encoding: str = "utf-8",
) -> str:
    """
    Convert a .textbundle directory package to a .xmind ZIP archive.

    Parameters
    ----------
    input_path:
        Path to the source .textbundle directory.
    output_path:
        Destination .xmind file. Defaults to the input name with the
        .xmind extension in the same parent directory.
    encoding:
        Encoding to use when reading the Markdown file (default: utf-8).

    Returns
    -------
    Absolute path to the written .xmind file (str).
    """
    bundle = Path(input_path)
    if not bundle.exists():
        raise FileNotFoundError(f"Input path not found: {input_path}")
    if not bundle.is_dir():
        raise ValueError(
            f"Expected a directory (TextBundle), got a file: {input_path}"
        )

    # Locate the Markdown content file
    md_file = _find_markdown_file(bundle)

    # Determine output path
    if output_path is None:
        stem = bundle.stem  # e.g. "my_notes" from "my_notes.textbundle"
        output_path = str(bundle.parent / (stem + ".xmind"))

    # Delegate to the existing Markdown → XMind converter
    out = convert_markdown_to_xmind(
        str(md_file),
        output_xmind_path=output_path,
        encoding=encoding,
    )

    return os.path.abspath(out)


# ── CLI ─────────────────────────────────────────────────────────────────────

# def main(argv=None) -> int:
#     parser = argparse.ArgumentParser(
#         description="Convert TextBundle (.textbundle) to XMind (.xmind)."
#     )
#     parser.add_argument("input", help="Path to input .textbundle directory")
#     parser.add_argument(
#         "-o", "--output",
#         help="Path to output .xmind file (defaults to input name with .xmind)"
#     )
#     parser.add_argument(
#         "--encoding",
#         default="utf-8",
#         help="Encoding of the Markdown file inside the TextBundle (default: utf-8)"
#     )
#     args = parser.parse_args(argv)

#     try:
#         out = convert_textbundle_to_xmind(
#             args.input,
#             args.output,
#             encoding=args.encoding,
#         )
#     except Exception as e:
#         print(f"Error: {e}", file=sys.stderr)
#         return 1
#     print(f"Converted to: {out}")
#     return 0


# if __name__ == "__main__":
#     raise SystemExit(main())
