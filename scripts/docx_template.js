/**
 * docx_template.js — Reusable .docx generation template for test case tables.
 *
 * HOW TO USE:
 *   1. Copy this file to your working directory as gen_cases.js
 *   2. Replace the CASES array with your actual test cases
 *   3. Update PRODUCT_NAME and OUTPUT_PATH
 *   4. Run: node gen_cases.js
 *
 * Requires: npm install docx  (run once in the working directory)
 */

const {
  Document, Packer, Paragraph, TextRun, Table, TableRow, TableCell,
  Header, Footer, AlignmentType, HeadingLevel, BorderStyle,
  WidthType, ShadingType, VerticalAlign, PageNumber,
} = require('docx');
const fs = require('fs');

// ── Configuration ─────────────────────────────────────────────────────────────
const PRODUCT_NAME = '产品名称';          // ← change this
const OUTPUT_PATH  = './test_cases.docx'; // ← change this

// Test cases: [module, sub-feature, test title, expected result]
// Each entry becomes one row in the table.
const CASES = [
  // ['模块', '子功能', '用例标题/操作步骤', '预期结果'],
  // ['列表页', '筛选', '输入关键词，列表仅显示匹配标题', '列表条目均包含关键词'],
];

// ── Style constants ───────────────────────────────────────────────────────────
const COLOR_TITLE  = '1F497D';
const COLOR_HDR_BG = 'D5E8F0';
const COLOR_ALT_BG = 'F2F8FC';
const COLOR_BORDER = 'BDD7EE';
const COLOR_TEXT   = '333333';

// Page: A4 portrait, 0.75-inch margins
const PAGE_W    = 11906;
const PAGE_H    = 16838;
const MARGIN    = 1080;
const CONTENT_W = PAGE_W - MARGIN * 2; // 9746 DXA

// Column widths — must sum to CONTENT_W
const COL = [700, 1150, 1350, 3200, 3346];

// ── Helpers ───────────────────────────────────────────────────────────────────
const bdr = (color = COLOR_BORDER) => ({ style: BorderStyle.SINGLE, size: 4, color });
const allBorders = { top: bdr(), bottom: bdr(), left: bdr(), right: bdr() };

function makeCell(text, colIdx, { bold = false, shade, align = AlignmentType.LEFT } = {}) {
  return new TableCell({
    borders: allBorders,
    width: { size: COL[colIdx], type: WidthType.DXA },
    shading: shade ? { fill: shade, type: ShadingType.CLEAR } : undefined,
    verticalAlign: VerticalAlign.CENTER,
    margins: { top: 60, bottom: 60, left: 100, right: 100 },
    children: [new Paragraph({
      alignment: align,
      children: [new TextRun({ text: String(text), bold, size: 18, color: COLOR_TEXT, font: 'Arial' })],
    })],
  });
}

function headerRow() {
  const labels = ['#', '模块', '子功能', '用例标题/操作步骤', '预期结果'];
  return new TableRow({
    tableHeader: true,
    children: labels.map((t, i) =>
      makeCell(t, i, { bold: true, shade: COLOR_HDR_BG, align: AlignmentType.CENTER })
    ),
  });
}

function dataRow(no, mod, sub, title, expected, isAlt) {
  const shade = isAlt ? COLOR_ALT_BG : undefined;
  return new TableRow({
    children: [
      makeCell(no,       0, { align: AlignmentType.CENTER, shade }),
      makeCell(mod,      1, { shade }),
      makeCell(sub,      2, { shade }),
      makeCell(title,    3, { shade }),
      makeCell(expected, 4, { shade }),
    ],
  });
}

// ── Build document ────────────────────────────────────────────────────────────
function buildDoc() {
  const rows = [headerRow(), ...CASES.map(([m, s, t, e], i) => dataRow(i + 1, m, s, t, e, i % 2 === 1))];

  return new Document({
    styles: {
      default: { document: { run: { font: 'Arial', size: 20 } } },
    },
    sections: [{
      properties: {
        page: {
          size: { width: PAGE_W, height: PAGE_H },
          margin: { top: MARGIN, right: MARGIN, bottom: MARGIN, left: MARGIN },
        },
      },
      headers: {
        default: new Header({ children: [new Paragraph({
          alignment: AlignmentType.RIGHT,
          children: [new TextRun({ text: `${PRODUCT_NAME} · 测试用例`, size: 16, color: '888888', font: 'Arial' })],
        })] }),
      },
      footers: {
        default: new Footer({ children: [new Paragraph({
          alignment: AlignmentType.CENTER,
          children: [
            new TextRun({ text: '第 ', size: 16, color: '888888', font: 'Arial' }),
            new TextRun({ children: [PageNumber.CURRENT], size: 16, color: '888888', font: 'Arial' }),
            new TextRun({ text: ' 页', size: 16, color: '888888', font: 'Arial' }),
          ],
        })] }),
      },
      children: [
        new Paragraph({
          alignment: AlignmentType.CENTER,
          spacing: { after: 120 },
          children: [new TextRun({ text: `${PRODUCT_NAME} · 测试用例`, size: 40, bold: true, color: COLOR_TITLE, font: 'Arial' })],
        }),
        new Paragraph({
          alignment: AlignmentType.CENTER,
          spacing: { after: 320 },
          children: [new TextRun({
            text: `共 ${CASES.length} 条用例   生成日期：${new Date().toISOString().slice(0, 10)}`,
            size: 18, color: '888888', font: 'Arial',
          })],
        }),
        new Table({
          width: { size: CONTENT_W, type: WidthType.DXA },
          columnWidths: COL,
          rows,
        }),
      ],
    }],
  });
}

Packer.toBuffer(buildDoc()).then(buf => {
  fs.writeFileSync(OUTPUT_PATH, buf);
  console.log(`✓ 已生成：${OUTPUT_PATH}（${CASES.length} 条用例）`);
});
