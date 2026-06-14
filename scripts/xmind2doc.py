#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
xmind2doc: Convert an .xmind mind map to CSV / Word / PDF / Excel.

Dependencies:
  pip install python-docx reportlab openpyxl

Usage:
  python xmind2doc.py input.xmind -o output [--format csv word pdf excel] [--max-depth N]

Each format produces one file:
  output.csv    — flat table (level columns)
  output.docx   — Word outline with headings and bullets
  output.pdf    — PDF outline with indented text
  output.xlsx   — Excel table (level columns)
"""

import zipfile, json, xml.etree.ElementTree as ET
import csv, io, os, sys, argparse
from typing import Optional, List, Tuple, Dict, Any

# ─────────────────────── XMind parsing (shared with xmind2img.py) ────────

def _strip_ns(tag: str) -> str:
    return tag.split('}')[-1] if '}' in tag else tag

def _find_child(el, name: str):
    return next((c for c in el if _strip_ns(c.tag) == name), None)

def _find_children(el, name: str) -> list:
    return [c for c in el if _strip_ns(c.tag) == name]

def _json_children(topic: dict) -> list:
    ch = topic.get('children') or {}
    res = []
    for k in ('attached', 'detached'):
        arr = ch.get(k) or []
        if isinstance(arr, list):
            res.extend(arr)
    return res

def _xml_topic_children(topic_el) -> list:
    children_el = _find_child(topic_el, 'children')
    if children_el is None:
        return []
    return [t for tl in _find_children(children_el, 'topics')
              for t in _find_children(tl, 'topic')]

def _xml_get_title(el) -> str:
    t = _find_child(el, 'title')
    return (t.text or '').strip() if t is not None else ''

# ─────────────────────── Row extraction ──────────────────────────────────

Row = Tuple[int, str]   # (depth, title)

def _walk_json(topic: dict, depth: int, max_depth: Optional[int], rows: List[Row]) -> None:
    title = (topic.get('title') or '').strip() or '(untitled)'
    rows.append((depth, title))
    if max_depth is None or depth < max_depth:
        for ch in _json_children(topic):
            _walk_json(ch, depth + 1, max_depth, rows)

def _walk_xml(topic_el, depth: int, max_depth: Optional[int], rows: List[Row]) -> None:
    title = _xml_get_title(topic_el) or '(untitled)'
    rows.append((depth, title))
    if max_depth is None or depth < max_depth:
        for ch in _xml_topic_children(topic_el):
            _walk_xml(ch, depth + 1, max_depth, rows)

def _load_rows(xmind_path: str, max_depth: Optional[int]) -> List[Tuple[str, List[Row]]]:
    """Return list of (sheet_title, rows) for all sheets.

    The root topic (depth 0) is intentionally skipped when its title equals
    the sheet title — XMind often duplicates the sheet name as the root topic,
    so we only keep it when it carries a distinct value.  Either way we start
    child topics at depth 0 so Level 0 = first real branch level.
    """
    with zipfile.ZipFile(xmind_path, 'r') as zf:
        names = set(zf.namelist())
        if 'content.json' in names:
            data = json.loads(zf.read('content.json').decode('utf-8'))
            raw_sheets = (data if isinstance(data, list)
                          else data.get('sheets', [data]) if 'sheets' in data
                          else [data])
            result = []
            for i, s in enumerate(raw_sheets, 1):
                stitle = (s.get('title') or f'Sheet {i}').strip()
                root = s.get('rootTopic') or {}
                root_title = (root.get('title') or '').strip()
                rows: List[Row] = []
                children = _json_children(root)
                # If root title duplicates sheet title (or root has children),
                # skip the root node and walk children at depth 0.
                if root_title == stitle or children:
                    for ch in children:
                        _walk_json(ch, 0, max_depth, rows)
                else:
                    # Root has no children — treat it as a single leaf row
                    rows.append((0, root_title or stitle))
                result.append((stitle, rows))
            return result

        if 'content.xml' in names:
            root_el = ET.parse(zf.open('content.xml')).getroot()
            result = []
            for i, sh in enumerate(_find_children(root_el, 'sheet'), 1):
                stitle = _xml_get_title(sh) or f'Sheet {i}'
                topic_el = _find_child(sh, 'topic')
                rows: List[Row] = []
                if topic_el is not None:
                    root_title = _xml_get_title(topic_el)
                    children = _xml_topic_children(topic_el)
                    if root_title == stitle or children:
                        for ch in children:
                            _walk_xml(ch, 0, max_depth, rows)
                    else:
                        rows.append((0, root_title or stitle))
                result.append((stitle, rows))
            return result

    raise ValueError("Not a valid .xmind file (missing content.json / content.xml)")

# ─────────────────────── CSV ──────────────────────────────────────────────

def _max_depth_in(all_sheets: List[Tuple[str, List[Row]]]) -> int:
    m = 0
    for _, rows in all_sheets:
        for depth, _ in rows:
            if depth > m:
                m = depth
    return m

def convert_to_csv(xmind_path: str, output_path: str,
                   max_depth: Optional[int] = None) -> str:
    """
    Flat table layout:
      Sheet | Level 0 | Level 1 | Level 2 | ...
    Each leaf row fills only its own depth column; ancestor columns show
    the value only on the first row of that group (others are empty),
    so the sheet is clean to read without noisy repetition.
    """
    sheets = _load_rows(xmind_path, max_depth)
    depth_cols = _max_depth_in(sheets)
    headers = ['Sheet'] + [f'Level {d}' for d in range(depth_cols + 1)]

    with open(output_path, 'w', newline='', encoding='utf-8-sig') as f:
        writer = csv.writer(f)
        writer.writerow(headers)

        for stitle, rows in sheets:
            # Track the last emitted value at each depth to suppress duplicates
            last_emitted: Dict[int, str] = {}
            for depth, title in rows:
                # Build cell values: show ancestor value only when it changes
                row_cells = [stitle]
                for d in range(depth_cols + 1):
                    if d < depth:
                        # ancestor column — show if changed, else blank
                        val = _ancestor_at(rows, depth, d, last_emitted)
                        row_cells.append(val)
                    elif d == depth:
                        row_cells.append(title)
                    else:
                        row_cells.append('')
                last_emitted[depth] = title
                # clear deeper levels
                for k in list(last_emitted.keys()):
                    if k > depth:
                        del last_emitted[k]
                writer.writerow(row_cells)

    return output_path


def _ancestor_at(rows: List[Row], cur_depth: int, col_depth: int,
                 last_emitted: Dict[int, str]) -> str:
    """Return the ancestor value for col_depth, or '' if it hasn't changed."""
    # Walk backward through rows to find the nearest ancestor at col_depth
    # We use last_emitted to detect whether it already appeared on a prior row.
    # The actual current ancestor value is whatever last_emitted has at col_depth.
    # We show it only when it was newly introduced (i.e. not yet in last_emitted
    # at this depth, or the depth just increased past this column).
    # Simpler: always blank — ancestors are visible from their own row above.
    return ''

