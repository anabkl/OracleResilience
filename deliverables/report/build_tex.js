// OracleResilience — builds the technical report in LaTeX (same content and
// evidence as the DOCX build), in the layout of the team's previous LaTeX
// reports (article, Latin Modern, booktabs, header module / project).
//
// Usage: node deliverables/report/build_tex.js  -> deliverables/report/tex/OracleResilience_Technical_Report.tex
//        then: cd deliverables/report/tex && latexmk -pdf OracleResilience_Technical_Report.tex
const fs = require("fs");
const path = require("path");

// content1/content2 require("./lib"): give them the LaTeX helpers instead.
const texlib = require("./lib_tex");
require.cache[require.resolve("./lib")] = { id: "lib", filename: require.resolve("./lib"), loaded: true, exports: texlib };
const { runs, esc, strip } = texlib;

const ROOT = path.resolve(__dirname, "..", "..");
const kpi = JSON.parse(fs.readFileSync(path.join(ROOT, "evidence/metrics/kpi_summary.json")));
const tdir = path.join(ROOT, "evidence/tests");
const tfiles = fs.existsSync(tdir) ? fs.readdirSync(tdir).filter((f) => /^test_report_.*\.json$/.test(f)).sort() : [];
const trows = tfiles.length ? JSON.parse(fs.readFileSync(path.join(tdir, tfiles[tfiles.length - 1]))) : [];
const dsf = path.join(ROOT, "evidence/metrics/dataset_profile.json");
const ds = fs.existsSync(dsf) ? JSON.parse(fs.readFileSync(dsf)) : {};
const ctx = { root: ROOT, kpi, ds, settlements: ds.counts?.settlements?.toLocaleString("en-US"), tests: { rows: trows, total: trows.length, passed: trows.filter((t) => t.status === "PASS").length } };

const blocks = [...require("./content1")(ctx), ...require("./content2")(ctx)].flat(Infinity);

const LABELS = { "Technology Assessment and Justification": "sec:tech", "Discussion and Future Improvements": "sec:discussion",
  "Challenges Encountered and Solutions": "sec:challenges", "Testing and Validation": "sec:tests", "Performance and Reliability Evaluation": "sec:perf",
  "System Design and Architecture": "sec:design", "Requirements Analysis and Project Specifications": "sec:req", "Implementation Environment": "sec:env",
  "Solution Implementation": "sec:impl", "Practical Usage Examples": "sec:usage" };
// ------------------------------------------------------------ assemble body
let abstract = "", body = "", inAbstract = false, appendix = false;
const series = new Set();
for (let i = 0; i < blocks.length; i++) {
  const b = blocks[i];
  let out = "";
  if (b.k === "H1") {
    inAbstract = b.title === "Abstract";
    if (inAbstract) continue;
    if (/References$/.test(b.title)) { out = "\n\\phantomsection\\addcontentsline{toc}{section}{References}\n"; if (inAbstract) continue; body += out; continue; }
    if (/^4\. Technology/.test(b.title)) body += "\n\\input{theory}\n";
    if (b.title === "Appendices") { appendix = true; out = "\\clearpage\n\\appendix\n"; }
    else out = `\n\\section{${runs(strip(b.title))}}${LABELS[strip(b.title)] ? `\\label{${LABELS[strip(b.title)]}}` : ""}\n`;
  } else if (b.k === "H2") {
    out = appendix ? `\n\\section{${runs(b.title.replace(/^Appendix [A-Z]\s*[—-]\s*/, ""))}}\n` : `\n\\subsection{${runs(strip(b.title))}}\n`;
  } else if (b.k === "H3") {
    out = `\n\\subsubsection{${runs(b.title)}}\n`;
  } else if (b.k === "B") {
    // consecutive bullets (with nesting) form one itemize
    out = "\\begin{itemize}\n"; let lvl = 0;
    while (i < blocks.length && blocks[i].k === "B") {
      const L = blocks[i].level;
      while (lvl < L) { out += "\\begin{itemize}\n"; lvl++; }
      while (lvl > L) { out += "\\end{itemize}\n"; lvl--; }
      out += `\\item ${blocks[i].tex}\n`; i++;
    }
    while (lvl > 0) { out += "\\end{itemize}\n"; lvl--; }
    out += "\\end{itemize}\n"; i--;
  } else if (b.k === "N") {
    const ref = b.ref.replace(/[^a-zA-Z]/g, "") || "numbers";
    const opt = series.has(ref) ? `[resume*=${ref}]` : `[series=${ref}]`; series.add(ref);
    out = `\\begin{enumerate}${opt}\n`;
    while (i < blocks.length && blocks[i].k === "N" && blocks[i].ref === b.ref) { out += `\\item ${blocks[i].tex}\n`; i++; }
    out += "\\end{enumerate}\n"; i--;
  } else if (b.k === "REF") {
    out = "\\begin{thebibliography}{99}\n";
    while (i < blocks.length && blocks[i].k === "REF") { out += `\\bibitem{${blocks[i].key}} ${blocks[i].tex}\n`; i++; }
    out += "\\end{thebibliography}\n"; i--;
  } else out = b.tex + "\n";
  if (inAbstract) abstract += out; else body += out;
}

