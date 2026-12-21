// LaTeX twin of lib.js: same helper API (P, H1, H2, H3, B, N, BR, FIG, T, CODE),
// so content1.js / content2.js produce the LaTeX report without any change.
// Every helper returns a block object; build_tex.js assembles them into LaTeX.
const path = require("path");

const esc = (s) => String(s)
  .replace(/\\/g, "\u0000")
  .replace(/([&%$#_{}])/g, "\\$1")
  .replace(/~/g, "\\textasciitilde{}")
  .replace(/\^/g, "\\textasciicircum{}")
  .replace(/\u0000/g, "\\textbackslash{}")
  .replace(/</g, "\\textless{}")
  .replace(/>/g, "\\textgreater{}")
  .replace(/"/g, "\\textquotedbl{}");

// inline code: escape, then allow line breaks after / _ . -
const code = (s) => "\\texttt{" + esc(s)
  .replace(/\//g, "/\\allowbreak{}")
  .replace(/\\_/g, "\\_\\allowbreak{}")
  .replace(/\./g, ".\\allowbreak{}") + "}";

// inline markup: **bold**, `code`, *italic*
function runs(text) {
  const re = /(\[@[\w-]+\]|\*\*[^*]+\*\*|`[^`]+`|\*[^*]+\*)/g;
  let out = "", last = 0, m;
  while ((m = re.exec(text)) !== null) {
    out += esc(text.slice(last, m.index));
    const t = m[0];
    if (t.startsWith("[@")) out += "~\\cite{" + t.slice(2, -1) + "}";
    else if (t.startsWith("**")) out += "\\textbf{" + runs(t.slice(2, -2)) + "}";
    else if (t.startsWith("`")) out += code(t.slice(1, -1));
    else out += "\\emph{" + esc(t.slice(1, -1)) + "}";
    last = m.index + t.length;
  }
  out += esc(text.slice(last));
  return out.replace(/\\_(?!\\allowbreak)/g, "\\_\\allowbreak{}");
}

const strip = (t) => t.replace(/^\d+(\.\d+)*\.?\s+/, "");
const P = (text) => ({ k: "tex", tex: runs(text) + "\n" });
const H1 = (text) => ({ k: "H1", title: text });
const H2 = (text) => ({ k: "H2", title: text });
const H3 = (text) => ({ k: "H3", title: text });
const B = (text, level = 0) => ({ k: "B", level, tex: runs(text) });
const N = (text, ref = "numbers") => ({ k: "N", ref, tex: runs(text) });
const BR = () => ({ k: "tex", tex: "\\clearpage\n" });

function FIG(file, widthPx, text) {
  const frac = Math.min(1, widthPx / 600).toFixed(2);
  return [{ k: "tex", tex: `\\begin{figure}[H]\n\\centering\n\\includegraphics[width=${frac}\\linewidth,keepaspectratio,height=0.62\\textheight]{${file}}\n\\caption{${runs(text)}}\n\\end{figure}\n` }];
}

// T(headers, rows, widthsRatio, captionText)
function T(headers, rows, ratios, text) {
  const total = ratios.reduce((a, b) => a + b, 0);
  const n = ratios.length;
  const cols = ratios.map((r) => `>{\\hsize=${((r / total) * n).toFixed(3)}\\hsize\\raggedright\\arraybackslash}X`).join("");
  const cell = (c) => String(c).split("\n").map(runs).join("\\newline ");
  const head = headers.map((h) => `\\textbf{${cell(h)}}`).join(" & ");
  const body = rows.map((r) => r.map(cell).join(" & ") + " \\\\").join("\n");
  const cap = text ? `\\caption{${runs(text)}}\\\\\n` : "";
  return [{ k: "tex", tex: `{\\small\\renewcommand{\\arraystretch}{1.15}
\\begin{xltabular}{\\linewidth}{${cols}}
${cap}\\toprule ${head} \\\\\\midrule\\endfirsthead
\\toprule ${head} \\\\\\midrule\\endhead
\\bottomrule\\endlastfoot
${body}
\\end{xltabular}}\n` }];
}

function CODE(text, title) {
  const t = title ? `[title={${esc(title)}}]` : "";
  return [{ k: "tex", tex: `\\begin{lstlisting}${t}\n${text.replace(/\s+$/, "")}\n\\end{lstlisting}\n` }];
}


// ---- v2 helpers: boxes, definitions, raw LaTeX, screenshots, references
const RAW = (tex) => ({ k: "tex", tex: tex + "\n" });
const INTERP = (text, title = "Interpretation") => ({ k: "tex", tex: `\\begin{interpbox}[${esc(title)}]\n${runs(text)}\n\\end{interpbox}\n` });
const WARN = (text, title = "Warning") => ({ k: "tex", tex: `\\begin{warningbox}[${esc(title)}]\n${runs(text)}\n\\end{warningbox}\n` });
const KEY = (text, title = "Key idea") => ({ k: "tex", tex: `\\begin{keybox}[${esc(title)}]\n${runs(text)}\n\\end{keybox}\n` });
const DEF = (title, text) => ({ k: "tex", tex: `\\begin{definition}[${esc(title)}]\n${runs(text)}\n\\end{definition}\n` });
const EQ = (tex) => ({ k: "tex", tex: `\\begin{equation}\n${tex}\n\\end{equation}\n` });
// SHOT(file under evidence/screenshots, caption): the screenshot if present, else a framed placeholder
function SHOT(root, file, text, width = 0.95) {
  const p = path.join(root, "evidence", "screenshots", file);
  const fs = require("fs");
  const body = fs.existsSync(p)
    ? `\\fbox{\\includegraphics[width=${width}\\linewidth]{${p}}}`
    : `\\fbox{\\parbox[c][4.5cm][c]{${width}\\linewidth}{\\centering\\small\\textit{Screenshot: ${esc(file)}}}}`;
  return { k: "tex", tex: `\\begin{figure}[H]\n\\centering\n${body}\n\\caption{Screenshot -- ${runs(text)}}\n\\end{figure}\n` };
}
const REF = (key, text) => ({ k: "REF", key, tex: runs(text) });

module.exports = { RAW, INTERP, WARN, KEY, DEF, EQ, SHOT, REF, P, H1, H2, H3, B, N, BR, FIG, T, CODE, runs, esc, strip, numbering: {}, styles: {}, FONT: "", NAVY: "", TEAL: "", LIGHT: "", CONTENT_W: 9026 };
