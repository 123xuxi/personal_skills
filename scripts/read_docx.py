#!/usr/bin/env python3
"""
read_docx.py — Extract plain text from a .docx file.
Usage: python read_docx.py <file.docx>
Outputs UTF-8 text to stdout.
"""
import sys
import zipfile
import xml.etree.ElementTree as ET

def extract_text(docx_path):
    ns = '{http://schemas.openxmlformats.org/wordprocessingml/2006/main}'
    with zipfile.ZipFile(docx_path) as z:
        with z.open('word/document.xml') as f:
            tree = ET.parse(f)
    root = tree.getroot()
    lines = []
    for para in root.iter(f'{ns}p'):
        texts = [t.text or '' for t in para.iter(f'{ns}t')]
        line = ''.join(texts).strip()
        if line:
            lines.append(line)
    return '\n'.join(lines)

if __name__ == '__main__':
    if len(sys.argv) < 2:
        print('Usage: python read_docx.py <file.docx>', file=sys.stderr)
        sys.exit(1)
    print(extract_text(sys.argv[1]))
