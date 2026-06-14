#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
xmind2img: Convert an .xmind mind map to SVG / JPG image.

- SVG: pure-Python, embeds font-family hints (Microsoft YaHei for CJK).
- JPG: drawn directly with Pillow using system Chinese fonts — no cairo needed.

Dependencies:
  pip install pillow

Usage:
  python xmind2img.py input.xmind -o output [--format svg jpg] [--max-depth N]
"""

import zipfile, json, xml.etree.ElementTree as ET
import argparse, os, sys, io
from typing import Optional, List, Tuple

# ─────────────────────── XMind parsing helpers ───────────────────────

def _strip_ns(tag: str) -> str:
    return tag.split('}')[-1] if '}' in tag else tag

def _find_child(el, name: str):
    return next((c for c in el if _strip_ns(c.tag) == name), None)

def _find_children(el, name: str):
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

def _xml_get_href(el) -> Optional[str]:
    for attr in ('{http://www.w3.org/1999/xlink}href', 'href'):
        if attr in el.attrib:
            return el.attrib[attr]
    return None

# ─────────────────────── Node tree ────────────────────────────────────

BRANCH_COLORS = [
    '#4A90D9', '#E67E22', '#27AE60', '#8E44AD',
    '#E74C3C', '#16A085', '#D35400', '#2980B9',
]

class Node:
    __slots__ = ('title', 'href', 'children', 'depth', '_color',
                 'x', 'y', 'w', 'h', 'subtree_h')
    def __init__(self, title: str, href: Optional[str] = None):
        self.title    = title
        self.href     = href
        self.children: List['Node'] = []
        self.depth    = 0
        self._color   = BRANCH_COLORS[0]
        self.x = self.y = self.w = self.h = self.subtree_h = 0.0

def _json_to_tree(topic: dict, depth: int = 0, max_depth: Optional[int] = None) -> Node:
    title = (topic.get('title') or '').strip() or '(untitled)'
    node  = Node(title, topic.get('hyperlink') or topic.get('href') or None)
    node.depth = depth
    if max_depth is None or depth < max_depth:
        for ch in _json_children(topic):
            node.children.append(_json_to_tree(ch, depth + 1, max_depth))
    return node

def _xml_to_tree(topic_el, depth: int = 0, max_depth: Optional[int] = None) -> Node:
    node = Node(_xml_get_title(topic_el) or '(untitled)', _xml_get_href(topic_el))
    node.depth = depth
    if max_depth is None or depth < max_depth:
        for ch in _xml_topic_children(topic_el):
            node.children.append(_xml_to_tree(ch, depth + 1, max_depth))
    return node

def _load_sheets(xmind_path: str, max_depth: Optional[int]) -> List[Tuple[str, Node]]:
    with zipfile.ZipFile(xmind_path, 'r') as zf:
        names = set(zf.namelist())
        if 'content.json' in names:
            data = json.loads(zf.read('content.json').decode('utf-8'))
            raw_sheets = (data if isinstance(data, list)
                          else data.get('sheets', [data]) if 'sheets' in data
                          else [data])
            return [(
                (s.get('title') or f'Sheet {i}').strip(),
                _json_to_tree(s.get('rootTopic') or {}, max_depth=max_depth)
            ) for i, s in enumerate(raw_sheets, 1)]

        if 'content.xml' in names:
            root_el = ET.parse(zf.open('content.xml')).getroot()
            result = []
            for i, sh in enumerate(_find_children(root_el, 'sheet'), 1):
                title    = _xml_get_title(sh) or f'Sheet {i}'
                topic_el = _find_child(sh, 'topic')
                node     = _xml_to_tree(topic_el, max_depth=max_depth) if topic_el else Node(title)
                result.append((title, node))
            return result

    raise ValueError("Not a valid .xmind file")

# ─────────────────────── Layout engine ───────────────────────────────

FONT_SIZE  = 13
PAD_X      = 14
PAD_Y      = 8
H_GAP      = 52
V_GAP      = 10
MAX_NODE_W = 50 * 13   # ~50 CJK chars × 13px each = 650px before wrapping
ROOT_R     = 28
MARGIN     = 40
LEAF_FILL  = '#F0F7FF'
ROOT_FILL  = '#4A90D9'


def _wrap(text: str) -> List[str]:
    """Wrap text only when its rendered width exceeds MAX_NODE_W."""
    lines_out = []
    for part in text.split('\n'):
        if _text_width(part) + PAD_X * 2 <= MAX_NODE_W:
            lines_out.append(part)
        else:
            # wrap by accumulated char width
            cur = ''
            cur_w = 0.0
            limit = MAX_NODE_W - PAD_X * 2
            for ch in part:
                cw = _char_width(ch)
                if cur_w + cw > limit and cur:
                    lines_out.append(cur)
                    cur, cur_w = ch, cw
                else:
                    cur += ch
                    cur_w += cw
            if cur:
                lines_out.append(cur)
    return lines_out or ['']


def _char_width(ch: str) -> float:
    """Estimate rendered width of a single character."""
    return 13.0 if ord(ch) > 127 else 7.5


def _text_width(line: str) -> float:
    return sum(_char_width(c) for c in line)


def _estimate_box(title: str) -> Tuple[float, float]:
    lines = _wrap(title)
    w = max(_text_width(ln) for ln in lines) + PAD_X * 2
    w = max(w, 60.0)
    h = len(lines) * (FONT_SIZE + 4) + PAD_Y * 2
    return w, h


def _layout(node: Node, x: float, y_top: float) -> float:
    node.w, node.h = _estimate_box(node.title)
    node.x = x
    if not node.children:
        node.y = y_top
        node.subtree_h = node.h
        return y_top + node.h
    child_x = x + node.w + H_GAP
    cursor   = y_top
    for ch in node.children:
        cursor = _layout(ch, child_x, cursor) + V_GAP
    cursor -= V_GAP
    subtree_h = cursor - y_top
    node.y = y_top + (subtree_h - node.h) / 2
    node.subtree_h = subtree_h
    return cursor


def _propagate_color(node: Node, color: str):
    node._color = color
    for ch in node.children:
        _propagate_color(ch, color)


def _layout_root(root: Node):
    root.w = root.h = ROOT_R * 2
    if not root.children:
        root.x = root.y = MARGIN
        return
    child_x = MARGIN + root.w + H_GAP
    cursor   = MARGIN
    for i, ch in enumerate(root.children):
        color = BRANCH_COLORS[i % len(BRANCH_COLORS)]
        _propagate_color(ch, color)
        cursor = _layout(ch, child_x, cursor) + V_GAP
    cursor -= V_GAP
    subtree_h = cursor - MARGIN
    root.x = MARGIN
    root.y = MARGIN + (subtree_h - root.h) / 2


def _canvas_size(root: Node) -> Tuple[float, float]:
    all_nodes: List[Node] = []
    def collect(n: Node):
        all_nodes.append(n)
        for c in n.children: collect(c)
    collect(root)
    W = max(n.x + n.w for n in all_nodes) + MARGIN
    H = max(n.y + n.h for n in all_nodes) + MARGIN
    return W, H

# ─────────────────────── SVG renderer ────────────────────────────────

def _xe(s: str) -> str:
    return (s.replace('&', '&amp;').replace('<', '&lt;')
             .replace('>', '&gt;').replace('"', '&quot;'))


def _svg_edge(p: Node, c: Node) -> str:
    x1 = p.x + p.w;  y1 = p.y + p.h / 2
    x2 = c.x;        y2 = c.y + c.h / 2
    mx = (x1 + x2) / 2
    d  = f"M{x1:.1f},{y1:.1f} C{mx:.1f},{y1:.1f} {mx:.1f},{y2:.1f} {x2:.1f},{y2:.1f}"
    return (f'<path d="{d}" fill="none" stroke="{c._color}" '
            f'stroke-width="1.8" stroke-opacity="0.7" stroke-linecap="round"/>\n')


def _svg_root_edge(root: Node, ch: Node) -> str:
    """Edge from root ellipse centre to first child."""
    x1 = root.x + root.w;  y1 = root.y + root.h / 2
    x2 = ch.x;              y2 = ch.y + ch.h / 2
    mx = (x1 + x2) / 2
    d  = f"M{x1:.1f},{y1:.1f} C{mx:.1f},{y1:.1f} {mx:.1f},{y2:.1f} {x2:.1f},{y2:.1f}"
    return (f'<path d="{d}" fill="none" stroke="{ch._color}" '
            f'stroke-width="2.0" stroke-opacity="0.75" stroke-linecap="round"/>\n')


def _svg_node(n: Node, is_root: bool = False) -> str:
    parts = []
    lines = _wrap(n.title)
    lh    = FONT_SIZE + 4
    if is_root:
        cx = n.x + ROOT_R;  cy = n.y + ROOT_R
        # shadow
        parts.append(f'<ellipse cx="{cx+2:.1f}" cy="{cy+3:.1f}" rx="{ROOT_R}" ry="{ROOT_R}" fill="#00000020"/>\n')
        parts.append(f'<ellipse cx="{cx:.1f}" cy="{cy:.1f}" rx="{ROOT_R}" ry="{ROOT_R}" '
                     f'fill="{ROOT_FILL}" stroke="white" stroke-width="2.5"/>\n')
        total_h = len(lines) * lh
        ty = cy - total_h / 2 + FONT_SIZE + 1
        for ln in lines:
            parts.append(f'<text x="{cx:.1f}" y="{ty:.1f}" text-anchor="middle" dominant-baseline="auto" '
                         f'font-family="Microsoft YaHei,SimHei,PingFang SC,sans-serif" '
                         f'font-size="{FONT_SIZE}" font-weight="bold" fill="white">{_xe(ln)}</text>\n')
            ty += lh
        return ''.join(parts)

    x, y, w, h = n.x, n.y, n.w, n.h
    r     = 6
    depth = n.depth
    color = n._color
    fill  = color if depth == 1 else ('#E8F1FB' if n.children else LEAF_FILL)
    tc    = 'white' if depth == 1 else '#1A2A3A'
    fw    = 'bold' if depth == 1 else 'normal'

    # shadow
    parts.append(f'<rect x="{x+2:.1f}" y="{y+2:.1f}" width="{w:.1f}" height="{h:.1f}" '
                 f'rx="{r}" ry="{r}" fill="#00000015"/>\n')
    # box
    parts.append(f'<rect x="{x:.1f}" y="{y:.1f}" width="{w:.1f}" height="{h:.1f}" '
                 f'rx="{r}" ry="{r}" fill="{fill}" stroke="{color}" stroke-width="1.5"/>\n')

    total_h = len(lines) * lh
    ty = y + (h - total_h) / 2 + FONT_SIZE + 1
    for ln in lines:
        tag = (f'<text x="{x + w/2:.1f}" y="{ty:.1f}" text-anchor="middle" dominant-baseline="auto" '
               f'font-family="Microsoft YaHei,SimHei,PingFang SC,sans-serif" '
               f'font-size="{FONT_SIZE}" font-weight="{fw}" fill="{tc}">{_xe(ln)}</text>\n')
        if n.href:
            tag = f'<a href="{_xe(n.href)}" target="_blank">{tag}</a>\n'
        parts.append(tag)
        ty += lh
    return ''.join(parts)


def render_svg(root: Node, sheet_title: str) -> str:
    _layout_root(root)
    W, H = _canvas_size(root)

    out = [
        '<?xml version="1.0" encoding="UTF-8"?>\n',
        f'<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" '
        f'width="{W:.0f}" height="{H:.0f}" viewBox="0 0 {W:.0f} {H:.0f}">\n',
        f'<rect width="100%" height="100%" fill="#F7F9FC"/>\n',
    ]

    all_nodes: List[Node] = []
    def collect(n: Node):
        all_nodes.append(n)
        for c in n.children: collect(c)
    collect(root)

    # edges first
    for n in all_nodes:
        for ch in n.children:
            out.append(_svg_root_edge(n, ch) if n is root else _svg_edge(n, ch))

    # nodes
    for n in all_nodes:
        out.append(_svg_node(n, is_root=(n is root)))

    out.append('</svg>\n')
    return ''.join(out)

# ─────────────────────── JPG renderer (Pillow) ───────────────────────

def _find_cjk_font() -> Optional[str]:
    candidates = [
        r'C:\Windows\Fonts\msyh.ttc',       # Microsoft YaHei
        r'C:\Windows\Fonts\simhei.ttf',      # SimHei
        r'C:\Windows\Fonts\simsun.ttc',      # SimSun
        '/System/Library/Fonts/PingFang.ttc',              # macOS
        '/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc',  # Linux
        '/usr/share/fonts/truetype/wqy/wqy-microhei.ttc',
    ]
    for p in candidates:
        if os.path.isfile(p):
            return p
    return None


def render_jpg(root: Node, sheet_title: str, scale: float = 2.0) -> bytes:
    """Render mind map to JPEG bytes using Pillow (no SVG conversion needed)."""
    from PIL import Image, ImageDraw, ImageFont

    # Layout (may already be done if called after render_svg, but safe to redo)
    _layout_root(root)
    W, H = _canvas_size(root)
    W_px = int(W * scale);  H_px = int(H * scale)

    font_path = _find_cjk_font()
    fs = int(FONT_SIZE * scale)
    try:
        font      = ImageFont.truetype(font_path, fs) if font_path else ImageFont.load_default()
        font_bold = ImageFont.truetype(font_path, fs) if font_path else font
    except Exception:
        font = font_bold = ImageFont.load_default()

    img  = Image.new('RGB', (W_px, H_px), '#F7F9FC')
    draw = ImageDraw.Draw(img, 'RGBA')

    def s(v: float) -> int:
        return int(v * scale)

    def hex_rgba(color: str, alpha: int = 255):
        """Convert '#RRGGBB' to (R,G,B,A)."""
        color = color.lstrip('#')
        r, g, b = int(color[0:2], 16), int(color[2:4], 16), int(color[4:6], 16)
        return (r, g, b, alpha)

    def rounded_rect(x, y, w, h, r, fill, outline=None, outline_w=1):
        x, y, w, h, r = s(x), s(y), s(w), s(h), int(r * scale)
        x2, y2 = x + w, y + h
        draw.rounded_rectangle([x, y, x2, y2], radius=r,
                                fill=fill, outline=outline, width=outline_w)

    def draw_text_centred(text: str, cx: float, cy_top: float,
                          lines_list: List[str], fnt, color):
        lh = fs + int(4 * scale)
        total = len(lines_list) * lh
        ty = s(cy_top) + (s(cy_top + FONT_SIZE + 4 * len(lines_list)) - s(cy_top) - total) // 2
        # simpler: centre manually
        ty = int(s(cy_top))
        for ln in lines_list:
            bbox = draw.textbbox((0, 0), ln, font=fnt)
            tw = bbox[2] - bbox[0]
            draw.text((s(cx) - tw // 2, ty), ln, font=fnt, fill=color)
            ty += lh

    all_nodes: List[Node] = []
    def collect(n: Node):
        all_nodes.append(n)
        for c in n.children: collect(c)
    collect(root)

    # Draw edges
    for n in all_nodes:
        nc = n._color
        x1 = n.x + n.w;  y1 = n.y + n.h / 2
        for ch in n.children:
            x2 = ch.x;  y2 = ch.y + ch.h / 2
            # simple quadratic bezier approximation via multiple line segments
            pts = []
            steps = 20
            mx = (x1 + x2) / 2
            for t_i in range(steps + 1):
                t = t_i / steps
                # cubic bezier: P0*(1-t)^3 + 3*P1*(1-t)^2*t + 3*P2*(1-t)*t^2 + P3*t^3
                # control points: (x1,y1), (mx,y1), (mx,y2), (x2,y2)
                bx = ((1-t)**3*x1 + 3*(1-t)**2*t*mx +
                       3*(1-t)*t**2*mx + t**3*x2)
                by = ((1-t)**3*y1 + 3*(1-t)**2*t*y1 +
                       3*(1-t)*t**2*y2 + t**3*y2)
                pts.append((int(bx * scale), int(by * scale)))
            ec = hex_rgba(nc, 180)
            draw.line(pts, fill=ec, width=int(1.8 * scale))

    # Draw nodes
    for n in all_nodes:
        lines = _wrap(n.title)
        lh    = fs + int(4 * scale)
        is_root = (n is root)

        if is_root:
            cx = n.x + ROOT_R;  cy = n.y + ROOT_R
            r  = int(ROOT_R * scale)
            scx, scy = s(cx), s(cy)
            # shadow
            draw.ellipse([scx - r + s(2), scy - r + s(3),
                          scx + r + s(2), scy + r + s(3)],
                         fill=(0, 0, 0, 30))
            draw.ellipse([scx - r, scy - r, scx + r, scy + r],
                         fill=hex_rgba(ROOT_FILL), outline=(255, 255, 255, 255),
                         width=int(2.5 * scale))
            total_h = len(lines) * lh
            ty = scy - total_h // 2
            for ln in lines:
                bbox = draw.textbbox((0, 0), ln, font=font_bold)
                tw = bbox[2] - bbox[0]
                draw.text((scx - tw // 2, ty), ln, font=font_bold, fill='white')
                ty += lh
        else:
            x, y, w, h = n.x, n.y, n.w, n.h
            color = n._color
            depth = n.depth
            fill_color = (color if depth == 1
                          else ('#E8F1FB' if n.children else '#F0F7FF'))
            text_color = 'white' if depth == 1 else '#1A2A3A'
            fnt = font_bold if depth == 1 else font

            # shadow
            rounded_rect(x + 2, y + 2, w, h, 6,
                         fill=(0, 0, 0, 20))
            # box
            rounded_rect(x, y, w, h, 6,
                         fill=hex_rgba(fill_color) if fill_color.startswith('#') else fill_color,
                         outline=hex_rgba(color), outline_w=int(1.5 * scale))

            total_h = len(lines) * lh
            ty = s(y) + (s(h) - total_h) // 2
            for ln in lines:
                bbox = draw.textbbox((0, 0), ln, font=fnt)
                tw = bbox[2] - bbox[0]
                draw.text((s(x + w / 2) - tw // 2, ty), ln,
                          font=fnt, fill=text_color)
                ty += lh

    buf = io.BytesIO()
    img.convert('RGB').save(buf, 'JPEG', quality=92)
    return buf.getvalue()


def render_png(root: Node, sheet_title: str, scale: float = 2.0) -> bytes:
    """Render mind map to PNG bytes (lossless, transparent background supported)."""
    from PIL import Image, ImageDraw, ImageFont

    _layout_root(root)
    W, H = _canvas_size(root)
    W_px = int(W * scale);  H_px = int(H * scale)

    font_path = _find_cjk_font()
    fs = int(FONT_SIZE * scale)
    try:
        font      = ImageFont.truetype(font_path, fs) if font_path else ImageFont.load_default()
        font_bold = ImageFont.truetype(font_path, fs) if font_path else font
    except Exception:
        font = font_bold = ImageFont.load_default()

    img  = Image.new('RGBA', (W_px, H_px), '#F7F9FC')
    draw = ImageDraw.Draw(img, 'RGBA')

    def s(v: float) -> int:
        return int(v * scale)

    def hex_rgba(color: str, alpha: int = 255):
        color = color.lstrip('#')
        r, g, b = int(color[0:2], 16), int(color[2:4], 16), int(color[4:6], 16)
        return (r, g, b, alpha)

    def rounded_rect(x, y, w, h, r, fill, outline=None, outline_w=1):
        x, y, w, h, r = s(x), s(y), s(w), s(h), int(r * scale)
        draw.rounded_rectangle([x, y, x + w, y + h], radius=r,
                                fill=fill, outline=outline, width=outline_w)

    all_nodes: List[Node] = []
    def collect(n: Node):
        all_nodes.append(n)
        for c in n.children: collect(c)
    collect(root)

    # Draw edges
    for n in all_nodes:
        nc = n._color
        x1 = n.x + n.w;  y1 = n.y + n.h / 2
        for ch in n.children:
            x2 = ch.x;  y2 = ch.y + ch.h / 2
            pts = []
            steps = 20
            mx = (x1 + x2) / 2
            for t_i in range(steps + 1):
                t = t_i / steps
                bx = (1-t)**3*x1 + 3*(1-t)**2*t*mx + 3*(1-t)*t**2*mx + t**3*x2
                by = (1-t)**3*y1 + 3*(1-t)**2*t*y1 + 3*(1-t)*t**2*y2 + t**3*y2
                pts.append((int(bx * scale), int(by * scale)))
            draw.line(pts, fill=hex_rgba(nc, 180), width=int(1.8 * scale))

    # Draw nodes
    for n in all_nodes:
        lines = _wrap(n.title)
        lh    = fs + int(4 * scale)
        is_root = (n is root)

        if is_root:
            cx = n.x + ROOT_R;  cy = n.y + ROOT_R
            r  = int(ROOT_R * scale)
            scx, scy = s(cx), s(cy)
            draw.ellipse([scx - r + s(2), scy - r + s(3),
                          scx + r + s(2), scy + r + s(3)],
                         fill=(0, 0, 0, 30))
            draw.ellipse([scx - r, scy - r, scx + r, scy + r],
                         fill=hex_rgba(ROOT_FILL), outline=(255, 255, 255, 255),
                         width=int(2.5 * scale))
            total_h = len(lines) * lh
            ty = scy - total_h // 2
            for ln in lines:
                bbox = draw.textbbox((0, 0), ln, font=font_bold)
                tw = bbox[2] - bbox[0]
                draw.text((scx - tw // 2, ty), ln, font=font_bold, fill='white')
                ty += lh
        else:
            x, y, w, h = n.x, n.y, n.w, n.h
            color = n._color
            depth = n.depth
            fill_color = (color if depth == 1
                          else ('#E8F1FB' if n.children else '#F0F7FF'))
            text_color = 'white' if depth == 1 else '#1A2A3A'
            fnt = font_bold if depth == 1 else font

            rounded_rect(x + 2, y + 2, w, h, 6, fill=(0, 0, 0, 20))
            rounded_rect(x, y, w, h, 6,
                         fill=hex_rgba(fill_color) if fill_color.startswith('#') else fill_color,
                         outline=hex_rgba(color), outline_w=int(1.5 * scale))

            total_h = len(lines) * lh
            ty = s(y) + (s(h) - total_h) // 2
            for ln in lines:
                bbox = draw.textbbox((0, 0), ln, font=fnt)
                tw = bbox[2] - bbox[0]
                draw.text((s(x + w / 2) - tw // 2, ty), ln,
                          font=fnt, fill=text_color)
                ty += lh

    buf = io.BytesIO()
    img.save(buf, 'PNG', optimize=True)
    return buf.getvalue()

# ─────────────────────── Public API ──────────────────────────────────

def convert_xmind_to_images(input_path: str,
                             output_prefix: str,
                             formats: tuple = ('svg', 'jpg'),
                             max_depth: Optional[int] = None) -> List[str]:
    if not os.path.exists(input_path):
        raise FileNotFoundError(f"Input not found: {input_path}")

    sheets = _load_sheets(input_path, max_depth)
    produced = []
    multi = len(sheets) > 1
    fmts  = [f.lower() for f in formats]

    for i, (title, root) in enumerate(sheets, 1):
        base = f"{output_prefix}_{i}" if multi else output_prefix
        _layout_root(root)  # layout once, reused by both renderers

        if 'svg' in fmts:
            svg_path = base + '.svg'
            with open(svg_path, 'w', encoding='utf-8') as f:
                f.write(render_svg(root, title))
            produced.append(svg_path)
            print(f"  -> {svg_path}")

        if 'jpg' in fmts or 'jpeg' in fmts:
            jpg_path = base + '.jpg'
            jpg_bytes = render_jpg(root, title)
            with open(jpg_path, 'wb') as f:
                f.write(jpg_bytes)
            produced.append(jpg_path)
            print(f"  -> {jpg_path}")

        if 'png' in fmts:
            png_path = base + '.png'
            png_bytes = render_png(root, title)
            with open(png_path, 'wb') as f:
                f.write(png_bytes)
            produced.append(png_path)
            print(f"  -> {png_path}")

    return produced

# ─────────────────────── CLI ─────────────────────────────────────────

# def main():
#     parser = argparse.ArgumentParser(description='Convert XMind to SVG/JPG/PNG images')
#     parser.add_argument('input', help='Path to .xmind file')
#     parser.add_argument('-o', '--output', default=None,
#                         help='Output file prefix (default: input stem)')
#     parser.add_argument('--format', nargs='+', default=['svg', 'jpg'],
#                         metavar='FMT', help='Output formats: svg jpg png (default: svg jpg)')
#     parser.add_argument('--max-depth', type=int, default=None,
#                         help='Max hierarchy depth to render')
#     args = parser.parse_args()

#     prefix = args.output or os.path.splitext(args.input)[0]
#     print(f"Converting {args.input} ...")
#     try:
#         convert_xmind_to_images(args.input, prefix, tuple(args.format), args.max_depth)
#     except Exception as e:
#         print(f"Error: {e}", file=sys.stderr)
#         sys.exit(1)

# if __name__ == '__main__':
#     main()
