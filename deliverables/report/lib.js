// OracleResilience — small helper layer over docx-js for the technical report.
const fs = require("fs");
const path = require("path");
const {
  Paragraph, TextRun, HeadingLevel, AlignmentType, Table, TableRow, TableCell, WidthType,
  ShadingType, BorderStyle, ImageRun, PageBreak, LevelFormat,
} = require("docx");

const FONT = "Calibri";
const MONO = "Consolas";
const NAVY = "1F3A5F";
const TEAL = "2A9D8F";
const LIGHT = "EEF2F7";
const CONTENT_W = 9026; // A4 width 11906 - 2 x 1440 margins

let figNo = 0;
let tabNo = 0;

// inline markup: **bold**, `code`, *italic*
function runs(text, base = {}) {
  const out = [];
  const re = /(\*\*[^*]+\*\*|`[^`]+`|\*[^*]+\*)/g;
  let last = 0, m;
  while ((m = re.exec(text)) !== null) {
    if (m.index > last) out.push(new TextRun({ text: text.slice(last, m.index), ...base }));
    const t = m[0];
    if (t.startsWith("**")) out.push(new TextRun({ text: t.slice(2, -2), bold: true, ...base }));
    else if (t.startsWith("`")) out.push(new TextRun({ text: t.slice(1, -1), font: MONO, size: 19, color: "7A2E1D", ...base }));
    else out.push(new TextRun({ text: t.slice(1, -1), italics: true, ...base }));
    last = m.index + t.length;
  }
  if (last < text.length) out.push(new TextRun({ text: text.slice(last), ...base }));
  return out;
}

const P = (text, opts = {}) => new Paragraph({
  children: runs(text), spacing: { after: 120, line: 288 }, alignment: AlignmentType.JUSTIFIED, ...opts,
});
const H1 = (text) => new Paragraph({ heading: HeadingLevel.HEADING_1, children: [new TextRun(text)], pageBreakBefore: true });
const H2 = (text) => new Paragraph({ heading: HeadingLevel.HEADING_2, children: [new TextRun(text)] });
const H3 = (text) => new Paragraph({ heading: HeadingLevel.HEADING_3, children: [new TextRun(text)] });
const B = (text, level = 0) => new Paragraph({ children: runs(text), numbering: { reference: "bullets", level }, spacing: { after: 60, line: 276 } });
const N = (text, ref = "numbers") => new Paragraph({ children: runs(text), numbering: { reference: ref, level: 0 }, spacing: { after: 60, line: 276 } });
const BR = () => new Paragraph({ children: [new PageBreak()] });

function caption(kind, text) {
  const n = kind === "Figure" ? ++figNo : ++tabNo;
  return new Paragraph({
    alignment: AlignmentType.CENTER, spacing: { before: 60, after: 200 },
    children: [new TextRun({ text: `${kind} ${n}. `, bold: true, size: 19, color: NAVY }), new TextRun({ text, italics: true, size: 19 })],
  });
}

function FIG(file, widthPx, text) {
  const buf = fs.readFileSync(file);
  const w = buf.readUInt32BE(16), h = buf.readUInt32BE(20);
  const width = widthPx, height = Math.round((h / w) * widthPx);
  return [
    new Paragraph({ alignment: AlignmentType.CENTER, spacing: { before: 120, after: 0 }, keepNext: true,
      children: [new ImageRun({ type: "png", data: buf, transformation: { width, height },
        altText: { title: text, description: text, name: path.basename(file) } })] }),
    caption("Figure", text),
  ];
}

const border = { style: BorderStyle.SINGLE, size: 4, color: "B8C2D0" };
const borders = { top: border, bottom: border, left: border, right: border };

