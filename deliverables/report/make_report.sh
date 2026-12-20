#!/bin/bash
# Builds the report twice: pass 1 measures on which PDF page every heading
# lands, pass 2 writes the table of contents with those page numbers.
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"; OUT="$HERE/.."
export NODE_PATH="${NODE_PATH:-$(npm root -g)}"
render() {
  node "$HERE/build_report.js" >/dev/null
  (cd "$OUT" && zip -d OracleResilience_Technical_Report.docx '*/' >/dev/null 2>&1 || true
   soffice --headless --convert-to pdf OracleResilience_Technical_Report.docx >/dev/null 2>&1)
}
echo '[]' > "$HERE/toc.json"; render
# headings from the content files, in order
node -e '
const fs=require("fs");const src=fs.readFileSync(process.argv[1],"utf8")+fs.readFileSync(process.argv[2],"utf8");
const re=/\b(H1|H2)\("((?:[^"\\]|\\.)*)"\)/g;let m;const out=[];while((m=re.exec(src)))out.push({level:m[1]==="H1"?1:2,title:m[2]});
fs.writeFileSync(process.argv[3],JSON.stringify(out));' "$HERE/content1.js" "$HERE/content2.js" /tmp/or_headings.json
for pass in 1 2; do
python3 - "$OUT/OracleResilience_Technical_Report.pdf" /tmp/or_headings.json "$HERE/toc.json" <<'PY'
import json, subprocess, sys
pdf, heads, out = sys.argv[1:4]
n = int([l for l in subprocess.run(["pdfinfo", pdf], capture_output=True, text=True).stdout.splitlines() if l.startswith("Pages")][0].split()[1])
pages = [subprocess.run(["pdftotext", "-f", str(i), "-l", str(i), "-layout", pdf, "-"], capture_output=True, text=True).stdout for i in range(1, n + 1)]
norm = lambda s: " ".join(s.replace("—", "-").split())
res, start = [], 2
for h in json.load(open(heads)):
    for i in range(start, n):
        if any(norm(line).startswith(norm(h["title"])) for line in pages[i].splitlines()):
            h["page"] = i + 1; start = i; res.append(h); break
json.dump(res, open(out, "w"), indent=1)
print(f"[toc] {len(res)} headings located, {n} pages")
PY
render
done
pdfinfo "$OUT/OracleResilience_Technical_Report.pdf" | grep Pages