// ------------------------------------------------------------ document
const doc = String.raw`\documentclass[11pt,a4paper]{article}
\usepackage[utf8]{inputenc}
\usepackage[T1]{fontenc}
\usepackage{lmodern}
\usepackage[english]{babel}
\usepackage[a4paper,top=2.5cm,bottom=2.5cm,left=2.5cm,right=2.5cm,headheight=14pt]{geometry}
\usepackage{microtype}
\usepackage{amsmath,amssymb}
\usepackage{graphicx}
\usepackage{float}
\usepackage{booktabs}
\usepackage{xltabular}
\usepackage{array}
\usepackage[table]{xcolor}
\usepackage{enumitem}
\usepackage{fancyhdr}
\usepackage[font=small,labelfont=bf,labelsep=endash]{caption}
\usepackage{listings}
\usepackage{newunicodechar}
\usepackage{tikz}
\usepackage{adjustbox}
\usetikzlibrary{arrows.meta,positioning,decorations.pathreplacing,calc,shapes.geometric}
\usepackage[most]{tcolorbox}
\usepackage{amsthm}
\usepackage{siunitx}
\sisetup{group-separator={,},group-minimum-digits=4}
\theoremstyle{definition}
\newtheorem{definition}{Definition}
\theoremstyle{plain}
\newtheorem{property}{Property}
\newtcolorbox{interpbox}[1][Interpretation]{enhanced,breakable,colback=blue!4,colframe=blue!55!black,fonttitle=\bfseries\small,title={#1},boxrule=0.6pt,arc=2pt,left=6pt,right=6pt,top=4pt,bottom=4pt}
\newtcolorbox{warningbox}[1][Point of vigilance]{enhanced,breakable,colback=orange!6,colframe=orange!80!black,fonttitle=\bfseries\small,title={#1},boxrule=0.6pt,arc=2pt,left=6pt,right=6pt,top=4pt,bottom=4pt}
\newtcolorbox{keybox}[1][Key idea]{enhanced,breakable,colback=green!5,colframe=green!45!black,fonttitle=\bfseries\small,title={#1},boxrule=0.6pt,arc=2pt,left=6pt,right=6pt,top=4pt,bottom=4pt}
\usepackage{hyperref}
\graphicspath{{../../../docs/figures/}}

\newunicodechar{≤}{\ensuremath{\leq}}
\newunicodechar{≥}{\ensuremath{\geq}}
\newunicodechar{→}{\ensuremath{\rightarrow}}
\newunicodechar{…}{\ldots}
\newunicodechar{✓}{\ensuremath{\checkmark}}
\newunicodechar{×}{\ensuremath{\times}}
\newunicodechar{Δ}{\ensuremath{\Delta}}

\setlength{\parindent}{1.5em}
\setlength{\parskip}{3pt}
\setlist[itemize,1]{label=---}
\setlist[itemize,2]{label=--}
\setlist{itemsep=1pt,topsep=3pt}
\sloppy

\definecolor{codebg}{RGB}{246,247,249}
\definecolor{codeframe}{RGB}{190,196,204}
\lstset{basicstyle=\ttfamily\footnotesize, backgroundcolor=\color{codebg}, frame=single, rulecolor=\color{codeframe},
  breaklines=true, breakatwhitespace=false, columns=fullflexible, keepspaces=true, xleftmargin=4pt, xrightmargin=4pt,
  aboveskip=8pt, belowskip=6pt, showstringspaces=false, upquote=true, extendedchars=true,
  postbreak=\mbox{\textcolor{gray}{$\hookrightarrow$}\space},
  literate={→}{{$\rightarrow$}}1 {≤}{{$\leq$}}1 {≥}{{$\geq$}}1 {–}{{--}}1 {—}{{---}}1 {…}{{...}}1 {·}{{$\cdot$}}1 {✓}{{$\checkmark$}}1
    {é}{{\'e}}1 {è}{{\`e}}1 {à}{{\`a}}1 {✔}{{$\checkmark$}}1 {✘}{{x}}1 {×}{{$\times$}}1}

\pagestyle{fancy}
\fancyhf{}
\fancyhead[L]{\small Oracle Database Administration}
\fancyhead[R]{\small Project 02: RMAN Backup \& Recovery}
\fancyfoot[C]{\thepage}
\renewcommand{\headrulewidth}{0.4pt}

\hypersetup{pdftitle={OracleResilience: Oracle Backup and Recovery with RMAN}, pdfauthor={Khalid Morjan, Anas Lahraoui}}

\begin{document}

% ------------------------------------------------------------ cover
\begin{titlepage}
\centering
{\textsc{Université Sultan Moulay Slimane}\\
\textsc{Faculté Polydisciplinaire de Khouribga}\\
\textsc{Département de Mathématiques \& Informatique}\par}
\vspace{1.6cm}
{\large Oracle Database Administration\par}
\vspace{1.2cm}
\rule{\linewidth}{0.6pt}\\[0.45cm]
{\LARGE\bfseries Design and Automation of an Oracle Database\\[2pt] Backup and Recovery Solution Using RMAN\par}
\vspace{0.3cm}
\rule{\linewidth}{0.6pt}\\[0.7cm]
{OracleResilience: an engineering assignment for an insurance company\\
Project 02 --- Technical report\par}
\vspace{0.5cm}
\includegraphics[width=0.34\linewidth]{${path.join(ROOT, "docs/figures/architecture_overview.png")}}\par
\vspace{0.8cm}
{Carried out by:\\[2pt] {\large\bfseries Khalid MORJAN \quad \& \quad Anas LAHRAOUI}\par}
\vspace{0.8cm}
{Supervised by: \textbf{Pr. Youness KHOURDIFI}\par}
\vfill
{\color{blue} Filière d'excellence\\ Master Systèmes d'Information\\ \& Intelligence Artificielle (S2IA)\par}
\vspace{0.6cm}
{\bfseries FPK -- 2026--2027\par}
\end{titlepage}

% ------------------------------------------------------------ abstract
\begin{center}\textbf{Abstract}\end{center}
{\small
${abstract}
}
\clearpage
\tableofcontents
\clearpage
\listoffigures
\listoftables
\clearpage

${body}

\end{document}
`;

const outDir = path.join(__dirname, "tex");
fs.mkdirSync(outDir, { recursive: true });
const out = path.join(outDir, "OracleResilience_Technical_Report.tex");
// figures are referenced relative to the tex folder (portable repo build)
fs.writeFileSync(out, doc.split(path.join(ROOT, "docs/figures") + "/").join(""));
console.log("written", out);