// T(headers, rows, widthsRatio, captionText)
function T(headers, rows, ratios, text, opts = {}) {
  const total = ratios.reduce((a, b) => a + b, 0);
  const widths = ratios.map((r) => Math.floor((r / total) * CONTENT_W));
  widths[widths.length - 1] += CONTENT_W - widths.reduce((a, b) => a + b, 0);
  const size = opts.size || 18;
  const cell = (txt, i, head, shade) => new TableCell({
    borders, width: { size: widths[i], type: WidthType.DXA },
    shading: { fill: head ? NAVY : shade ? LIGHT : "FFFFFF", type: ShadingType.CLEAR, color: "auto" },
    margins: { top: 50, bottom: 50, left: 90, right: 90 },
    children: String(txt).split("\n").map((line) => new Paragraph({ spacing: { after: 0, line: 252 },
      children: runs(line, head ? { bold: true, color: "FFFFFF", size } : { size }) })),
  });
  const table = new Table({
    width: { size: CONTENT_W, type: WidthType.DXA }, columnWidths: widths,
    rows: [new TableRow({ tableHeader: true, children: headers.map((h, i) => cell(h, i, true)) }),
      ...rows.map((r, ri) => new TableRow({ cantSplit: true, children: r.map((c, i) => cell(c, i, false, ri % 2 === 1)) }))],
  });
  return text ? [table, caption("Table", text)] : [table, new Paragraph({ spacing: { after: 120 }, children: [] })];
}

function CODE(text, title) {
  const lines = text.replace(/\s+$/, "").split("\n");
  const out = [];
  if (title) out.push(new Paragraph({ spacing: { before: 120, after: 0 }, keepNext: true,
    children: [new TextRun({ text: title, bold: true, size: 17, color: TEAL })] }));
  lines.forEach((l, i) => out.push(new Paragraph({
    shading: { fill: "F6F8FA", type: ShadingType.CLEAR, color: "auto" },
    border: { left: { style: BorderStyle.SINGLE, size: 12, color: TEAL, space: 6 } },
    spacing: { after: 0, before: i === 0 && !title ? 120 : 0, line: 240 }, keepLines: true, keepNext: i < lines.length - 1,
    indent: { left: 120 },
    children: [new TextRun({ text: l || " ", font: MONO, size: 16 })],
  })));
  out.push(new Paragraph({ spacing: { after: 120 }, children: [] }));
  return out;
}

const numbering = {
  config: [
    { reference: "bullets", levels: [
      { level: 0, format: LevelFormat.BULLET, text: "•", alignment: AlignmentType.LEFT, style: { paragraph: { indent: { left: 540, hanging: 270 } } } },
      { level: 1, format: LevelFormat.BULLET, text: "–", alignment: AlignmentType.LEFT, style: { paragraph: { indent: { left: 1000, hanging: 270 } } } }] },
    ...["numbers", "n2", "n3", "n4", "n5", "n6"].map((r) => ({ reference: r, levels: [
      { level: 0, format: LevelFormat.DECIMAL, text: "%1.", alignment: AlignmentType.LEFT, style: { paragraph: { indent: { left: 540, hanging: 300 } } } }] })),
  ],
};

const styles = {
  default: { document: { run: { font: FONT, size: 22 } } },
  paragraphStyles: [
    { id: "Heading1", name: "Heading 1", basedOn: "Normal", next: "Normal", quickFormat: true,
      run: { size: 34, bold: true, font: FONT, color: NAVY }, paragraph: { spacing: { before: 0, after: 240 }, keepNext: true, outlineLevel: 0 } },
    { id: "Heading2", name: "Heading 2", basedOn: "Normal", next: "Normal", quickFormat: true,
      run: { size: 27, bold: true, font: FONT, color: NAVY }, paragraph: { spacing: { before: 300, after: 120 }, keepNext: true, outlineLevel: 1 } },
    { id: "Heading3", name: "Heading 3", basedOn: "Normal", next: "Normal", quickFormat: true,
      run: { size: 23, bold: true, font: FONT, color: TEAL }, paragraph: { spacing: { before: 200, after: 80 }, keepNext: true, outlineLevel: 2 } },
  ],
};

module.exports = { P, H1, H2, H3, B, N, BR, FIG, T, CODE, runs, numbering, styles, FONT, NAVY, TEAL, LIGHT, CONTENT_W };
