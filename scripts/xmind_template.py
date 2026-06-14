#!/usr/bin/env python3
"""
xmind_template.py — Reusable XMind generation template for test case mind maps.

HOW TO USE:
  1. Copy this file to your working directory as gen_cases_xmind.py
  2. Replace the ROOT_CHILDREN list with your actual test case tree
  3. Update PRODUCT_NAME and OUTPUT_PATH
  4. Run: python gen_cases_xmind.py

No extra dependencies — uses only Python stdlib.
"""

import zipfile, json, uuid, struct, zlib, os, sys

# ── Configuration ─────────────────────────────────────────────────────────────
PRODUCT_NAME = '产品名称'                 # ← change this
OUTPUT_PATH  = './test_cases.xmind'       # ← change this

# ── Node builder helpers ──────────────────────────────────────────────────────
def mid():
    return 'topic-' + uuid.uuid4().hex[:16]

def t(title, children=None):
    """Create an XMind topic node."""
    node = {'id': mid(), 'class': 'topic', 'title': title}
    if children:
        node['children'] = {'attached': children}
    return node

# ── Minimal PNG (1×1 white pixel) for thumbnail ───────────────────────────────
def _png():
    def c(n, d):
        b = n + d
        return struct.pack('>I', len(d)) + b + struct.pack('>I', zlib.crc32(b) & 0xffffffff)
    return (b'\x89PNG\r\n\x1a\n'
            + c(b'IHDR', struct.pack('>IIBBBBB', 1, 1, 8, 2, 0, 0, 0))
            + c(b'IDAT', zlib.compress(b'\x00\xff\xff\xff'))
            + c(b'IEND', b''))

# ── Test case tree ─────────────────────────────────────────────────────────────
# Build your hierarchy here using t() calls.
# Each t(title) is a leaf (test case); t(title, [children]) is a group.
#
# Example structure:
#   ROOT_CHILDREN = [
#       t('列表页', [
#           t('筛选功能', [
#               t('输入关键词后列表只展示标题含该关键词的活动'),
#               t('清空关键词后恢复全量列表'),
#           ]),
#       ]),
#   ]
ROOT_CHILDREN = [
    # ← insert your modules here
]

# ── Assemble XMind package ────────────────────────────────────────────────────
def build():
    root = t(f'{PRODUCT_NAME} - 测试用例', ROOT_CHILDREN)
    root['structureClass'] = 'org.xmind.ui.logic.right'

    sheet = {
        'id': 'sheet-' + uuid.uuid4().hex[:16],
        'revisionId': str(uuid.uuid4()),
        'class': 'sheet',
        'rootTopic': root,
        'title': f'{PRODUCT_NAME}测试用例',
        'extensions': [],
    }
    metadata = {
        'dataStructureVersion': '2',
        'layoutEngineVersion': '3',
        'creator': {'name': 'gen-testcases-skill', 'version': '1.0'},
    }
    manifest = {
        'file-entries': {
            'content.json': {},
            'metadata.json': {},
            'Thumbnails/thumbnail.png': {},
        }
    }

    with zipfile.ZipFile(OUTPUT_PATH, 'w', zipfile.ZIP_DEFLATED) as zf:
        zf.writestr('content.json',          json.dumps([sheet],   ensure_ascii=False, indent=2))
        zf.writestr('metadata.json',          json.dumps(metadata, ensure_ascii=False))
        zf.writestr('manifest.json',          json.dumps(manifest, ensure_ascii=False))
        zf.writestr('Thumbnails/thumbnail.png', _png())

    # Stats
    def stats(node, depth=0):
        ch = node.get('children', {}).get('attached', [])
        if not ch:
            return 1, 1, depth
        total, leaves, max_d = 1, 0, depth
        for c in ch:
            t2, l2, d2 = stats(c, depth + 1)
            total += t2; leaves += l2; max_d = max(max_d, d2)
        return total, leaves, max_d

    with zipfile.ZipFile(OUTPUT_PATH) as z:
        data = json.loads(z.read('content.json').decode('utf-8'))
    total, leaves, max_depth = stats(data[0]['rootTopic'])

    sys.stdout.buffer.write((
        f'✓ 已生成：{OUTPUT_PATH}\n'
        f'  大小：{os.path.getsize(OUTPUT_PATH)} bytes\n'
        f'  节点总数：{total}\n'
        f'  叶子用例数：{leaves}\n'
        f'  最大深度：{max_depth} 层\n'
    ).encode('utf-8'))

if __name__ == '__main__':
    build()