# ─────────────────────── Word (.docx) ────────────────────────────────────

def _set_para_font(para, name: str) -> None:
    """Override font on every run AND patch the paragraph's rPr to clear theme fonts."""
    from docx.oxml.ns import qn
    from docx.oxml import OxmlElement
    for run in para.runs:
        run.font.name = name
        # Force east-asia font as well
        rPr = run._r.get_or_add_rPr()
        rFonts = rPr.find(qn('w:rFonts'))
        if rFonts is None:
            rFonts = OxmlElement('w:rFonts')
            rPr.insert(0, rFonts)
        rFonts.set(qn('w:ascii'),    name)
        rFonts.set(qn('w:hAnsi'),    name)
        rFonts.set(qn('w:eastAsia'), name)
        # Remove theme font attributes so they don't override explicit name
        for attr in (qn('w:asciiTheme'), qn('w:hAnsiTheme'),
                     qn('w:eastAsiaTheme'), qn('w:cstheme')):
            if attr in rFonts.attrib:
                del rFonts.attrib[attr]


def convert_to_word(xmind_path: str, output_path: str,
                    max_depth: Optional[int] = None) -> str:
    """
    Word document layout:
      - Single centered title (sheet name) — plain paragraph, not a heading
      - depth 0  → Heading 1
      - depth 1  → Heading 2
      - depth 2  → Heading 3
      - depth >= 3 → indented bullet list
    Font: 宋体 (SimSun) throughout; heading space_before cleared to remove gaps.
    """
    from docx import Document
    from docx.shared import Pt, Cm, RGBColor
    from docx.enum.text import WD_ALIGN_PARAGRAPH
    from docx.oxml.ns import qn
    from docx.oxml import OxmlElement

    FONT = '宋体'

    sheets = _load_rows(xmind_path, max_depth)
    doc = Document()

    # ── Patch built-in heading styles: clear theme fonts → use 宋体,
    #    and zero out space_before so headings don't create visual blank lines.
    for level in (1, 2, 3):
        st = doc.styles[f'Heading {level}']
        st.font.name = FONT
        st.paragraph_format.space_before = Pt(4)
        st.paragraph_format.space_after  = Pt(2)
        # Patch the style-level rFonts element in XML
        rPr = st.element.find('.//' + qn('w:rPr'))
        if rPr is None:
            rPr = OxmlElement('w:rPr')
            st.element.append(rPr)
        rFonts = rPr.find(qn('w:rFonts'))
        if rFonts is None:
            rFonts = OxmlElement('w:rFonts')
            rPr.insert(0, rFonts)
        rFonts.set(qn('w:ascii'),    FONT)
        rFonts.set(qn('w:hAnsi'),    FONT)
        rFonts.set(qn('w:eastAsia'), FONT)
        for attr in (qn('w:asciiTheme'), qn('w:hAnsiTheme'),
                     qn('w:eastAsiaTheme'), qn('w:cstheme')):
            if attr in rFonts.attrib:
                del rFonts.attrib[attr]

    # Remove the default empty paragraph Word always inserts
    for para in list(doc.paragraphs):
        para._element.getparent().remove(para._element)

    for sheet_idx, (stitle, rows) in enumerate(sheets):
        # ── Centered document title ────────────────────────────────────
        title_para = doc.add_paragraph()
        title_para.alignment = WD_ALIGN_PARAGRAPH.CENTER
        title_para.paragraph_format.space_before = Pt(0)
        title_para.paragraph_format.space_after  = Pt(6)
        run = title_para.add_run(stitle)
        run.bold = True
        run.font.name = FONT
        run.font.size = Pt(20)
        run.font.color.rgb = RGBColor(0x1F, 0x4E, 0x79)
        # patch east-asia font on title run
        _set_para_font(title_para, FONT)

        # ── Topic rows ────────────────────────────────────────────────
        for depth, title in rows:
            if depth <= 2:
                para = doc.add_heading(title, level=depth + 1)
                # patch run-level font (style patch handles most, this ensures CJK)
                _set_para_font(para, FONT)
            else:
                # depth 3+  →  indented bullet
                para = doc.add_paragraph(style='List Bullet')
                para.paragraph_format.left_indent  = Cm((depth - 3) * 0.75 + 1.0)
                para.paragraph_format.space_before = Pt(1)
                para.paragraph_format.space_after  = Pt(1)
                run = para.add_run(title)
                run.font.name = FONT
                run.font.size = Pt(max(9, 11 - (depth - 3)))
                _set_para_font(para, FONT)

        # Page break between sheets (skip after last)
        if sheet_idx < len(sheets) - 1:
            doc.add_page_break()

    doc.save(output_path)
    return output_path

