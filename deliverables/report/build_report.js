// OracleResilience — builds the technical report (DOCX) from the real evidence.
// Numbers are read from evidence/ (kpi_summary.json, latest test report), so
// re-running the build after a new evidence run updates every table.
//
// Usage: node deliverables/report/build_report.js  -> deliverables/OracleResilience_Technical_Report.docx
const fs = require("fs");
const path = require("path");
const {
  Document, Packer, Paragraph, TextRun, AlignmentType, Footer, Header, PageNumber, TableOfContents,
  BorderStyle, ImageRun, PositionalTab, PositionalTabAlignment, PositionalTabRelativeTo, PositionalTabLeader,
} = require("docx");
const { P, numbering, styles, NAVY, TEAL, FONT } = require("./lib");

const ROOT = path.resolve(__dirname, "..", "..");
const kpi = JSON.parse(fs.readFileSync(path.join(ROOT, "evidence/metrics/kpi_summary.json")));
const tdir = path.join(ROOT, "evidence/tests");
const tfiles = fs.existsSync(tdir) ? fs.readdirSync(tdir).filter((f) => /^test_report_.*\.json$/.test(f)).sort() : [];
const trows = tfiles.length ? JSON.parse(fs.readFileSync(path.join(tdir, tfiles[tfiles.length - 1]))) : [];
const ctx = { root: ROOT, kpi, tests: { rows: trows, total: trows.length, passed: trows.filter((t) => t.status === "PASS").length } };

const line = (text, opts = {}) => new Paragraph({ alignment: AlignmentType.CENTER, spacing: { after: opts.after ?? 80 },
  children: [new TextRun({ text, font: FONT, size: opts.size || 24, bold: opts.bold, color: opts.color, italics: opts.italics })] });

const rule = () => new Paragraph({ border: { bottom: { style: BorderStyle.SINGLE, size: 12, color: TEAL, space: 1 } }, spacing: { after: 200 }, children: [] });

const archPng = fs.readFileSync(path.join(ROOT, "docs/figures/architecture_overview.png"));
const cover = [
  line("Université Sultan Moulay Slimane", { size: 28, bold: true, color: NAVY }),
  line("Faculté Polydisciplinaire de Khouribga", { size: 24 }),
  line("Département de Mathématiques & Informatique", { size: 22 }),
  line("Master Systèmes d'Information et Intelligence Artificielle (S2IA)", { size: 22, after: 400 }),
  line("Module: Oracle Database Administration", { size: 22, italics: true, after: 300 }),
  rule(),
  line("Design and Automation of an Oracle Database", { size: 40, bold: true, color: NAVY, after: 40 }),
  line("Backup and Recovery Solution Using RMAN", { size: 40, bold: true, color: NAVY, after: 120 }),
  line("OracleResilience: an engineering assignment for an insurance company", { size: 24, italics: true, color: TEAL, after: 120 }),
  rule(),
  new Paragraph({ alignment: AlignmentType.CENTER, spacing: { before: 120, after: 200 },
    children: [new ImageRun({ type: "png", data: archPng, transformation: { width: 300, height: Math.round(300 * 2678 / 2548) },
      altText: { title: "Architecture", description: "Architecture overview", name: "arch" } })] }),
  line("Technical Report — Project 02", { size: 24, bold: true, after: 200 }),
  line("Prepared by: Khalid Morjan · Anas Lahraoui", { size: 24 }),
  line("Supervised by: Prof. Youness Khourdifi", { size: 24 }),
  line("Academic year 2026/2027", { size: 24 }),
];

// Static TOC (page numbers measured on the rendered PDF by make_report.sh,
// so it is correct in the PDF without a Word field update).
const tocFile = path.join(__dirname, "toc.json");
const tocEntries = fs.existsSync(tocFile) ? JSON.parse(fs.readFileSync(tocFile)) : [];
const toc = [
  new Paragraph({ children: [new TextRun({ text: "Table of Contents", bold: true, size: 34, color: NAVY, font: FONT })], spacing: { after: 240 }, pageBreakBefore: true }),
  ...tocEntries.map((e) => new Paragraph({
    spacing: { after: e.level === 1 ? 60 : 20, before: e.level === 1 ? 100 : 0 }, indent: { left: e.level === 1 ? 0 : 400 },
    children: [new TextRun({ text: e.title, bold: e.level === 1, size: e.level === 1 ? 22 : 20, font: FONT }),
      new TextRun({ children: [new PositionalTab({ alignment: PositionalTabAlignment.RIGHT, relativeTo: PositionalTabRelativeTo.MARGIN, leader: PositionalTabLeader.DOT }), String(e.page)], size: 20, font: FONT })],
  })),
];

const body = [...require("./content1")(ctx), ...require("./content2")(ctx)];

const doc = new Document({
  creator: "Khalid Morjan", title: "OracleResilience — Technical Report", description: "Project 02: RMAN backup and recovery",
  styles, numbering, features: { updateFields: true },
  sections: [
    { properties: { page: { margin: { top: 1440, bottom: 1440, left: 1440, right: 1440 } } }, children: cover },
    {
      properties: { page: { margin: { top: 1440, bottom: 1300, left: 1440, right: 1440 } } },
      headers: { default: new Header({ children: [new Paragraph({ alignment: AlignmentType.RIGHT,
        children: [new TextRun({ text: "OracleResilience — RMAN Backup & Recovery", size: 16, color: "8D99AE", font: FONT })] })] }) },
      footers: { default: new Footer({ children: [new Paragraph({ alignment: AlignmentType.CENTER,
        children: [new TextRun({ text: "Khalid Morjan · Master S2IA · Oracle DBA      ", size: 16, color: "8D99AE", font: FONT }),
          new TextRun({ children: [PageNumber.CURRENT], size: 18, color: NAVY, font: FONT })] })] }) },
      children: [...toc, ...body],
    },
  ],
});

const out = path.join(ROOT, "deliverables", "OracleResilience_Technical_Report.docx");
Packer.toBuffer(doc).then((buf) => { fs.writeFileSync(out, buf); console.log("written", out); });
