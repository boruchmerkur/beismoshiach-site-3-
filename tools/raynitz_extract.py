# -*- coding: utf-8 -*-
"""Pull one article's running text out of a Hebrew Beis Moshiach issue PDF
(the weekly files Avrohom'le Raynitz sends), for the Hebrew site.

    py tools/raynitz_extract.py <pdf> <first page> <last page> [--body 11] [--pages 4,5,8]
        [--clip 43:575,8:470-630] [--skip "byline|..."] [--out f.json]

Pages are the printed page numbers (PDF page = printed page here). The text is
the PDF's own text layer, letter for letter. Two things are done to it, both
to give back what the print shows and neither touching a letter:
  - lines are joined into the printed paragraphs (a paragraph opens on an
    indented line; a line ending in a maqaf "–" joins the next without a space);
  - the text layer stores brackets mirrored (")word(" for what prints as
    "(word)"), as RTL exports do; they are swapped back.
Only the body face (Narkisim at the body size) and the subheads (the bold
display face at subhead size, inside the columns) are kept; captions, pull
quotes, running heads and the title art are left out. Read every page against
its image before publishing.
"""
import json, re, sys
import pymupdf

MIRROR = str.maketrans("()[]", ")(][")


def lines_of(page, body):
    out = []
    for b in page.get_text("dict")["blocks"]:
        if b["type"]:
            continue
        for l in b["lines"]:
            spans = [s for s in l["spans"] if s["text"].strip()]
            if not spans:
                continue
            x0, y0, x1, y1 = l["bbox"]
            if y1 > 716:                      # running foot
                continue
            f = spans[0]["font"]
            sz = max(s["size"] for s in spans)
            if f.startswith("Narkisim") and abs(sz - body) < 0.7:
                kind = "p"
            elif "Bold" in f and 12 <= sz <= 17.5 and (x1 - x0) < 200:
                kind = "h"
            else:
                continue
            t = "".join(s["text"] for s in spans)       # bold emphasis is not carried
            if re.search(r"המשך (?:ב|מ)עמוד", t):
                continue
            # end punctuation stored at the front of the line (",מספר" prints
            # as "מספר,"); a run like "!?" reads back as "?!". Never ". ." (an
            # ellipsis with spaces) or a bracket.
            m = re.match(r"^(\s*)([.?!:,;]+)(?=[\u05d0-\u05ea\"'])", t)
            if m:
                t = t[m.end():].rstrip() + m.group(2)[::-1]
            base = max(s["origin"][1] for s in spans)     # baseline, the same for bold and plain
            out.append({"x0": x0, "x1": x1, "y": base, "t": t.translate(MIRROR), "k": kind})
    return out


def columns(ls):
    """Group lines into columns, right to left, top to bottom. Columns are
    found from the full lines; short pieces (a stretched justified line comes
    in pieces) join the column that holds their middle."""
    cols = []
    for l in sorted((l for l in ls if l["x1"] - l["x0"] > 90), key=lambda l: -l["x1"]):
        for c in cols:
            if l["x0"] < c["r"] - 20 and l["x1"] > c["l"] + 20:
                c["ls"].append(l); c["r"] = max(c["r"], l["x1"]); c["l"] = min(c["l"], l["x0"])
                break
        else:
            cols.append({"r": l["x1"], "l": l["x0"], "ls": [l]})
    for l in ls:
        if l["x1"] - l["x0"] > 90:
            continue
        mid = (l["x0"] + l["x1"]) / 2
        home = [c for c in cols if c["l"] - 4 <= mid <= c["r"] + 4]
        if home:
            home[0]["ls"].append(l)
        else:
            cols.append({"r": l["x1"], "l": l["x0"], "ls": [l]})
    cols.sort(key=lambda c: -c["r"])
    for c in cols:
        # pieces of one printed line (the text layer breaks a line at a dash)
        # share its height: put them together right to left
        rows = []
        for l in sorted(c["ls"], key=lambda l: (l["y"], -l["x1"])):
            if rows and abs(rows[-1][0]["y"] - l["y"]) < 2.5 and rows[-1][0]["k"] == l["k"]:
                rows[-1].append(l)
            else:
                rows.append([l])
        c["ls"] = []
        for r in rows:
            r.sort(key=lambda l: -l["x1"])
            c["ls"].append({"x0": min(l["x0"] for l in r), "x1": max(l["x1"] for l in r), "y": r[0]["y"],
                            "k": r[0]["k"], "t": " ".join(dash_end(l["t"]) for l in r)})
    return cols


LTR = re.compile(r"(?<![\u05d0-\u05ea])[0-9A-Za-z][0-9A-Za-z:/%.,]*[0-9A-Za-z%]|(?<![\u05d0-\u05ea])[0-9A-Za-z]")
DASH = re.compile(r"(?:(?<=\s)|^)[-–—](?=\s|$)|(?<=\S)-(?=\s)")