# ─────────────────────── PDF ─────────────────────────────────────────────

def convert_to_pdf(xmind_path: str, output_path: str,
                   max_depth: Optional[int] = None) -> str:
    """
    PDF outline document using reportlab.
    - Sheet title → large bold heading
    - Each topic indented by depth × 14pt, with font size decreasing by level
    """
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.units import cm
    from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer
    from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
    from reportlab.lib.enums import TA_LEFT
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont

    # Register CJK font if available
    cjk_font = 'Helvetica'
    font_candidates = [
        r'C:\Windows\Fonts\msyh.ttc',
        r'C:\Windows\Fonts\simhei.ttf',
        r'C:\Windows\Fonts\simsun.ttc',
        '/System/Library/Fonts/PingFang.ttc',
        '/usr/share/fonts/truetype/wqy/wqy-zenhei.ttc',
    ]
    for fp in font_candidates:
        if os.path.exists(fp):
            try:
                pdfmetrics.registerFont(TTFont('CJKFont', fp))
                cjk_font = 'CJKFont'
            except Exception:
                pass
            break

    sheets = _load_rows(xmind_path, max_depth)
    doc = SimpleDocTemplate(
        output_path,
        pagesize=A4,
        leftMargin=2*cm, rightMargin=2*cm,
        topMargin=2*cm, bottomMargin=2*cm,
    )

    styles = getSampleStyleSheet()
    story = []

    def make_style(depth: int, is_sheet: bool = False) -> ParagraphStyle:
        if is_sheet:
            return ParagraphStyle(
                f'Sheet_{depth}',
                fontName=cjk_font,
                fontSize=16,
                leading=22,
                spaceBefore=14,
                spaceAfter=6,
                textColor=(0.18, 0.35, 0.65),
                leftIndent=0,
                alignment=TA_LEFT,
            )
        font_size = max(8, 13 - depth)
        return ParagraphStyle(
            f'Node_{depth}',
            fontName=cjk_font,
            fontSize=font_size,
            leading=font_size + 4,
            spaceBefore=2,
            spaceAfter=1,
            leftIndent=depth * 14,
            alignment=TA_LEFT,
        )

    for stitle, rows in sheets:
        story.append(Paragraph(stitle, make_style(0, is_sheet=True)))
        story.append(Spacer(1, 4))
        for depth, title in rows:
            bullet = '• ' if depth > 0 else ''
            safe_title = title.replace('&', '&amp;').replace('<', '&lt;').replace('>', '&gt;')
            story.append(Paragraph(f'{bullet}{safe_title}', make_style(depth)))

    doc.build(story)
    return output_path

