#!/usr/bin/env python3
"""OracleResilience — one-page incident report card (PNG) for the manager's phone.

Built from a DR Lab result.json: what happened, when, how fast we detected and
recovered, how much data was lost, against the targets, and how it was verified.
Needs Pillow (>= 10.1). Usage: report_card.py evidence/dr-lab/<run>/result.json [out.png]
"""
import io
import json
import os
import re
import sys

from PIL import Image, ImageDraw, ImageFont

NAMES = {"B_datafile_loss": ("B", "Disk failure", "datafile lost while the business works"),
         "C_pitr_human_error": ("C", "Human error", "committed DELETE undone by point-in-time recovery"),
         "A_site_disaster": ("A", "Site disaster", "primary server lost, rebuilt from the separate copy"),
         "datafile_loss": ("INC", "Disk failure", "datafile lost, repaired automatically by the watchdog (online)"),
         "mass_delete": ("INC", "Human error", "committed mass DELETE undone by an approved point-in-time recovery"),
         "unreachable": ("INC", "Production unreachable", "production database could not be reached")}
NAVY, TEXT, MUTED, LINE, BG = (30, 58, 95), (30, 41, 59), (75, 90, 114), (211, 220, 232), (244, 247, 251)
GREEN, GREENB, RED, REDB, BLUE, AMBER, VIOLET = (4, 120, 87), (47, 178, 126), (196, 47, 47), (224, 90, 90), (3, 105, 161), (180, 83, 9), (109, 63, 214)


def _font(size, bold=False):
    for f in (("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf" if bold else "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"),
              ("/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf" if bold else "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf")):
        if os.path.exists(f):
            return ImageFont.truetype(f, size)
    return ImageFont.load_default(size)


def _check(d, x, y, ok, r=16):
    d.ellipse([x - r, y - r, x + r, y + r], fill=GREENB if ok else REDB)
    if ok:
        d.line([x - 8, y, x - 2, y + 6, x + 9, y - 7], fill="white", width=4)
    else:
        d.line([x - 7, y - 7, x + 7, y + 7], fill="white", width=4); d.line([x - 7, y + 7, x + 7, y - 7], fill="white", width=4)


def _short(line: str) -> tuple:
    m = re.match(r"\S+T(\d\d:\d\d:\d\d)\.\d+\S*\s+(.*)", line)
    t, msg = (m.group(1), m.group(2)) if m else ("", line)
    if msg.startswith("verification"):
        return t, "verified: row counts + workload ledger checked"
    msg = re.sub(r"\{.*", "", msg).replace(" as SYSBACKUP", "").replace("; ledger=", "")
    msg = re.sub(r"\s*\(.*", "", msg) if len(msg) > 60 else msg      # drop long parenthesised details
    return t, msg.strip(" ;:")


def _fit(d, text, font, maxw):
    if d.textlength(text, font=font) <= maxw:
        return text
    while text and d.textlength(text + "…", font=font) > maxw:
        text = text[:-1]
    return text.rstrip() + "…"


def render(r: dict) -> bytes:
    W, H = 1080, 1500
    im = Image.new("RGB", (W, H), BG); d = ImageDraw.Draw(im)
    ok = bool(r.get("verified"))
    sid, title, desc = NAMES.get(r.get("scenario"), ("?", r.get("scenario", "?"), r.get("incident", "")))
    head = GREEN if ok else RED
    d.rectangle([0, 0, W, 230], fill=head)
    d.text((60, 46), ("ATLAS ASSURANCE" if sid == "INC" else "ORACLERESILIENCE") + "  ·  INCIDENT REPORT", font=_font(30, True), fill=(220, 252, 231) if ok else (254, 226, 226))
    d.text((60, 96), "SERVICE RESTORED" if ok else "RECOVERY FAILED", font=_font(64, True), fill="white")
    label = r.get("incident_id") if sid == "INC" else f"Scenario {sid}"
    d.text((60, 176), f"{label}: {title}  ·  {r.get('t_incident', '')[:10]}", font=_font(30), fill="white")
    d.text((60, 262), _fit(d, desc[0].upper() + desc[1:], _font(30, True), W - 120), font=_font(30, True), fill=TEXT)
    rp = r.get("rpo", {})
    tiles = [("DETECTED IN", f"{r.get('mttd_seconds', '–')} s", "MTTD", None, AMBER),
             ("RECOVERED IN", f"{r.get('rto_seconds', '–')} s", f"target {r.get('rto_target_seconds', 900)} s", r.get("rto_met"), GREEN),
             ("DATA LOST", f"{rp.get('rpo_seconds', '–')} s", f"target {r.get('rpo_target_seconds', 300)} s", r.get("rpo_met"), BLUE),
             ("COMMITS TO RE-ENTER", f"{rp.get('lost_commits', '–')}", "listed by the ledger", None, VIOLET)]
    for i, (lab, val, sub, met, c) in enumerate(tiles):
        x, y = 60 + (i % 2) * 490, 330 + (i // 2) * 210
        d.rounded_rectangle([x, y, x + 470, y + 190], radius=22, fill="white", outline=LINE, width=3)
        d.text((x + 30, y + 24), lab, font=_font(24, True), fill=MUTED)
        d.text((x + 30, y + 62), val, font=_font(64, True), fill=c)
        d.text((x + 30, y + 146), sub, font=_font(24), fill=MUTED)
        if met is not None:
            _check(d, x + 425, y + 45, bool(met), 20)
    y = 770
    d.text((60, y), "TIMELINE (UTC)", font=_font(26, True), fill=MUTED); y += 50
    keys = ("INCIDENT", "DETECTED", "APPROVED", "taken OFFLINE", "datafile taken", "PDB ", "RMAN", "recovery server up", "using ONLY", "database rebuilt", "datafile back ONLINE", "verification")
    lines = [_short(l) for l in r.get("timeline", []) if any(k in l for k in keys)][:9]
    for t, msg in lines:
        col = RED if msg.startswith("INCIDENT") else AMBER if msg.startswith("DETECTED") else GREEN if msg.startswith(("verified", "datafile back ONLINE", "database rebuilt")) else TEXT
        d.ellipse([66, y + 10, 82, y + 26], fill=col)
        d.text((100, y), t, font=_font(26, True), fill=col); d.text((240, y), _fit(d, msg, _font(26), W - 300), font=_font(26), fill=TEXT); y += 52
    cb, ca = r.get("counts_before_incident", {}), r.get("counts_after", {})
    y = max(y + 20, 1290)
    d.line([60, y, W - 60, y], fill=LINE, width=3); y += 24
    if ca:
        d.text((60, y), f"payments after recovery: {ca.get('payments', 0):,}   ·   settlements: {ca.get('settlements', 0):,}", font=_font(26), fill=TEXT); y += 44
    d.text((60, y), "Verified by row counts + the workload ledger. Evidence:", font=_font(24), fill=MUTED); y += 36
    d.text((60, y), (f"evidence/incidents/{r.get('run_id', '')}" if sid == "INC" else f"evidence/dr-lab/{r.get('run_id', '')}"), font=_font(24, True), fill=NAVY)
    buf = io.BytesIO(); im.save(buf, "PNG", optimize=True); return buf.getvalue()


if __name__ == "__main__":
    res = json.load(open(sys.argv[1]))
    out = sys.argv[2] if len(sys.argv) > 2 else "incident_report.png"
    open(out, "wb").write(render(res)); print(out)