def dash_end(t):
    """Lines that mix a number, Latin letters or a spaced dash into the Hebrew
    come out of this text layer with their runs in visual (left-to-right)
    order, each Hebrew run itself in reading order: " והצלחתי למצוא 22:00
    המתגורר בטופינו. השעה הייתה" prints as "המתגורר בטופינו. השעה הייתה 22:00
    והצלחתי למצוא". Reverse the runs; punctuation at the front of a Hebrew run
    is its end. Pure Hebrew lines are left as they are; a maqaf (no spaces) is
    never a break."""
    marks = sorted([(m.start(), m.end(), "d") for m in DASH.finditer(t)] +
                   [(m.start(), m.end(), "n") for m in LTR.finditer(t)])
    if not marks:
        return t
    runs, pos = [], 0
    for a, b, k in marks:
        if a < pos:
            continue
        runs.append(("h", t[pos:a])); runs.append((k, t[a:b])); pos = b
    runs.append(("h", t[pos:]))
    out = []
    for k, r in reversed(runs):
        r = r.strip()
        if not r:
            continue
        if k == "h":
            m = re.match(r"^([.,:;?!]+)\s*(.*)$", r, re.S)
            if m and m.group(2):
                r = m.group(2) + m.group(1)[::-1]
        out.append(r)
    return " ".join(out)


def by_position(page, x0, x1, y, body):
    """Read one printed line off the page by where each letter sits, right to
    left, instead of trusting the order of the text layer. The layer stores
    some mixed lines (a spaced dash, a quote mark, a number) with their runs in
    visual order and others in reading order, with no way to tell which from
    the text alone; the letters' positions are the print itself. Words are
    split at spaces and at visible gaps; digits and Latin letters read left to
    right; brackets are swapped back as above. Not a letter is changed."""
    chars = []
    for b in page.get_text("rawdict")["blocks"]:
        if b["type"]:
            continue
        for l in b["lines"]:
            for s in l["spans"]:
                if abs(s["size"] - body) >= 0.7:
                    continue
                for c in s["chars"]:
                    cx = (c["bbox"][0] + c["bbox"][2]) / 2
                    if x0 - 2 <= cx <= x1 + 2 and abs(c["origin"][1] - y) < 2.5:
                        chars.append((c["bbox"][0], c["bbox"][2], c["c"]))
    chars.sort(key=lambda c: -c[1])
    words, cur = [], []
    for c in chars:
        if c[2] == " ":
            if cur:
                words.append(cur); cur = []
            continue
        if cur and cur[-1][0] - c[1] > 2.2:       # a gap with no space stored
            words.append(cur); cur = []
        cur.append(c)
    if cur:
        words.append(cur)
    out = []
    for w in words:
        s = "".join(c[2] for c in w)
        s = re.sub(r"[0-9A-Za-z][0-9A-Za-z.,:/%]*[0-9A-Za-z]|[0-9A-Za-z]", lambda m: m.group(0)[::-1], s)
        out.append(s)
    return " ".join(out).translate(MIRROR)


def extract(pdf, first, last, body=11.0, skip=(), clip=None, pages=None):
    clip = clip or {}
    d = pymupdf.open(pdf)
    paras, cur = [], ""
    def flush():
        nonlocal cur
        if cur.strip():
            paras.append(("p", re.sub(r"\s+", " ", cur).strip()))
        cur = ""
    for n in (pages or range(first, last + 1)):
        page = d[n - 1]
        lo, hi = clip.get(n, (0, 9999))
        ls = [l for l in lines_of(page, body) if lo < l["y"] < hi]
        for c in columns(ls):
            # the column's own edge: where most of its body lines end
            xs = sorted(round(l["x1"]) for l in c["ls"] if l["k"] == "p") or [c["r"]]
            right = max(set(xs), key=lambda x: sum(1 for y in xs if abs(y - x) <= 1.5))
            for l in c["ls"]:
                t = l["t"]
                if l["k"] == "h" and re.sub(r"\s+", " ", t).strip() in skip:
                    continue
                if l["k"] == "h":
                    flush(); paras.append(("h", re.sub(r"\s+", " ", t).strip())); continue
                if right - l["x1"] > 4 and cur:      # indented first line
                    flush()
                s = by_position(page, l["x0"], l["x1"], l["y"], body).strip() or t.strip()
                if cur.rstrip().endswith(("–", "\u05be")):      # maqaf, as en dash or Hebrew maqaf
                    cur = cur.rstrip() + s
                else:
                    cur = (cur.rstrip() + " " + s) if cur else s
    flush()
    # a subhead split over two lines comes out as two "h" in a row
    out = []
    for k, t in paras:
        if k == "h" and out and out[-1][0] == "h":
            out[-1] = ("h", out[-1][1] + " " + t)
        else:
            out.append((k, t))
    return out


if __name__ == "__main__":
    a = sys.argv[1:]
    body = float(a[a.index("--body") + 1]) if "--body" in a else 11.0
    skip = tuple(a[a.index("--skip") + 1].split("|")) if "--skip" in a else ()
    # --clip 43:575 (keep above y=575) or 8:470-630 (keep between)
    clip = {}
    for c in (a[a.index("--clip") + 1].split(",") if "--clip" in a else []):
        k, v = c.split(":")
        lo, hi = v.split("-") if "-" in v else (0, v)
        clip[int(k)] = (float(lo), float(hi))
    pages = [int(x) for x in a[a.index("--pages") + 1].split(",")] if "--pages" in a else None
    res = extract(a[0], int(a[1]), int(a[2]), body, skip, clip, pages)
    if "--out" in a:
        json.dump(res, open(a[a.index("--out") + 1], "w", encoding="utf-8"), ensure_ascii=False, indent=0)
    for k, t in res:
        print(("## " if k == "h" else "") + t + "\n")