# ─────────────────────── Excel (.xlsx) ───────────────────────────────────

def convert_to_excel(xmind_path: str, output_path: str,
                     max_depth: Optional[int] = None) -> str:
    """
    Excel workbook with proper vertical cell merging:
      - One worksheet per XMind sheet
      - Row 1: sheet title merged across all columns (big header)
      - Row 2: column headers  Level 0 | Level 1 | Level 2 | ...
      - Data rows: each topic in its own depth column; ancestor cells
        that span multiple child rows are merged vertically into one cell.
    """
    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
    from openpyxl.utils import get_column_letter

    sheets = _load_rows(xmind_path, max_depth)
    wb = Workbook()
    wb.remove(wb.active)

    HEADER_FILL  = PatternFill('solid', fgColor='1F4E79')   # dark blue — sheet title
    COLHDR_FILL  = PatternFill('solid', fgColor='2E74B5')   # mid blue  — column headers
    LEVEL_FILLS  = [
        PatternFill('solid', fgColor='D6E4F7'),  # 0 — blue
        PatternFill('solid', fgColor='D9F0D3'),  # 1 — green
        PatternFill('solid', fgColor='FFF3CC'),  # 2 — yellow
        PatternFill('solid', fgColor='FAD9E0'),  # 3 — pink
        PatternFill('solid', fgColor='EDE0F5'),  # 4 — purple
        PatternFill('solid', fgColor='D4F0ED'),  # 5 — teal
        PatternFill('solid', fgColor='FCE5D8'),  # 6 — orange
        PatternFill('solid', fgColor='E3E6F5'),  # 7 — indigo
    ]
    def lfill(d: int) -> PatternFill:
        return LEVEL_FILLS[d % len(LEVEL_FILLS)]

    def make_border(color='B8C8DC') -> Border:
        s = Side(border_style='thin', color=color)
        return Border(left=s, right=s, top=s, bottom=s)

    CENTER   = Alignment(horizontal='center', vertical='center', wrap_text=True)
    LEFT_MID = Alignment(horizontal='left',   vertical='center', wrap_text=True)

    def apply_style(cell, font_kw, fill, align, border):
        cell.font      = Font(name='微软雅黑', **font_kw)
        cell.fill      = fill
        cell.alignment = align
        cell.border    = border

    for stitle, rows in sheets:
        if not rows:
            continue
        max_d    = max(d for d, _ in rows)
        num_cols = max_d + 1
        ws       = wb.create_sheet(title=stitle[:31])

        # ── Row 1: sheet title (merged across all columns) ────────────
        ws.merge_cells(start_row=1, start_column=1,
                       end_row=1,   end_column=num_cols)
        title_cell = ws.cell(row=1, column=1, value=stitle)
        apply_style(title_cell,
                    dict(bold=True, color='FFFFFF', size=14),
                    HEADER_FILL, CENTER, make_border('FFFFFF'))
        ws.row_dimensions[1].height = 28

        # ── Row 2: column headers ─────────────────────────────────────
        for col in range(1, num_cols + 1):
            cell = ws.cell(row=2, column=col, value=f'Level {col - 1}')
            apply_style(cell,
                        dict(bold=True, color='FFFFFF', size=11),
                        COLHDR_FILL, CENTER, make_border('FFFFFF'))
        ws.row_dimensions[2].height = 22

        # ── Build sparse grid ─────────────────────────────────────────
        # Each (depth, title) row → one Excel data row.
        # Only write the title in the cell at its own depth column;
        # all other columns in that row are left empty (None).
        # We track, per column, the last row where we wrote a value —
        # that tells us the merge span later.
        #
        # We also record, per column, the "group key" at each data row:
        # the sequence of ancestor titles leading to this row. When that
        # key changes, a new group starts and the old group can be merged.

        DATA_ROW_OFFSET = 3   # data starts at Excel row 3

        # cell_values[ri][col_idx] = str or None
        num_rows   = len(rows)
        cell_vals: List[List[Optional[str]]] = [
            [None] * num_cols for _ in range(num_rows)
        ]
        # own_col[ri] = the column index where ri's own value sits
        own_col: List[int] = []
        # ancestor path for each row (tuple of titles at depth 0..depth-1)
        ancestor_path: List[tuple] = []

        anc_stack: List[str] = [''] * num_cols   # running ancestor titles

        for ri, (depth, title) in enumerate(rows):
            # update ancestor stack
            anc_stack[depth] = title
            for d in range(depth + 1, num_cols):
                anc_stack[d] = ''
            # write only own cell
            cell_vals[ri][depth] = title
            own_col.append(depth)
            ancestor_path.append(tuple(anc_stack[:depth]))   # ancestors above

        # ── Write data cells ──────────────────────────────────────────
        for ri, row_data in enumerate(cell_vals):
            excel_row = ri + DATA_ROW_OFFSET
            ws.row_dimensions[excel_row].height = 18
            d_own = own_col[ri]
            for col_idx in range(num_cols):
                value = row_data[col_idx]
                cell  = ws.cell(row=excel_row, column=col_idx + 1, value=value)
                cell.border    = make_border()
                cell.alignment = LEFT_MID
                if value is not None:
                    # This row's own cell — bold + level color
                    cell.font = Font(name='微软雅黑', size=10, bold=True)
                    cell.fill = lfill(col_idx)
                else:
                    # Empty cell (will be covered by a merge later, or just blank)
                    cell.font = Font(name='微软雅黑', size=10)
                    cell.fill = PatternFill()   # no fill — white background

        # ── Merge cells column by column ──────────────────────────────
        # Strategy: for column C, a "merge group" starts whenever a new
        # value appears in that column (i.e. own_col[ri] == C).
        # The group extends over all subsequent rows whose ancestor path
        # at depth C is identical (meaning they share the same ancestor).
        # That group of rows should be merged into one cell.
        #
        # Equivalently: scan rows; whenever own_col[ri] <= C, the group
        # resets for column C.  We collect runs between resets.

        for col_idx in range(num_cols):
            col_excel = col_idx + 1
            group_start = 0   # row index (0-based) where current group began

            for ri in range(1, num_rows + 1):   # +1 to flush last group
                # group ends when: ri == num_rows, OR own_col[ri] <= col_idx
                # (meaning a new value is introduced at or above this column)
                ends = (ri == num_rows) or (own_col[ri] <= col_idx)
                if ends:
                    span = ri - group_start
                    if span > 1:
                        r1 = group_start + DATA_ROW_OFFSET
                        r2 = ri - 1     + DATA_ROW_OFFSET
                        ws.merge_cells(
                            start_row=r1, start_column=col_excel,
                            end_row  =r2, end_column  =col_excel,
                        )
                        # Re-apply style on the top-left (only) cell after merge
                        mc = ws.cell(row=r1, column=col_excel)
                        mc.font      = Font(name='微软雅黑', size=10,
                                            bold=(col_idx == own_col[group_start]))
                        mc.fill      = lfill(col_idx)
                        mc.alignment = LEFT_MID
                        mc.border    = make_border()
                    group_start = ri   # start next group

        # ── Auto column width ─────────────────────────────────────────
        # Each CJK char ≈ 2 Excel "character units"; ASCII ≈ 1 unit.
        # Cap at 60 units (≈ 30 CJK chars) to keep the sheet readable.
        col_widths: List[float] = []
        for col_idx in range(1, num_cols + 1):
            col_letter = get_column_letter(col_idx)
            max_w = 8.0
            for r in range(1, num_rows + DATA_ROW_OFFSET):
                v = ws.cell(row=r, column=col_idx).value
                if v:
                    w = sum(2.0 if ord(c) > 127 else 1.0 for c in str(v))
                    if w > max_w:
                        max_w = w
            col_w = min(max_w + 4, 60)   # 60 units ≈ 30 CJK chars
            ws.column_dimensions[col_letter].width = col_w
            col_widths.append(col_w)

        # ── Auto row height based on wrapped line count ────────────────
        # For each data row, find the cell with the most wrapped lines
        # (content_width / col_width, rounded up) and set row height to
        # line_count × line_height_pts.  Merged cells are skipped because
        # openpyxl can't auto-fit merged rows — we use the span count instead.
        LINE_H_PT   = 14.5   # approx points per line at font size 10
        MIN_ROW_H   = 18.0
        MAX_ROW_H   = 300.0

        # Build a map: (excel_row) → merge_span for each column
        # so we can distribute height across merged rows.
        # Simpler approach: for non-merged rows, compute normally;
        # for the top cell of a merged group, multiply allowed height by span.
        # We track merge info from our earlier merge pass.
        merge_spans: dict = {}   # (excel_row, col_excel) -> span
        for col_idx in range(num_cols):
            col_excel = col_idx + 1
            group_start_r = 0
            for ri2 in range(1, num_rows + 1):
                ends = (ri2 == num_rows) or (own_col[ri2] <= col_idx)
                if ends:
                    span = ri2 - group_start_r
                    if span > 1:
                        r1 = group_start_r + DATA_ROW_OFFSET
                        merge_spans[(r1, col_excel)] = span
                    group_start_r = ri2

        for ri, row_data in enumerate(cell_vals):
            excel_row = ri + DATA_ROW_OFFSET
            max_lines = 1
            for col_idx in range(num_cols):
                value = row_data[col_idx]
                if value is None:
                    continue
                col_w_units = col_widths[col_idx]    # Excel width units
                # Approx chars that fit per line: col_w_units / 2 for CJK
                chars_per_line = max(col_w_units / 2.0, 1.0)
                # Count content width in CJK units
                content_w = sum(2.0 if ord(c) > 127 else 1.0 for c in str(value))
                lines = max(1, int(content_w / chars_per_line + 0.99))
                # If this cell is the top of a merged group, its height
                # is shared across `span` rows — so effective lines per row is less
                span = merge_spans.get((excel_row, col_idx + 1), 1)
                lines_per_row = max(1, int((lines + span - 1) / span))
                if lines_per_row > max_lines:
                    max_lines = lines_per_row
            row_h = max(MIN_ROW_H, min(max_lines * LINE_H_PT + 4, MAX_ROW_H))
            ws.row_dimensions[excel_row].height = row_h

    wb.save(output_path)
    return output_path

# ─────────────────────── Public API ──────────────────────────────────────

def convert_xmind_to_docs(xmind_path: str,
                           output_prefix: str,
                           formats: Optional[List[str]] = None,
                           max_depth: Optional[int] = None) -> List[str]:
    """
    Convert xmind_path to one or more document formats.

    Args:
        xmind_path:     Path to .xmind file
        output_prefix:  Output path without extension (e.g. 'output/report')
        formats:        List of formats from {'csv', 'word', 'excel', 'pdf'}.
                        Defaults to all four.
        max_depth:      Maximum topic depth to include (None = unlimited)

    Returns:
        List of produced file paths.
    """
    if formats is None:
        formats = ['csv', 'word', 'pdf', 'excel']
    fmts = {f.lower().strip() for f in formats}
    produced = []
    base = output_prefix

    if 'csv' in fmts:
        path = base + '.csv'
        convert_to_csv(xmind_path, path, max_depth)
        produced.append(path)
        print(f'  -> {path}')

    if 'word' in fmts or 'docx' in fmts:
        path = base + '.docx'
        convert_to_word(xmind_path, path, max_depth)
        produced.append(path)
        print(f'  -> {path}')

    if 'pdf' in fmts:
        path = base + '.pdf'
        convert_to_pdf(xmind_path, path, max_depth)
        produced.append(path)
        print(f'  -> {path}')

    if 'excel' in fmts or 'xlsx' in fmts:
        path = base + '.xlsx'
        convert_to_excel(xmind_path, path, max_depth)
        produced.append(path)
        print(f'  -> {path}')

    return produced

# ─────────────────────── CLI ─────────────────────────────────────────────

# def main():
#     parser = argparse.ArgumentParser(
#         description='Convert XMind (.xmind) to CSV / Word / PDF / Excel.')
#     parser.add_argument('input', help='Path to input .xmind file')
#     parser.add_argument('-o', '--output',
#                         help='Output prefix (default: same name as input)')
#     parser.add_argument('--format', nargs='+',
#                         default=['csv', 'word', 'pdf', 'excel'],
#                         choices=['csv', 'word', 'docx', 'pdf', 'excel', 'xlsx'],
#                         metavar='FORMAT',
#                         help='Formats to produce: csv word pdf excel (default: all)')
#     parser.add_argument('--max-depth', type=int, default=None,
#                         help='Limit topic depth (0 = root only)')
#     args = parser.parse_args()

#     prefix = args.output or os.path.splitext(args.input)[0]
#     print(f'Converting: {args.input}')
#     produced = convert_xmind_to_docs(
#         args.input, prefix,
#         formats=args.format,
#         max_depth=args.max_depth,
#     )
#     print(f'Done. {len(produced)} file(s) produced.')

# if __name__ == '__main__':
#     main()
