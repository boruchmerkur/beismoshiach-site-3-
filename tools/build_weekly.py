# -*- coding: utf-8 -*-
"""Build the beismoshiach.org weekly landing page from the existing archive.

The archive is timeless: the same parsha and the same Chabad dates come round
every year, so a piece from issue #874 reads as current in its week. This
script indexes what we already have, precomputes which tags belong to which
week for the next several years, and writes:

    assets/weekly.json   the index + the schedule
    index.html           the landing page, with THIS week rendered into the
                         HTML (so it is right with JavaScript switched off)
                         plus a small script that re-picks from the visitor's
                         own date, so the page keeps itself current forever.

Re-run only when new articles are added:  python3 tools/build_weekly.py
"""
import os, re, json, html, datetime, sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ART = os.path.join(ROOT, "articles")
TAGS = os.path.join(ART, "tag")
YEARS = 6  # weeks of schedule to precompute

# ---------------------------------------------------------------- article index
CACHE_RE = re.compile(r"@__SQUARESPACE_CACHEVERSION=\d+")

def clean_img(src):
    """Normalise the export's doubled-up paths and cache suffixes to a real file."""
    if not src:
        return None
    src = CACHE_RE.sub("", html.unescape(src)).strip()
    src = src.replace("../storage/../storage/", "storage/")
    src = re.sub(r"^\.\./", "", src)
    src = re.sub(r"^/", "", src)
    if not src.startswith("storage/"):
        i = src.find("storage/")
        if i >= 0:
            src = src[i:]
        else:
            return None
    return src if os.path.isfile(os.path.join(ROOT, src.replace("/", os.sep))) else None

PNG_MAGIC = bytes([0x89, 0x50, 0x4E, 0x47, 0x0D, 0x0A, 0x1A, 0x0A])
JPEG_SOI = bytes([0xFF, 0xD8])
FF = bytes([0xFF])
EOI = bytes([0xD9])

def dims(path):
    """Width/height without a decoder dependency (PNG IHDR + JPEG SOF scan)."""
    import struct
    try:
        with open(path, "rb") as f:
            head = f.read(24)
            if head[:8] == PNG_MAGIC:
                w, h = struct.unpack(">II", head[16:24])
                return w, h
            if head[:2] == JPEG_SOI:
                f.seek(2)
                b = f.read(1)
                while b and b != EOI:
                    while b and b != FF:
                        b = f.read(1)
                    while b == FF:
                        b = f.read(1)
                    if not b:
                        break
                    if 0xC0 <= b[0] <= 0xCF and b[0] not in (0xC4, 0xC8, 0xCC):
                        f.read(3)
                        h, w = struct.unpack(">HH", f.read(4))
                        return w, h
                    size = struct.unpack(">H", f.read(2))[0]
                    f.read(size - 2)
                    b = f.read(1)
    except Exception:
        pass
    return None

_INK = {}

def ink(src):
    """Attributes that let a drawing on light paper sit in the page's own
    parchment rather than on a paler card of its own (30 December 2026, his
    word on the 20 Teves drawing: "match to bg better"). The paper is read off
    the picture's border; if it is light and nearly colourless, the picture is
    brightened until the paper is white and multiplied onto the page, so the
    paper takes the page's colour and the ink stays. Photographs, whose edges
    are not blank paper, are left alone."""
    if not src or "://" in src:
        return ""
    if src in _INK:
        return _INK[src]
    out = ""
    try:
        from PIL import Image
        im = Image.open(os.path.join(ROOT, src.replace("/", os.sep))).convert("RGB")
        im.thumbnail((200, 200))
        w, h = im.size
        b = max(2, w // 25)
        px = [im.getpixel((x, y)) for x in range(w) for y in range(h)
              if x < b or y < b or x >= w - b or y >= h - b]
        px.sort(key=sum)
        lo = px[len(px) // 10]                     # the darker edge of the border
        med = px[len(px) // 2]
        if min(lo) >= 200 and max(med) - min(med) <= 28:
            f = min(1.25, 255.0 / max(1, min(med)))
            out = "%.3f" % f
    except Exception:
        pass
    _INK[src] = out
    return out

def ink_fig(src, cls=""):
    """The figure's attributes, carrying the drawing's factor when it has one."""
    f = ink(src)
    c = (cls + " ink").strip() if f else cls
    return (' class="%s"' % c if c else "") + (' style="--ink:%s"' % f if f else "")

def strip(s):
    return html.unescape(re.sub(r"<[^>]+>", " ", s or "")).replace("\xa0", " ").strip()

def tidy(s):
    """Collapse whitespace, and close up the gaps our own tag-stripping opens.

    The export wraps fragments in spans — <span>MH</span>”M — so replacing a
    tag with a space invents one that was never in the text. This puts back
    only what we displaced; no character of the writing is changed."""
    s = re.sub(r"\s+", " ", s or "").strip()
    s = re.sub(r" +([’'”\"),.;:!?״׳])", r"\1", s)
    s = re.sub(r"([(“]) +", r"\1", s)
    # a drop cap is set in its own tag — <strong>R</strong>abbi — so stripping
    # the tag leaves "R abbi". Put the initial back on its word. Never for A or
    # I: they are words in their own right, and "A family" must stay two.
    s = re.sub(r"^([B-HJ-Z]) (?=[a-z]{2})", r"\1", s)
    return s

# lines that are apparatus, not writing: credits, separators, captions
SKIP_P = re.compile(
    r"(?i)^\s*(\*+\s*$|\[|\(photo|photos? by|translated (and|by)|reprinted|"
    r"presented by|by [A-Z][a-z]+ [A-Z]|article originally|"
    r"for more information|to subscribe|continued (on|from))")

def cut(s, n):
    """Trim to a length the layout can hold, on a sentence if one lands near
    the end, otherwise on a word. The text itself is never altered."""
    s = tidy(s)
    if len(s) <= n:
        return s
    head = s[:n]
    stop = max(head.rfind(". "), head.rfind("? "), head.rfind("! "))
    if stop >= n * 0.55:                     # a whole sentence, cleanly
        return head[:stop + 1]
    return head[:head.rfind(" ")].rstrip(" ,;:—-") + "…"

# the dek convention is clause * clause; a clause that only credits a source is
# apparatus — it belongs on the article, not on a card. It sits at either end.
CRED = (r"(from (chapter|the )|translated |presented by|adapted |part \w+ of|"
        r"excerpt|reprinted|source[sd]?\b|based on|by [A-Z])")
CREDIT_END = re.compile(r"(?i)\s*\*\s*" + CRED + r"[^*]*$")
CREDIT_START = re.compile(r"(?i)^" + CRED + r"[^*]*?(\*\s*|(?<=[.)])\s+(?=[A-Z0-9“]))")
# a caption travels inside the paragraph it illustrates; it is not the writing
CAPTION = re.compile(r'(?is)<span class="thumbnail-caption".*?</span>')
# a dek that opens like this is a quote lifted from the middle of the argument:
# true to the piece, but it cannot introduce it
MIDWAY = re.compile(r"(?i)^(this|that|these|those|it|he|she|they|such|so|also|"
                    r"thus|therefore|hence|but|however|and|yet|in addition|"
                    r"furthermore|moreover|the above|as (a result|mentioned))\b")

def lede(t):
    """The magazine's own dek if it wrote one, plus the opening of the piece.

    Both are lifted verbatim — the point is to show the writing, so nothing is
    summarised, rewritten or generated."""
    pull = re.search(r'<p class="entry-pull">(.*?)</p>', t, re.S)
    dek = tidy(strip(pull.group(1))) if pull else ""
    dek = CREDIT_START.sub("", CREDIT_END.sub("", dek)).strip()
    if re.match(r"(?i)^" + CRED, dek):       # nothing but the credit line
        dek = ""
    # the export dropped some drop-cap initials, leaving the dek headless
    # ("s the new school year begins…") — a fragment can't introduce anything
    if dek and not (dek[0].isupper() or dek[0].isdigit() or dek[0] in "“\"‘'"):
        dek = ""
    body = re.search(r'<div class="entry-body">(.*)', t, re.S)
    first = ""
    if body:
        for p in re.findall(r"<p[^>]*>(.*?)</p>", CAPTION.sub("", body.group(1)), re.S):
            p = tidy(strip(p))
            if len(p) < 60 or SKIP_P.match(p):
                continue
            if not (p[0].isupper() or p[0].isdigit() or p[0] in "“\"‘'"):
                continue                     # another headless drop cap
            first = p
            break
    if not dek:                              # no dek written — open with the piece
        return cut(first, 340), ""
    if first[:40] and dek[:40] and first[:40] == dek[:40]:
        return cut(dek, 340), ""             # the dek is the opening; don't repeat it
    if MIDWAY.match(dek) and first:
        return cut(first, 300), cut(dek, 300)   # let the piece open itself
    return cut(dek, 300), cut(first, 300)

def read_article(slug):
    p = os.path.join(ART, slug + ".html")
    if not os.path.isfile(p):
        return None
    t = open(p, encoding="utf-8", errors="replace").read()
    m = re.search(r'<h1 class="entry-title">(.*?)</h1>', t, re.S)
    title = strip(m.group(1)) if m else slug.replace("-", " ").title()
    au = re.search(r'class="au">([^<]+)<', t)
    dept = re.search(r'class="dept"[^>]*>([^<]+)<', t)
    iss = re.search(r'href="tag/(\d+)\.html"', t)
    img = re.search(r'<div class="entry-body">.*?<img[^>]+src="([^"]+)"', t, re.S)
    dek, open_ = lede(t)
    src = clean_img(img.group(1)) if img else None
    # A picture made for this article (tools/article_art.py) beats the archive
    # scan: storage/art/articles/<slug>.jpg, his ask of 29 December 2026.
    if os.path.isfile(os.path.join(ROOT, "storage", "art", "articles", slug + ".jpg")):
        src = "storage/art/articles/%s.jpg" % slug
    wh = dims(os.path.join(ROOT, src.replace("/", os.sep))) if src else None
    # Is the heading a line of the article's own prose? Decided here, where the
    # body is open, rather than guessed at later from the title's shape. A long
    # heading that appears verbatim inside the text was lifted from it — that is
    # what happened to "The voting public must now remind the prime minister
    # that he received", whose real title survives in its slug. Short headings
    # are exempt: a title legitimately recurs in its own opening line.
    # Only text found DEEP in the piece counts. Plenty of articles repeat their
    # own title as the first line of the body, and reading that as evidence of
    # theft threw 144 sound articles out of the index. A title is not lifted
    # because it appears at the top; it is lifted when it turns up in the
    # middle of a paragraph six hundred characters down.
    # Narrowed to the actual signature of the fault: a long heading that stops
    # without punctuation AND is found in the middle of the piece. Testing only
    # "appears in the body" cost 143 sound articles, because a title recurring
    # in its own prose is ordinary writing, not evidence of anything.
    lifted = 0
    if (len(title) > 55
            and not title.rstrip().endswith(("?", "!", ".", "”", "’", '"', "'"))
            and not agrees_with_slug(slug, title)):
        body = re.search(r'<div class="entry-body">(.*)', t, re.S)
        if body and _norm(strip(body.group(1))).find(_norm(title)[:60]) > 200:
            lifted = 1
    return {
        "s": slug,
        "t": title,
        "a": strip(au.group(1)) if au else "",
        "c": strip(dept.group(1)) if dept else "",
        "i": int(iss.group(1)) if iss else None,
        "d": dek, "x": open_, "lift": lifted,
        "img": src, "w": (wh or (0, 0))[0], "h": (wh or (0, 0))[1],
    }

def looks_broken(a):
    """Some export titles are body text or the 'Recent Articles' shell; a few
    entries are an embedded video with no prose, which has nothing to show on
    a card.

    The 'len > 72' that used to be here was the same mistake as the old
    headline test, made twice: it dropped real headlines from the index before
    anything downstream could even consider them. The one test now lives in
    reads_as_headline, which checks whether the heading is the article's own
    opening rather than guessing from its length.
    """
    t = a["t"]
    return (not t or not reads_as_headline(a) or
            not (a.get("d") or a.get("x")))

# ------------------------------------------------------------------ tag sources
def from_parsha_page(names=None):
    out = {}
    p = os.path.join(ROOT, "parsha.html")
    if not os.path.isfile(p):
        return out
    t = open(p, encoding="utf-8", errors="replace").read()
    for slug, _name, _n, body in re.findall(
        r'<h2 class="grp" id="([^"]+)">(.*?)<span class="gc">(\d+)</span></h2>\s*<ul class="artlist">(.*?)</ul>',
        t, re.S):
        out.setdefault(slug, [])
        if names is not None:
            names[slug] = strip(_name)
        for href in re.findall(r'<a class="lt" href="articles/([a-z0-9\-]+)\.html"', body):
            if href not in out[slug]:
                out[slug].append(href)
    return out

def from_tag_pages():
    out = {}
    if not os.path.isdir(TAGS):
        return out
    for f in os.listdir(TAGS):
        if not f.endswith(".html"):
            continue
        slug = f[:-5]
        if slug.isdigit():           # issue tags, not topical
            continue
        t = open(os.path.join(TAGS, f), encoding="utf-8", errors="replace").read()
        hits = re.findall(r'<a class="lt" href="\.\./([a-z0-9\-]+)\.html"', t)
        if hits:
            out[slug] = hits
    return out

# --------------------------------------------------- calendar name -> site slug
def norm(s):
    return re.sub(r"[^a-z]", "", s.lower())

PARSHA_ALIASES = {
    # pyluach name -> candidate site slugs, best first
    "Re'eh": ["rei", "r-ei", "re-eh", "reeh", "parshas-reeh"],
    "Va'eschanan": ["va-eschanan", "vaeschanan", "vaes-chanan"],
    "Va'eira": ["va-eira", "vaeira"],
    "Chayei Sarah": ["chayei-sara", "chayei-sarah"],
    "Shemos": ["shmos", "shemos"], "Shemini": ["shmini", "shemini"],
    "Shelach": ["shlach", "shelach"], "Nasso": ["naso", "nasso"],
    "Beha'aloscha": ["b-haalos-cha", "behaaloscha", "b-haaloscha"],
    "Haazinu": ["ha-azinu", "haazinu"],
    # The archive has no parsha tag for Bereishis; what it files under the
    # week is on the "Shabbos Bereishis" tag page.
    "Bereishis": ["bereishis", "shabbos-bereishis"],
    "Acharei Mos": ["acharei", "acharei-mos"],
    "Mattos, Masei": ["masei", "matos-masei", "mattos-masei"],
    "Nitzavim, Vayeilech": ["nitzavim-vayeilech", "nitzavim", "vayeilech"],
    "Chukas, Balak": ["chukas", "balak"],
    "Tazria, Metzora": ["tazria", "metzora"],
    "Acharei Mos, Kedoshim": ["acharei", "kedoshim"],
    "Behar, Bechukosai": ["behar", "bechukosai"],
    "Vayakhel, Pekudei": ["vayakhel", "pekudei"],
}

# Hebrew-date driven occasions: (month, day) -> site slugs, best first
OCCASIONS = {
    (7, 1): ["rosh-hashanah", "rosh-hashana"], (7, 10): ["yom-kippur"],
    (7, 15): ["sukkos"], (7, 22): ["simchas-torah"],
    # 20 Cheshvan, the Rebbe Rashab's birthday (5621). The archive keeps a tag
    # page for it, articles/tag/20-mar-cheshvan.html, and the pieces on it say
    # so themselves: #854 is "Presented for Chaf Cheshvan, the birthday of the
    # Rebbe Rashab". Added 25 October 2026, the run for Vayeira 5787, which
    # falls on the day.
    (8, 20): ["20-mar-cheshvan"],
    (9, 19): ["yud-tes-kislev"], (9, 25): ["chanukah"],
    # The three days of Teves, each with its own tag page. Added at the run of
    # 30 December 2026: 24 Teves 5787 begins Motzaei Shabbos Shemos and the
    # table did not know it, and without an entry here a dated piece passes the
    # season gate as evergreen: "The Tenth of Teves" was standing in the
    # archive row ten days after the fast.
    (10, 5): ["5-teives"], (10, 10): ["10-teives"], (10, 24): ["24-teives"],
    (11, 10): ["yud-shvat", "basi-l-gani"], (11, 15): ["tu-b-shvat"],
    (11, 22): ["chof-beis-shvat"],
    (12, 14): ["purim"], (1, 2): ["beis-nissan"], (1, 11): ["yud-alef-nissan"],
    (1, 15): ["pesach"], (2, 18): ["lag-baomer", "lag-bomer"],
    (3, 6): ["shavuos"], (4, 12): ["yud-beis-tammuz"], (4, 3): ["gimmel-tammuz"],
    (5, 9): ["tisha-b-av"], (6, 18): ["chai-elul"],
}
MONTH_TAGS = {5: ["menachem-av"], 6: ["elul"], 7: ["tishrei"]}
# Months the archive has too little on to carry every week of: their tag goes
# on Shabbos Mevarchim only. Cheshvan has one piece, which would otherwise sit
# on the page for five weeks running.
MEVARCHIM_TAGS = {8: ["mar-cheshvan"]}

# Every tag that is bound to a point in the year. An article carrying one of
# these is only ever shown in its own week.
SEASON_TAGS = set()
for _c in (list(OCCASIONS.values()) + list(MONTH_TAGS.values())
           + list(MEVARCHIM_TAGS.values())):
    SEASON_TAGS.update(_c)
SEASON_TAGS.update({"sukkos", "pesach", "chanukah", "purim", "shavuos",
                    "rosh-hashanah", "rosh-hashana", "yom-kippur",
                    "simchas-torah", "lag-baomer", "lag-bomer", "tu-b-shvat",
                    "tisha-b-av", "yud-tes-kislev", "chof-beis-shvat",
                    "yud-shvat", "gimmel-tammuz", "yud-beis-tammuz",
                    "beis-nissan", "yud-alef-nissan", "basi-l-gani",
                    "chai-elul", "elul", "menachem-av", "tishrei", "selichos",
                    "shabbos-shuva", "shabbos-bereishis", "mar-cheshvan"})

# Archive tags that are other spellings of a date-bound tag above. Without this
# they pass the season gate as evergreen: on 15 November 2026 (11 Kislev) the
# Shabbos Chazon editorial, "A House Full of Angels" (#1177, tag shabbos-chazo),
# was standing on the landing as the week's Editorial card. Each maps to the tag
# its week actually carries, so the piece still shows in its own week.
SEASON_ALIAS = {"shabbos-chazo": "tisha-b-av", "tisha-bav": "tisha-b-av",
                "9-av": "tisha-b-av", "chanuka": "chanukah",
                "basi-lgani": "basi-l-gani"}

# Shabbos Shuva has no tag page — the archive files this material under
# "teshuva", which is mostly baal-t'shuva stories and would read wrong under
# that chip. These are the pieces in the archive that are about the t'shuva of
# these particular days; each one was opened and read before it went on the
# list. Registered as a pool below, the way the science department is.
SHABBOS_SHUVA = [
    "origin-confusing-repentance-with-teshuva",  # #1184, Preparing for Tishrei
    "teshuva-70",                                # #1181, Majeski on cheshbon ha'nefesh
    "ayin-beis-on-tshuva",                       # #1038, the Rebbe Rashab's hemshech
    "tshuva-before-geula",                       # #1135, Ha'yom Yom & Moshiach
    "repent-for-what",                           # #1179, editorial
    "undoing-the-disguise-of-galus",             # #849, D'var Malchus, 6 Tishrei
]

SMALL = {"of", "the", "and", "b", "l"}

def prettify(slug):
    """menachem-av -> Menachem Av; yud-tes-kislev -> Yud-Tes Kislev."""
    parts = slug.split("-")
    out = []
    for i, w in enumerate(parts):
        out.append(w if (w in SMALL and i) else w.capitalize())
    s = " ".join(out)
    return (s.replace("Yud Tes", "Yud-Tes").replace("Yud Beis", "Yud-Beis")
             .replace("Chof Beis", "Chof-Beis").replace("Yud Alef", "Yud-Alef")
             .replace("Lag Baomer", "Lag BaOmer").replace("Lag Bomer", "Lag BaOmer")
             .replace("Tu B Shvat", "Tu B'Shvat").replace("Tisha B Av", "Tisha B'Av")
             .replace("Basi L Gani", "Basi L'Gani"))

def label_for(tag, labels, parsha_name, parsha_tag):
    """What to tell the reader about why this is here."""
    if tag == parsha_tag and parsha_name:
        return "Parshas " + parsha_name
    nm = labels.get(tag)
    if nm:
        return nm
    return prettify(tag)

def pick_slug(cands, index):
    for c in cands:
        if index.get(c):
            return c
    return None

# ----------------------------------------------------------------------- build
def main():
    try:
        from pyluach import dates, parshios
    except ImportError:
        sys.exit("pyluach is required:  python3 -m pip install pyluach")

    LABELS = {}
    tagmap = from_parsha_page(LABELS)
    for k, v in from_tag_pages().items():       # merge; parsha.html is richer where it exists
        tagmap.setdefault(k, [])
        for s in v:
            if s not in tagmap[k]:
                tagmap[k].append(s)

    # ---- Moshiach & Science, from tools/build_science.py
    # The department has no tag page, so from_tag_pages() never sees it and the
    # pools list below would look for a key that does not exist. science.json is
    # the department's index; register it here as a tag like any other, and the
    # 28 pieces become eligible for the evergreen row and for /science/ alike.
    sci = os.path.join(ROOT, "assets", "science.json")
    if os.path.isfile(sci):
        with open(sci, encoding="utf-8") as f:
            rows = json.load(f).get("items", [])
        slugs = [r["s"] for r in rows if r.get("why") == "department"]
        tagmap["moshiach-science"] = slugs
        LABELS.setdefault("moshiach-science", "Moshiach & Science")
        print("moshiach-science: %d slugs registered as a tag" % len(slugs))
    else:
        print("moshiach-science: assets/science.json missing — run tools/build_science.py")

    # ---- Shabbos Shuva, hand-picked above because the archive has no tag for it
    have_ss = [s for s in SHABBOS_SHUVA
               if os.path.isfile(os.path.join(ART, s + ".html"))]
    tagmap["shabbos-shuva"] = have_ss
    LABELS.setdefault("shabbos-shuva", "Shabbos Shuva")
    # prettify() would make "20 Mar Cheshvan" of the tag slug; the chip reads
    # the way the magazine writes the day.
    LABELS.setdefault("20-mar-cheshvan", "Chof Cheshvan")
    LABELS["5-teives"] = "Hei Teves"
    LABELS["10-teives"] = "Asara B’Teves"
    LABELS["24-teives"] = "24 Teves"
    # #908 is written for the day ("This Friday is 24 Teives, the Yahrtzait of
    # the Alter Rebbe") but the archive did not put it on the day's tag page.
    if "24-teives" in tagmap and "chaf-daled-teives-and-moshiach" not in tagmap["24-teives"]:
        tagmap["24-teives"].append("chaf-daled-teives-and-moshiach")
    print("shabbos-shuva: %d of %d slugs found" % (len(have_ss), len(SHABBOS_SHUVA)))

    # ---- schedule: every Shabbos for the next YEARS years
    today = datetime.date.today()
    start = today - datetime.timedelta(days=today.weekday() + 2 if today.weekday() < 5 else 0)
    sched, need = [], set()
    day = today - datetime.timedelta(days=14)
    end = today + datetime.timedelta(days=365 * YEARS)
    seen_weeks = set()
    while day <= end:
        sat = day + datetime.timedelta((5 - day.weekday()) % 7)
        if sat in seen_weeks:
            day += datetime.timedelta(days=7); continue
        seen_weeks.add(sat)
        hd = dates.GregorianDate(sat.year, sat.month, sat.day)
        pname = parshios.getparsha_string(hd, israel=False)
        tags = []
        psl = ""
        if pname:
            cands = PARSHA_ALIASES.get(pname) or []
            cands = cands + [norm(pname), re.sub(r"[^a-z]+", "-", pname.lower()).strip("-")]
            sl = pick_slug(cands, tagmap)
            if sl:
                tags.append(sl)
                psl = sl
        # occasions + month falling anywhere in this week
        # `on` records the day each occasion actually falls on. A week runs
        # Sunday to Shabbos and can hold two of them — 5787 puts Yom Kippur on
        # the Monday and the first day of Sukkos on the Shabbos — and the
        # earlier one is over long before the page comes down. The date travels
        # with the week so both renderers can put a day that has passed behind
        # one still ahead; nothing here is reordered, because a week entry does
        # not know which day it is being read on.
        on = {}
        for off in range(-6, 1):
            d2 = sat + datetime.timedelta(days=off)
            h2 = dates.GregorianDate(d2.year, d2.month, d2.day).to_heb()
            for cands in [OCCASIONS.get((h2.month, h2.day))]:
                if cands:
                    sl = pick_slug(cands, tagmap)
                    if sl:
                        on.setdefault(sl, d2.isoformat())
                        if sl not in tags:
                            tags.append(sl)
        # An occasion on the Sunday after this Shabbos begins on Motzei
        # Shabbos, and this Shabbos is its erev; but the page does not turn
        # over to the next week until Sunday's date, so the farbrengen on
        # Motzei Shabbos was being met by a page that did not know the day.
        # Found at the run of 25 November 2026: Yud-Tes Kislev 5787 falls on
        # Sunday 29 November and sat only on Vayeishev's week, out of reach
        # all through Shabbos Vayishlach, 18 Kislev. It goes on both weeks;
        # its `on` date keeps it from being treated as past on either.
        d2 = sat + datetime.timedelta(days=1)
        h2 = dates.GregorianDate(d2.year, d2.month, d2.day).to_heb()
        cands = OCCASIONS.get((h2.month, h2.day))
        if cands:
            sl = pick_slug(cands, tagmap)
            if sl:
                on.setdefault(sl, d2.isoformat())
                if sl not in tags:
                    tags.append(sl)
        # An occasion that began before this week's Sunday and is still
        # running. The scan above only meets an occasion on its first day, so
        # Chanukah 5787, which begins on Shabbos 5 December, was on Vayeishev's
        # week and gone from Mikeitz's — the week that is Chanukah from its
        # Sunday to its Shabbos. Found 28 November 2026. `on` keeps the first
        # day, so the week entry can still say when it runs out.
        sunday = sat - datetime.timedelta(days=6)
        for back in range(1, max(LASTS.values())):
            d2 = sunday - datetime.timedelta(days=back)
            h2 = dates.GregorianDate(d2.year, d2.month, d2.day).to_heb()
            cands = OCCASIONS.get((h2.month, h2.day))
            sl = pick_slug(cands, tagmap) if cands else None
            if sl and back < LASTS.get(sl, 1):
                on.setdefault(sl, d2.isoformat())
                if sl not in tags:
                    tags.append(sl)
        hsat = hd.to_heb()
        # The Shabbos after Simchas Torah (Bereishis, 24-29 Tishrei) belongs to
        # the year ahead, not to the month behind it: "V'Yaakov halach
        # l'darko." It drops the Tishrei tag and, being Shabbos Mevarchim,
        # takes Cheshvan's instead (MEVARCHIM_TAGS). Shabbos Mevarchim is the
        # last Shabbos of the month, so the next one falls in the new month;
        # 30 Tishrei is itself Shabbos Mevarchim, being still Tishrei.
        month_c = [MONTH_TAGS.get(hsat.month)]
        if hsat.month == 7 and hsat.day > 23:
            month_c = []
        n7 = sat + datetime.timedelta(days=7)
        hn = dates.GregorianDate(n7.year, n7.month, n7.day).to_heb()
        if hn.month != hsat.month and hsat.month != 6:
            month_c.append(MEVARCHIM_TAGS.get(hn.month))
        for cands in month_c:
            if cands:
                sl = pick_slug(cands, tagmap)
                if sl and sl not in tags:
                    tags.append(sl)
        # Shabbos Shuva: the Shabbos that falls inside the Ten Days, 3–9
        # Tishrei. Two things follow from it, and neither comes out of the
        # scan above. The day itself has no fixed date, so it has no entry in
        # OCCASIONS; and Yom Kippur, 10 Tishrei, always falls in the days
        # AFTER this Shabbos, so the backward six-day scan first reports it
        # on the Shabbos that follows the fast — days late for a reader
        # standing in the Ten Days. Both go to the front, Shuva first.
        if hsat.month == 7 and 3 <= hsat.day <= 9:
            front = []
            for cands in (["shabbos-shuva"], ["yom-kippur"]):
                sl = pick_slug(cands, tagmap)
                if sl:
                    if sl in tags:
                        tags.remove(sl)
                    front.append(sl)
            tags = front + tags
        until = {t: (datetime.date.fromisoformat(d0)
                     + datetime.timedelta(days=LASTS[t] - 1)).isoformat()
                 for t, d0 in on.items() if LASTS.get(t, 1) > 1}
        sched.append({"w": sat.isoformat(), "p": pname or "", "tags": tags,
                      "ptag": psl, "on": on, "until": until,
                      "labels": {t: label_for(t, LABELS, pname, psl) for t in tags},
                      "hd": "%d %s %d" % (hsat.day, hsat.month_name(), hsat.year)})
        for t in tags:
            need.update(tagmap.get(t, [])[:14])
        day += datetime.timedelta(days=7)

    # ---- evergreen pool: strong, always-relevant departments
    # moshiach-science is in this list so the department reaches the landing on
    # its own, in the same card as everything else. It is a round robin, so a
    # 28-article department takes one slot per pass and never crowds the row.
    # The whole department also has its own page at /science/, where each piece
    # sits beside the live wire.
    pools = [tagmap.get(t, [])[:12] for t in
             ["moshiach-geula", "shleimus-ha-aretz", "chai-vkayam", "miracle-story",
              "beis-hamikdash", "chinuch", "igrot-kodesh", "rebbe", "moshiach-science"]]
    ever = []
    for i in range(12):                      # round robin, so no single column
        for pool in pools:                   # can monopolise the top of the pool
            if i < len(pool) and pool[i] not in ever:
                ever.append(pool[i])
    need.update(ever)

    # ---- resolve articles
    arts = {}
    for s in sorted(need):
        a = read_article(s)
        if a and not looks_broken(a):
            arts[s] = a
    # drop dead references
    for t in list(tagmap):
        tagmap[t] = [s for s in tagmap[t] if s in arts][:14]
    ever = [s for s in ever if s in arts]

    keep = {t: v for t, v in tagmap.items() if v}
    # which date-bound tags each article carries, so nothing shows out of season
    season = {}
    for t, slugs in keep.items():
        c = SEASON_ALIAS.get(t, t)
        if c in SEASON_TAGS:
            for s in slugs:
                if c not in season.get(s, []):
                    season.setdefault(s, []).append(c)
    def have(f):
        return os.path.isfile(os.path.join(ROOT, "storage", "art", f))
    artmap = {
        "season": {t: "storage/art/" + f for t, f in SEASON_ART.items() if have(f)},
        "dept": {d: "storage/art/" + f for d, f in DEPT_ART.items() if have(f)},
    }
    head_of, parts_of = find_series(arts)
    data = {"built": today.isoformat(), "articles": arts, "tags": keep,
            "evergreen": ever, "season": season, "art": artmap, "schedule": sched,
            # worked out once here so the page and the script that re-renders it
            # for the visitor's own week cannot disagree about it
            "series": head_of, "parts": parts_of}
    outp = os.path.join(ROOT, "assets", "weekly.json")
    with open(outp, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, separators=(",", ":"))
    print("weekly.json: %d articles, %d tags, %d weeks (%.0f KB)"
          % (len(arts), len(keep), len(sched), os.path.getsize(outp) / 1024))
    render_landing(data)
    return data

# --------------------------------------------------------------------- landing
def week_for(data, today=None):
    today = today or datetime.date.today()
    for w in data["schedule"]:
        if datetime.date.fromisoformat(w["w"]) >= today:
            return w
    return data["schedule"][-1]

PART_RX = re.compile(r"-part-(\d+|i{1,3}|iv|v)$")
ROMAN = {"i": 1, "ii": 2, "iii": 3, "iv": 4, "v": 5}

def _part_no(tok):
    tok = tok.lower()
    return int(tok) if tok.isdigit() else ROMAN.get(tok, 0)

def find_series(articles):
    """Bind an article to its own later parts.

    Two shapes occur in the archive. Sometimes both parts carry the marker
    (putin-and-plowshares-part-1 and -part-2). More often only the later one
    does and the opening part is the bare slug: learn-to-yearn-for-the-beis-
    hamikdash in #1126, then ...-part-2 in #1127.

    The bare slug is accepted as the opening only when it ran in an earlier
    issue. the-dream-of-exile-part-2 is #841 while the-dream-of-exile is #980,
    which makes those two pieces that happen to share a name rather than a
    series, and pairing them would send a reader backwards.

    Returns (head_of, parts_of): every member slug mapped to the opening part,
    and every opening part mapped to its ordered [[n, slug], ...].
    """
    groups = {}
    for s in articles:
        m = PART_RX.search(s)
        if m:
            groups.setdefault(s[:m.start()], {})[_part_no(m.group(1))] = s
    head_of, parts_of = {}, {}
    for base, parts in groups.items():
        if 1 not in parts and base in articles:
            later = articles[parts[min(parts)]].get("i") or 0
            if (articles[base].get("i") or 0) <= later:
                parts[1] = base
        if len(parts) < 2:
            continue
        ordered = [[n, parts[n]] for n in sorted(parts)]
        head = ordered[0][1]
        for _, s in ordered:
            head_of[s] = head
        parts_of[head] = ordered
    return head_of, parts_of

def collapse_series(slugs, head_of):
    """One card for a series, and it is the opening part.

    The week's tags hand back both halves of a two-part interview, and the
    tag order decided which came first — which is how part 2 ended up above
    part 1 on the page, with the same dek under each."""
    out, seen = [], set()
    for s in slugs:
        s = head_of.get(s, s)
        if s not in seen:
            seen.add(s); out.append(s)
    return out

def half_of_week(wk, today=None):
    """Which half of the run-up to Shabbos we are in: 0, then 1 from Wednesday.

    The week's picks are settled by the week entry, so a reader who came on
    Sunday and came back on Thursday met the same page — which is what a page
    looks like when it has stopped moving. The second half takes the next
    pieces out of the same week's pool instead."""
    today = today or datetime.date.today()
    return 0 if (datetime.date.fromisoformat(wk["w"]) - today).days > 3 else 1

def week_tags(wk, today=None):
    """The week's tags, less any occasion already behind the reader.

    The order matters: the page leads on the first tag that has a picture, so
    whichever occasion stands first runs the week. On the week of 15 Tishrei
    that is Yom Kippur, which falls on the Monday, and by Wednesday the page
    would still be opening on the fast while Sukkos comes in on Friday night.
    Moving it to the back was not enough — a Yom Kippur card still sat on the
    Sukkos page — so once it has passed it leaves the week altogether. The day
    itself is never dropped: a fast is the fast until it is out."""
    today = today or datetime.date.today()
    on = wk.get("on") or {}
    until = wk.get("until") or {}
    tags = wk.get("tags") or []
    past = [t for t in tags if until.get(t, on.get(t, "9999")) < today.isoformat()]
    live = [t for t in tags if t not in past]
    # An occasion that is today, or begins tomorrow, runs the page. The parsha
    # stood first in every week's list, so on Yud-Tes Kislev 5787 (Sunday
    # 29 November, the first day of Vayeishev's week) the page would have
    # opened on Vayeishev with the day itself in second place. He asked on
    # Motzaei Shabbos 28 November that 19 Kislev come first. The day leads
    # from its erev until it is out; then the parsha takes the page back.
    tomorrow = (today + datetime.timedelta(days=1)).isoformat()
    front = [t for t in live if t in on and on[t] <= tomorrow]
    return front + [t for t in live if t not in front]

# How many days an occasion runs, where it is more than one. The schedule
# records the first day in `on`; without this the tag left the week the
# morning after, and 20 Kislev opened on a page that had dropped Yud-Tes Kislev.
LASTS = {"yud-tes-kislev": 2, "chanukah": 8}

SLUG_HREF = re.compile(r"^(?:/)?articles/([a-z0-9-]+)\.html$")

def pinned_slugs():
    """Articles the editor has placed by hand, in the feature slot or the
    spotlight.

    Nothing stopped the week's automatic picks from choosing one of these as
    well, so a piece could lead the page and sit in the editor's slot at the
    same time — which is how "Looking for Light" came to be on the landing
    twice. External links contribute nothing here; only our own articles can
    collide."""
    out = set()
    items = (FEATURE if isinstance(FEATURE, list) else ([FEATURE] if FEATURE else []))
    sp = SPOTLIGHT or {}
    for it in list(items) + list(sp.get("items", [])):
        m = SLUG_HREF.match((it or {}).get("href", "") or "")
        if m:
            out.add(m.group(1))
    for a in reel_more():
        out.add(a["s"])
    return out

def pick(data, wk, n=7, half=0, skip=()):
    """The week's own material first, topped up from the evergreen pool so a
    thin parsha week still fills the page.

    The top-ups are filtered by season: a piece tagged Sukkos has no business
    on the page in Av. Anything carrying a date tag other than this week's own
    is held back until its time comes round.

    `half` turns the week's own pool over midweek, so the page moves twice a
    week off one build rather than once."""
    season = data.get("season", {})
    tags = week_tags(wk)
    here = set(tags)

    def in_season(s):
        tags = set(season.get(s, []))
        return (not tags) or bool(tags & here)

    head_of = data.get("series", {})
    # Anything the editor has already placed by hand counts as taken.
    out, seen, why = [], set(skip), {}
    weekpicks = []
    # Take one from each of the week's tags in turn rather than emptying the
    # first. Ki Seitzei has more than seven pieces to itself, so a straight
    # walk gave the whole page one chip repeated seven times and Elul — which
    # is the half of the date most readers are actually living in — never
    # appeared at all. The parsha still leads each cycle, so it stays the
    # larger share.
    # A piece can sit under this week's parsha and still be a Sukkos piece;
    # the date tag wins either way.
    # A later part is folded onto its opening here, before anything is chosen,
    # so a series takes one slot rather than two and takes it in order.
    # The same sicha was run more than once (#852 and again in #1042, under
    # its own slug each time), and both reprints sat side by side on the Noach
    # page under one headline. A headline already taken counts as seen.
    def title_key(s):
        return re.sub(r"\W+", "", (data["articles"].get(s, {}).get("t") or s).lower())
    titles = set()
    lists = [[head_of.get(s, s) for s in data["tags"].get(t, []) if in_season(s)]
             for t in tags]
    for i in range(max((len(L) for L in lists), default=0)):
        for t, L in zip(tags, lists):
            if i < len(L) and L[i] not in seen and title_key(L[i]) not in titles:
                seen.add(L[i]); titles.add(title_key(L[i]))
                weekpicks.append(L[i]); why[L[i]] = t

    # A standing place for the strands that do not expire. The parsha turns
    # over every week; the magazine's argument about the Land, and its own
    # editorial voice, are current in any week — and a page that is only parsha
    # reads like a bulletin rather than a magazine. Rotated by week, so it is a
    # different piece each time instead of the same one forever.
    wknum = datetime.date.fromisoformat(wk["w"]).toordinal() // 7
    standing = []
    for t in STANDING:
        # Reject the broken headings here rather than downstream. Four of the
        # fourteen shleimus ha'aretz pieces open with a line of body text as
        # their <h1>, and if one of those wins the rotation the filter further
        # down drops it and the strand simply vanishes for that week — the slot
        # would be silently empty in exactly the weeks it was wanted.
        pool = [h for h in (head_of.get(s, s) for s in data["tags"].get(t, [])
                            if in_season(s))
                if h not in seen and reads_as_headline(data["articles"].get(h, {}))]
        if pool:
            s = pool[wknum % len(pool)]
            seen.add(s); standing.append(s); why[s] = t

    # Midweek, start further into the week's own pool. Ki Seitzei and Tishrei
    # carry far more than seven pieces each, so this brings up material that
    # would otherwise wait a year for its week to come round again.
    if half and len(weekpicks) > 7:
        weekpicks = weekpicks[3:] + weekpicks[:3]

    # Interleaved rather than appended: the parsha alone can fill all seven
    # slots, and anything added after that never survives the cut.
    out = (weekpicks[:2] + standing[:1] + weekpicks[2:4]
           + standing[1:] + weekpicks[4:])
    if len(out) < n:
        ev = data["evergreen"]
        if ev:
            # rotate the pool by week so it isn't the same picks forever
            off = (datetime.date.fromisoformat(wk["w"]).toordinal() // 7) % len(ev)
            for i in range(len(ev)):
                s = head_of.get(ev[(off + i) % len(ev)], ev[(off + i) % len(ev)])
                if s in seen:
                    continue
                if not in_season(s):
                    continue          # out of season — wait for its week
                seen.add(s); out.append(s)
                if len(out) >= n:
                    break
    pick.why = why
    return out[:n]

def esc(s):
    return html.escape(str(s or ""), quote=True)

# ------------------------------------------------------------------- our own
# The landing is an archive: before this, the newest thing on it ran in #1186,
# in 2019. These are the pieces he is writing now, on moshiach101, so the front
# page has something from this week on it.
#
# Fetched HERE, at build time, and cached. The browser never calls Blogger: it
# is cross-origin, and the public CORS proxies that moshiach101 itself leans on
# were all failing on 9 October. A build-time fetch cannot fail for a reader,
# and if the feed is down when we build, the cache from last time still shows.
NOW_FEED  = "https://www.moshiach101.info/feeds/posts/default?alt=json&max-results=10"   # ten, so that some are left when a festival's pieces come down
NOW_CACHE = os.path.join(ROOT, "assets", "moshiach101.json")
NOW_HOME  = "https://www.moshiach101.info/"

def _now_art(entry):
    """Blogger writes whatever size the editor inserted — /w640-h416/ on the
    France post. Ask for the original instead of stretching a thumbnail."""
    body = (entry.get("content") or {}).get("$t", "")
    m = re.search(r'<img[^>]+src=["\']([^"\']+)["\']', body, re.I)
    u = m.group(1) if m else ((entry.get("media$thumbnail") or {}).get("url") or "")
    if not u:
        return ""
    u = re.sub(r"/(?:s\d+|w\d+-h\d+)(?:-[a-z]+)?/", "/s1600/", u)
    return re.sub(r"=[sw]\d+(?:-h\d+)?(?:-[a-z]+)?$", "=s1600", u)

def _now_open(entry):
    """The first paragraph is rarely the opening: Blogger leaves an &nbsp;
    paragraph above the image and the caption table adds its own. Take the
    first one that is actually a sentence, and never a photo credit."""
    body = (entry.get("content") or {}).get("$t", "")
    for raw in re.findall(r"<p[^>]*>(.*?)</p>", body, re.S | re.I):
        txt = html.unescape(re.sub(r"<[^>]+>", " ", raw))
        txt = re.sub(r"\s+", " ", txt).strip()
        if len(txt) >= 60 and not re.match(r"(?i)^photo[\s:]", txt):
            return txt
    return ""

def _now_trim(t, n=190):
    if len(t) <= n:
        return t
    cut = t[:n]
    sp = cut.rfind(" ")
    return cut[:sp if sp > 0 else n].rstrip(",;:") + "…"

# The week's piece goes out first as the Tree of Life newsletter, on Friday, and
# onto Moshiach 101 afterwards. Issue Thirty ("The Masses Are With Us",
# 27 November 2026) reached the blog a day late, on Motzaei Shabbos, and until
# then this band stood on the piece of the week before; he asked why the latest
# newsletter was not on the landing. So the band also reads the newsletter's
# own list of issues. When the newest issue has no post yet, it leads the band
# from the newsletter; once the post is up, the post takes its place.
TOL_HOME     = "https://thetreeoflifebooks.com/"
TOL_MANIFEST = TOL_HOME + "assets/newsletter/manifest.json"
TOL_PAGE     = TOL_HOME + "newsletter.html"

_NOW_STOP = set("a an the of in on at to for from with by and or is are was".split())

def _now_words(t):
    return {w for w in re.sub(r"[^a-z0-9 ]", " ", (t or "").lower()).split()
            if len(w) > 2 and w not in _NOW_STOP}

def _now_same(a, b):
    """The blog title is not always the issue's: issue 27 ran as "Everything
    Given for the Final Shlichus" and the post as "Everything for the Final
    Shlichus". Same piece if the shorter title's words sit inside the other."""
    wa, wb = _now_words(a), _now_words(b)
    if not wa or not wb:
        return False
    return len(wa & wb) / float(min(len(wa), len(wb))) >= 0.6

# A FINISHED FESTIVAL COMES DOWN (his word, 15 December 2026, "we cant have any
# chanuka on the landing", and for every landing on the 17th). A piece that names
# a festival which has ended leaves this band; it stays where it was published.
sys.path.insert(0, os.path.join(os.path.expanduser("~"), ".claude", "tools"))
try:
    from season_over import over as season_over, AFTER as _FESTIVALS
except Exception as e:                 # never fail a front page over this
    print("season_over not loaded (%s)" % e)
    _FESTIVALS = []
    def season_over(text, today=None):
        return False

def _festivals_in(body):
    """The festivals a post names anywhere, by the word it uses. The band shows
    one trimmed sentence; "At the Door, on the Outside" is a Chanukah piece whose
    first 190 characters never say so."""
    txt = re.sub(r"<[^>]+>", " ", html.unescape(body or ""))
    hits = [re.findall(rx, txt, re.I) for rx, _ in _FESTIVALS]
    return " ".join(h[0] for h in hits if len(h) >= 3)      # three times: about it, not in passing

NOW_DAYS = 14      # a band called "New writing" does not lead on anything older
TT_HOME  = "https://torah.today"

def tt_current(timeout=20):
    """torah.today's own article for this week, when nothing newer is left to
    lead the band. Read live, like the Hebrew page does. Never raises."""
    import urllib.request
    today = datetime.date.today()
    try:
        req = urllib.request.Request(TT_HOME + "/pieces/articles/index.json",
                                     headers={"User-Agent": "beismoshiach.org build", "Referer": TT_HOME + "/"})
        with urllib.request.urlopen(req, timeout=timeout) as r:
            arts = json.loads(r.read().decode("utf-8", "replace")).get("articles") or []
    except Exception as e:
        print("torah.today: articles not read (%s)" % e)
        return None
    for a in sorted(arts, key=lambda a: a.get("date") or "", reverse=True):
        try:
            age = (today - datetime.date.fromisoformat(a["date"])).days
        except Exception:
            continue
        if not 0 <= age <= 7 or a.get("href") or a.get("low") or season_over(a["title"] + " " + (a.get("dek") or "")):
            continue
        if (a.get("kicker") or "").startswith("Tree of Life"):
            continue                   # the newsletter comes in by its own door
        print("torah.today: %s (%s) leads the band" % (a["title"], a["date"]))
        return {"t": a["title"].upper(), "h": TT_HOME + "/article/?a=" + a["id"], "d": a["date"],
                "img": (TT_HOME + a["img"]) if a.get("img") else "", "x": _now_trim(a.get("dek") or ""), "src": "torah.today"}
    return None

def tol_newest(posts, timeout=20):
    """The newest issue as a band entry, or None when the blog already has it,
    when the newsletter cannot be read, or when the issue has no title yet.
    Never raises."""
    import urllib.request
    try:
        req = urllib.request.Request(TOL_MANIFEST, headers={"User-Agent": "beismoshiach.org build"})
        with urllib.request.urlopen(req, timeout=timeout) as r:
            issues = json.loads(r.read().decode("utf-8", "replace")).get("issues") or []
        issues = [i for i in issues if i.get("number") and i.get("date")]
        if not issues:
            return None
        it = max(issues, key=lambda i: i["number"])
        title = (it.get("subtitle") or "").strip()
        if not title or "CONFIRM" in title.upper():
            return None
        if season_over(" ".join(str(it.get(k) or "") for k in ("holiday", "subtitle", "deck", "summary"))):
            return None
        newest = max([p.get("d") or "" for p in posts] or [""])
        if newest >= it["date"] or any(_now_same(title, p.get("t")) for p in posts):
            return None                # the blog has this week's piece
        img = ""
        if it.get("pdf"):              # the issue's picture sits beside its PDF, when there is one
            u = TOL_HOME + "assets/newsletter/" + re.sub(r"\.pdf$", ".jpg", it["pdf"])
            try:
                rq = urllib.request.Request(u, method="HEAD", headers={"User-Agent": "beismoshiach.org build"})
                with urllib.request.urlopen(rq, timeout=timeout) as r:
                    if r.status == 200 and (r.headers.get("Content-Type") or "").startswith("image/"):
                        img = u
            except Exception:
                pass
        print("tree of life: issue %s (%s) has no post yet; it leads the band" % (it["number"], it["date"]))
        return {"t": title.upper(), "h": TOL_PAGE, "d": it["date"], "img": img,
                "x": _now_trim((it.get("summary") or "").strip()), "src": "Tree of Life"}
    except Exception as e:
        print("tree of life: newsletter list unreachable (%s)" % e)
        return None

def fetch_now(timeout=20):
    # The cache holds blog posts only, so the question is asked afresh at every
    # build and the stand-in leaves by itself when the post arrives.
    posts = _fetch_posts(timeout)
    lead = tol_newest(posts, timeout) if posts else None
    posts = ([lead] if lead else []) + [p for p in posts if not season_over(" ".join([p["t"], p["x"], p.get("f") or ""]))]
    def age(p):
        try:
            return (datetime.date.today() - datetime.date.fromisoformat(p["d"])).days
        except Exception:
            return 999
    if not posts or age(posts[0]) > NOW_DAYS:
        tt = tt_current(timeout)
        posts = [tt] + posts if tt else []      # nothing current: the band comes down
    return posts

def _fetch_posts(timeout=20):
    """Return the newest posts, and keep a copy. Never raises: a front page
    that fails to build because a blog was slow is a worse outcome than a
    front page carrying last week's three pieces."""
    import urllib.request
    posts = []
    try:
        req = urllib.request.Request(NOW_FEED, headers={"User-Agent": "beismoshiach.org build"})
        with urllib.request.urlopen(req, timeout=timeout) as r:
            d = json.loads(r.read().decode("utf-8", "replace"))
        for e in (d.get("feed", {}).get("entry") or []):
            href = ""
            for L in e.get("link", []):
                if L.get("rel") == "alternate":
                    href = L.get("href", "")
            posts.append({
                "t": (e.get("title") or {}).get("$t", "").strip(),
                "h": href,
                "d": (e.get("published") or {}).get("$t", "")[:10],
                "img": _now_art(e),
                "x": _now_trim(_now_open(e)),
                "f": _festivals_in((e.get("content") or {}).get("$t", "")),
            })
        posts = [p for p in posts if p["t"] and p["h"]]
        if posts:
            with open(NOW_CACHE, "w", encoding="utf-8") as f:
                json.dump(posts, f, ensure_ascii=False, indent=1)
            print("moshiach101: %d posts, newest %s" % (len(posts), posts[0]["d"]))
            return posts
    except Exception as e:
        print("moshiach101: feed unreachable (%s)" % e)
    try:
        with open(NOW_CACHE, encoding="utf-8") as f:
            posts = json.load(f)
        print("moshiach101: using the cached %d" % len(posts))
    except Exception:
        posts = []
        print("moshiach101: nothing cached either, band omitted")
    return posts

# No press photo goes on this site (the takedowns of December 2026), a public-domain one included.
# A piece whose picture is one runs as type; the same file name comes in with the Blogger post.
NO_PRESS_PICS = ("issue-35-shmos",)

def now_html(posts):
    """Lead piece with its picture and opening, the rest as titles beside it."""
    if not posts:
        return ""                      # say nothing rather than show a hole
    a = posts[0]
    def when(iso):
        try:
            return datetime.date.fromisoformat(iso).strftime("%-d %B %Y")
        except Exception:
            try:
                return datetime.date.fromisoformat(iso).strftime("%d %B %Y").lstrip("0")
            except Exception:
                return iso
    lead = (
        '<a class="now-lead" href="{h}" target="_blank" rel="noopener">'
        '{fig}<div class="now-txt"><h2>{t}</h2>{x}'
        '<p class="now-when">{d} &middot; {src}</p></div></a>'
    ).format(
        h=esc(a["h"]), t=esc(a["t"]), src=esc(a.get("src") or "Moshiach 101"),
        fig=('<figure><img src="%s" alt="" loading="lazy"></figure>' % esc(a["img"])) if a["img"] and not any(x in a["img"] for x in NO_PRESS_PICS) else "",
        x=('<p class="now-open">%s</p>' % esc(a["x"])) if a["x"] else "",
        d=esc(when(a["d"])))
    rest = "".join(
        '<a href="{h}" target="_blank" rel="noopener"><span class="nr-t">{t}</span>'
        '<span class="nr-w">{d}</span></a>'.format(h=esc(p["h"]), t=esc(p["t"]), d=esc(when(p["d"])))
        for p in posts[1:4])
    return ('\n  <p class="kick">New writing</p>\n'
            '  <section class="now reveal" aria-label="New writing">{lead}'
            '<div class="now-rest">{rest}</div></section>\n').format(lead=lead, rest=rest)

# ------------------------------------------------------------------- featured
# One hand-picked piece, held under the lead until it is changed here. The rest
# of the page re-picks itself every week from the archive; this does not, which
# is the point of it — it is the editor's slot.
#
# It sits in its own element, so the script that re-renders the page for the
# visitor's own week leaves it alone: that script rewrites #lead and #cards and
# nothing else.
#
# Set FEATURE = None to take it down.
# ------------------------------------------------------------------- memorial
# Sits above the week, before anything else on the page. Set MEMORIAL = None to
# take it down. Every fact below is sourced: the biography from this archive's
# own reporting in #848, the dates and family from COLlive, CrownHeights.info
# and Anash, which agree; the tributes are quoted as printed from COLlive and
# CrownHeights.info and link back to them.
MEMORIAL = {
    # The portrait is the left panel of the composite that ran in #1165, lifted
    # out at full size: the archive's only other copy of it is 150px wide.
    "img": "storage/featured/lipskier-portrait.jpg",
    "caption": "",
    # a”h, not z”l and not OBM. This magazine has written a”h after a name 112
    # times and z”l fourteen; Anash writes AH, which is the same ע"ה. COLlive
    # and CrownHeights.info write OBM, which is the English of it.
    "name": "Rabbi Avrohom Levi Lipskier a”h",
    "dates": "15 Adar I 5700 — 28 Elul 5786",
    "lede": "Rabbi Avrohom Levi Lipskier a”h, mashpia and rosh yeshiva, of Crown "
            "Heights, passed away on Thursday, 28 Elul, at the age of 86. He "
            "taught baalei t’shuva for more than sixty years, beginning before "
            "there was a yeshiva to teach them in.",
    "body": [
        "He was born in Kutaisi, Georgia, to R’ Yankel and Teibel Lipskier. The "
        "family left the Soviet Union and reached America in 5708. He learned in "
        "770, and in 5722 was sent to Brunoy, France.",

        "In 1962, while he was still a bochur learning for smicha, young men "
        "began wandering into 770 — long hair, no Jewish schooling behind them, "
        "tired of what they had and unable to say what they were looking for. "
        "The neighbourhood was wary of them. He was not. He learned with them "
        "one at a time, then in small groups, then in a class he ran in 770 "
        "itself, which at the time struck people as the strangest thing in the "
        "building. Rabbi Yisroel Jacobson, the mashpia to the rabbinical "
        "students, told him to keep at it, and the next year opened Hadar "
        "HaTorah with the Rebbe’s blessing and put him in front of it as its "
        "main teacher. It was the first baal t’shuva yeshiva.",

        "The Rebbe held it close. Of these bochurim the Rebbe said "
        "<em>meine kinder</em> — my children; and when Hadar HaTorah came up "
        "in conversation the Rebbe said, <em>Ich hob gemacht di yeshiva</em>, "
        "I made the yeshiva. Rabbi Lipskier stood in that place for the next "
        "six decades, and he behaved as though every young man who walked in "
        "was being handed to him by name.",

        "He married Cirel, daughter of the shliach Reb Berel Baumgarten. He "
        "taught at Hadar HaTorah until 1967, then went on shlichus to Milan. In "
        "1972 he wrote to the Rebbe about an offer to work on college campuses, "
        "and the Rebbe told him to accept it.",

        "That year he advertised a summer programme in Morristown, Live and "
        "Learn. Rabbi Gurary of Buffalo telephoned to say he was bringing five "
        "students down to Crown Heights for Shavuos, and that unless they went "
        "straight on to learn in Morristown they would scatter and be lost. The "
        "five came ten days early. One of them, Avrohom Schwarzberg, wanted to "
        "stay on and wrote to the Rebbe, who answered that since he had been "
        "successful where he was, he should stay. That was the beginning of "
        "Yeshivas Tiferes Bachurim, which he led for decades. In 5760 he founded "
        "Yeshivas Tiferes Menachem in Sea Gate.",

        "The men who came were of every kind and every age: college students, "
        "Russian immigrants, professionals, university researchers, servicemen "
        "out of the forces. Some arrived unable to read Hebrew. Some stayed "
        "years, some a fortnight, some came back each winter break. He put the "
        "original texts straight into their hands and taught them the language "
        "and the reasoning to read them, on the principle that learning which "
        "does not move a man to do a mitzva and help another Jew has not "
        "finished its work. He carried an inviting smile and he gave each of "
        "them his whole attention, and whatever else they left with, they left "
        "warmer than they came.",

        "Asked in 2012 what he was trying to give his students, he named the "
        "study and practice of Chassidus and a deep attachment to the Rebbe, and "
        "said that what this produced was not followers but leaders. He did not "
        "speak of them as his students at all in later years, but as colleagues "
        "holding the same commission.",

        "He farbrenged with his talmidim almost daily for years, until the pace "
        "slackened to weekly and they took to knocking on his door to ask for "
        "more. Those farbrengens are the first thing his talmidim bring up. "
        "They ran to three and four in the morning and ended with a man being "
        "carried off to the mikva, and being the one carried is remembered as "
        "a privilege. So are the notes. He would write a chit to Flamm’s for a "
        "hat, to the optician for glasses, to the men’s shop for a suit, so "
        "that a bochur who had arrived with nothing could be dressed like "
        "everybody else. One who came shaving with a blade found an electric "
        "razor had been bought for him; when the beard came in, he gave the "
        "razor back. That a mashpia, whose brief was supposedly the soul, "
        "spent his afternoons on hats and glasses was itself the lesson, and "
        "the men watching took it as one.",

        "He was in 770 on Gimmel Tammuz 5754. Within a day or two he "
        "gathered his students at Tiferes Bachurim into a classroom and put in "
        "front of them a compilation of the Rebbe’s teachings, set out so that "
        "the Rebbe’s own response to the passing of the Rebbe Rayatz after Yud "
        "Shvat 5710 stood beside the day they were in: the talks published, the "
        "spreading of Chassidus demanded faster, Yaakov Avinu lo meis, that "
        "Jacob our father did not die, the bond deeper rather than ended. He "
        "gave them an order of work to "
        "follow. A therapist had been handing out business cards at the Ohel "
        "that week, on the assumption that Lubavitch was on its way to "
        "mourning. His students went back to learning.",

        "The levaya passed 770 at three o’clock on the day of his passing, and "
        "he was buried at Old Montefiore, near the Ohel. He is survived by his "
        "wife Cirel; by Mrs. Chani Kaminetzky of Dnipro, Rabbi Mendel Lipskier "
        "of Sherman Oaks, Mrs. Dinie Mangel of Cherry Hill, Mrs. Shternie "
        "Backman of Glendale, Mrs. Chaya Mushka Silberberg of Crown Heights and "
        "R’ Berel Lipskier of Crown Heights; by grandchildren and "
        "great-grandchildren; and by seven siblings.",

        {"img": "storage/images-5/1098/Avrohom Levi Lipskier.jpg",
         "caption": "Kislev 5778, Ramot Dalet, Yerushalayim: about fifty of his "
                    "alumni at a farbrengen with him on his visit to Eretz "
                    "Yisroel. They agreed that evening to keep gathering."},

        "What he built is still running. His talmidim teach, run yeshivos, sit "
        "as rabbonim and serve as shluchim the world over, and many took "
        "ordinary work and built Jewish homes with it. When he came to Eretz "
        "Yisroel in Kislev 5778, about fifty of them filled a shul in Ramot "
        "Dalet to farbreng with him, and before the evening was out they had "
        "agreed to keep gathering. The order of work he put in front of his "
        "students in that classroom in Tammuz 5754 is the one they are still "
        "following, and it runs until Moshiach is revealed.",
    ],
    "pull": "Men came to his door unable to read Hebrew and went out as "
            "teachers, shluchim and rabbonim. He kept it open for sixty years.",
    "quotes": [],
    # His own shiurim, which the yeshiva has put online at tiferes.org. The
    # recordings are his; the transcripts beside them are machine-made and
    # rough on Hebrew and Yiddish, so nothing from them is quoted here — the
    # block says what is there and sends the reader to hear it.
    "shiurim": {
        "href": "https://www.tiferes.org/video/",
        "kicker": "In his own voice",
        "title": "Twenty of his shiurim, online",
        "note": "Yeshivas Tiferes Menachem has recovered the recordings from "
                "its archive and put them up. The yeshiva’s doors are closed; "
                "this is what is still open.",
        "groups": [
            ("A maamar of 5709 on the avodah of Elul and t’shuva",
             "Taught over seven sessions: the neshama that comes down into a "
             "body as a debtor who can pay only half, and a creditor who "
             "forgives and by forgiving puts him back on his feet."),
            ("Likkutei Sichos, volume 24",
             "Elul, the Ten Days of T’shuva and Chai Elul — among them the "
             "Baal Shem Tov’s child who is lost, has no language to ask in, "
             "and cries out one sound; which is the shofar."),
            ("Shoftim 5751, and further sichos",
             "Two parts from the year of the sichos, and later shiurim from "
             "Sea Gate."),
        ],
    },
    # The stories his talmidim tell, quoted as printed and ordered so the ones
    # with something in them come first. All but the last were written under
    # COLlive's notice, where more than twenty of them wrote in overnight;
    # CrownHeights.info's own notice supplies the last.
    "tributes": [
        ("He was my teacher in 5743, he brought me closer to Torah and "
         "Chassidus, and the Rebbe. I will always remember when I shaved with "
         "a blade, he asked Rabbi Greenberg and bought me a 100 dollar "
         "electric razor; when I grew my beard I returned the electric razor "
         "to him.",
         "Kalman Leib", "COLlive",
         "https://collive.com/rabbi-avrohom-lipskier-86-obm/"),

        ("No one loved bochurim more than him. No one cared more than him. "
         "Who doesn’t remember the notes he would write to Flamms, to optic "
         "store, to Primo? The fact that a mashpia was doing all this was a "
         "great lesson to all of us. A lesson of true love and true "
         "spirituality — that start with caring about physical needs.",
         "Eli Nochum", "COLlive",
         "https://collive.com/rabbi-avrohom-lipskier-86-obm/"),

        ("Who can forget his lively (to say the least) farbrengens that ended "
         "at 3 or 4 in the morning with singing “Throw ’im in the mikvoh”?",
         "A talmid", "COLlive",
         "https://collive.com/rabbi-avrohom-lipskier-86-obm/"),

        ("I was thrown by him. What a zchus!",
         "A talmid", "COLlive",
         "https://collive.com/rabbi-avrohom-lipskier-86-obm/"),

        ("I am at loss of words to say. Rabbi Lipskier literally took me into "
         "Tiferes Bachurim with mesirus nefesh, and I owe him so much. He "
         "played a most important role, and mainly shliach, in what and who I "
         "am today. Only the best memories of those days.",
         "Nosson Blumes", "COLlive",
         "https://collive.com/rabbi-avrohom-lipskier-86-obm/"),

        ("His heart was pure love and appreciation for all his students and "
         "teachers. I had the privilege of being a teacher under his tutelage. "
         "He was my mentor and my friend.",
         "Rabbi Aryeh", "COLlive",
         "https://collive.com/rabbi-avrohom-lipskier-86-obm/"),

        ("What a light was Rabbi Lipskier for so many of us! Brought by the "
         "Rebbe but cared for by him and his staff. Rabbi Lipskier was an "
         "inspiration in many ways and aspects of Chassidic life but what "
         "stands out above all for me was he was a Chassid of the Rebbe.",
         "A talmid", "COLlive",
         "https://collive.com/rabbi-avrohom-lipskier-86-obm/"),

        ("Changed lives over and over for decades and decades. What a legend, "
         "chosid, and a great great man.",
         "A talmid, 2010", "COLlive",
         "https://collive.com/rabbi-avrohom-lipskier-86-obm/"),

        ("I was a student at Sea Gate between 1999–2000. I learned so much "
         "just by watching him.",
         "A talmid", "COLlive",
         "https://collive.com/rabbi-avrohom-lipskier-86-obm/"),

        ("He was directly responsible for much of what Chabad is today, more "
         "probably than many people realize. Some huge percentage of anash "
         "learned with him over the years.",
         "A talmid", "COLlive",
         "https://collive.com/rabbi-avrohom-lipskier-86-obm/"),

        ("Generations of students and their families remained connected to "
         "him, and he became a beloved and revered figure in thousands of "
         "Chabad homes around the world.",
         "", "CrownHeights.info",
         "https://crownheights.info/chabad-news/959753/"
         "bde-rabbi-avrohom-lipskier-86-obm/"),
    ],
    "more": [
        ("Renowned Mentor to the Baal Teshuva Movement Marks 50 Years — issue #848",
         "articles/renowned-mentor-to-the-baal-teshuva-movement-marks-50-years.html"),
        ("Tiferes Alumni Farbrengen in Yerushalayim — issue #1098",
         "articles/tiferes-alumni-farbrengen-in-yerushalayim-with-rabbi-lipskie.html"),
        ("Who Are You?! — issue #1173",
         "articles/who-are-you.html"),
        ("Be a Man – Of G-d — issue #1165",
         "articles/be-a-man-of-g-d.html"),
        ("The Final Push — Gimmel Tammuz 5786",
         "articles/the-final-push.html"),
    ],
}

# Shabbos Parshas Vayeira 5787 is 20 Cheshvan, the Rebbe Rashab's birthday.
# The piece is from #993 (Chabad History, staff): the Rebbe Rayatz's own
# account of his father's birth, told on this same Shabbos, Vayeira, Chaf
# Cheshvan 5706. It is not on the archive's 20-mar-cheshvan tag page, so the
# schedule cannot reach it; it goes in by hand. The dek is the article's own
# standfirst, verbatim; the picture is the article's own. Put up at the run
# of 25 October 2026 (14 Cheshvan).
#
# Came down at the run of 1 November 2026 (week of Chayei Sarah, 27 Cheshvan);
# kept below for the shape of an entry.
# The Kinus slot came down at the run of 15 November 2026 with the Kinus
# spotlight (one day ahead of its stated 16 November, since that run builds the
# page for Shabbos Vayeitzei, 21 November). Kept below for the shape of an entry.
# The 10 Kislev piece the week would want is already on the page as a card.
#
# Put up 19 November 2026, 9 Kislev 5787: "Many Waters", written for 9 and
# 10 Kislev (tools/build_many_waters.py). It is new and sits on no tag page,
# so the schedule cannot reach it; it goes in by hand. The dek is the
# article's own. Its picture, the Dobromysl road, is at
# storage/art/articles/many-waters.jpg (1 December 2026).
#
# Comes down at the first run after 10 Kislev: Sunday 22 November 2026.
#
# Came down at the run of 22 November 2026 (page for Shabbos Vayishlach,
# 18 Kislev); kept below for the shape of an entry.
# Yud-Tes Kislev 5787 (his ask, 28-29 November 2026: the drush "with a suitable
# pic on all the relevant landings for the next 3-4 days", and for the Chabad
# pages "a nice pic ... of the Rebbe smiling"). The article is his own new piece
# (tools/build_peaceful_warrior.py); it sits on no tag page, so it goes in by
# hand. The dek is the article's own. The picture is the close-up we hold at
# storage/rebbe.jpg, enlarged to storage/featured/rebbe-smiling.jpg; "figstyle"
# keeps the portrait to the height of the text beside it.
#
# "until" takes the slot off the page by itself on the visitor's own date, so
# it needs no run to come down: last day Wednesday 2 December 2026 (23 Kislev).
# Set FEATURE = None at the next run after that.
# Came down at the run of 6 December 2026 (26 Kislev, page for Shabbos Mikeitz),
# its "until" of 2 December past; kept as _FEATURE_PEACEFUL_WARRIOR_5787 below
# for the shape of an entry.
# The moon entry ("When the Moon Draws Near the Sun") came down at the run of
# 13 December 2026, its "until" of 12 December (2 Teves, last day of Chanukah)
# past.
# The four Teves entries (the Netanyahu piece, until 19 December; Hei Teves,
# until 16 December; the two for Asara B'Teves, until 20 December) came down
# at the run of 21 December 2026 (11 Teves, page for Shabbos Vayechi), every
# "until" past; kept as _FEATURE_TEVES_5787 below for the shape of an entry.
FEATURE = [
    # 20 Teves 5787, the Rambam's yahrzeit (his ask, 29 December 2026: "we need
    # something for 20 teves pl leave it up for 2 days at the top of the landing.
    # find something i wrote in the past"). His own translation of the Rebbe's
    # address of Shabbos Parshas Truma 5741 on the Rambam's closing law, from
    # #1153. The words in quotation marks are the article's, letter for letter.
    # On the page from erev 20 Teves (Tuesday 29 December) through the day
    # (Wednesday 30 December), on the visitor's own date. No Hebrew page exists
    # for this sicha, so the Hebrew landing does not carry it.
    {
        "href": "articles/moshiach-for-the-child-in-you.html",
        "kicker": "20 Teves · The Rambam’s yahrzeit",
        "title": "Moshiach for the Child in You",
        "dek": "The Rambam closes his code of law with the days of Moshiach, when "
               "“delicacies [will be] commonly available, like dust.” In his address "
               "of Shabbos Parshas Truma 5741, the Rebbe explains that the Rambam "
               "“means to explain the concept of Moshiach even to the likes of children.”",
        "img": "storage/art/articles/moshiach-for-the-child-in-you.jpg",
        "meta": "Beis Moshiach #1153 · D’var Malchus · Translated by Rabbi Boruch Merkur",
        "from": "2026-12-29",
        "until": "2026-12-30",
        "first": True,
    },
]
_FEATURE_TEVES_5787 = [
    # 20 December 2026, 10 Teves, his word ("lead with a short vort from ... pg 230
    # of dm 5752 fn 36 ... at the top of the landing for today"). A vort is the
    # quotation itself: its words run in full and the link opens that page of the
    # sicha on torah.today. The Hebrew is note 36 letter for letter from the
    # print (Sefer HaSichos 5752 vol. 1, p. 230); the OCR drops a bracket, so
    # don't re-take it from there. The English is ours.
    {
        "vort": True,
        "href": "https://torah.today/mikraos/?coll=sichos&v=2&p=234",
        "kicker": "Asara B’Teves · A short vort",
        "title": "The Tenth of Teves: The Conception of Moshiach",
        "dek": "“The time of conception is (at the very least) seven months before "
               "the birth. Accordingly, it may be said that the time of Moshiach’s "
               "conception is on the Tenth of Teves, seven months before Tisha B’Av "
               "(the day of Moshiach’s birth).”",
        "img": "storage/art/geula.jpg",
        "meta": "The Rebbe, Asara B’Teves 5752 · Sefer HaSichos, p. 230, note 36",
        "from": "2026-12-20",
        "until": "2026-12-20",
        "first": True,
        "he": {"kicker": "עשרה בטבת · ווארט",
               "title": "זמן העיבור דמשיח – בעשרה בטבת",
               "dek": "„ולהעיר, שזמן העיבור הוא (לכל הפחות) ז׳ חדשים לפני הלידה, "
                      "ועפ״ז י״ל שזמן העיבור דמשיח הוא בעשרה בטבת, ז׳ חדשים לפני "
                      "תשעה באב (יום לידת משיח).”",
               "meta": "משיחות עשרה בטבת וש״פ ויחי ה׳תשנ״ב · ספר השיחות, ע׳ 230, הערה 36"},
    },
    # Asara B'Teves 5787, Sunday 20 December 2026 (his ask, 15 December). The
    # Rebbe's address of Asara B'Teves and Shabbos Vayechi 5752, from #948, his
    # own translation. The words in quotation marks are the article's, letter
    # for letter. The picture is the site's own stone wall (storage/art/av.jpg).
    # "from" keeps it off the page until its erev, on the visitor's own date, so
    # it can go out before Shabbos; it leaves when the fast day is over.
    {
        "href": "articles/iron-in-yerushalayim-1.html",
        "kicker": "Asara B’Teves",
        "title": "Iron in Yerushalayim",
        "dek": "From the Rebbe’s address of Asara B’Teves and Shabbos Vayechi "
               "5752: the iron of the siege of Yerushalayim “will be replaced by "
               "the ultimate expression of ‘barzel,’ in the holy sense, with the "
               "construction of the Third Beis HaMikdash.”",
        "img": "storage/art/av.jpg",
        "meta": "Beis Moshiach #948 · D’var Malchus",
        "from": "2026-12-19",
        "until": "2026-12-20",
        "first": True,
        "he": {"slug": "588673492229", "kicker": "עשרה בטבת",
               # the page's headline was clipped at import; this is the diary's
               # own heading, which the builder checks against the page
               "title": "יום ראשון, עשרה בטבת - ייהפך לששון ולשמחה"},
    },
    # 15 December 2026, 5 Teves 5787, his word ("slip in 5 teves as the
    # feature"). From #1050: chassidim who were in 770 tell of the s'farim case
    # and the day of the ruling. The dek is the article's own, verbatim; the
    # picture is the article's own, its white scan edge cropped. "he" names the
    # Hebrew page's piece for the same slot (tools/build_he_landing.py).
    # Stands through the 16th, so it is up until the day is out everywhere.
    {
        "href": "articles/the-heavenly-court-decides-didan-natzach.html",
        "kicker": "Hei Teves",
        "title": "The Heavenly Court Decides – Didan Natzach!",
        "dek": "Beis Moshiach spoke with Chassidim who were in 770 when the "
               "s’farim episode ended in victory for the Rebbe and the Chassidim.",
        "img": "storage/featured/didan-natzach-770.jpg",
        "meta": "Beis Moshiach #1050 · Chabad History",
        "until": "2026-12-16",
        "first": True,
        "he": {"slug": "735907497121", "kicker": "ה׳ טבת"},
    },
    # 11 December 2026, his word ("do 1 and 2"): his truth-or-rumor piece on the
    # Rebbe and Netanyahu. Its one home is thetreeoflifebooks.com, so this is a
    # link out, not a copy (one piece, one home).
    # Shows through the week of Vayigash; comes down by itself after 19 December.
    # 13 December 2026, his word ("lead with this on all relevant pages ... make
    # sure pic is included"): it now opens the page, above the week's lead, on
    # the article's own photograph (Rabbi Nachshon and Rabbi Taub with their
    # albums; Yaakov Kanyas / Beis Moshiach), copied into storage/featured/.
    {
        "href": "https://thetreeoflifebooks.com/articles/rebbe-netanyahu-keys.html",
        "kicker": "Truth or Rumor",
        "title": "Did the Rebbe Tell Netanyahu He Would Rule Until Moshiach?",
        "dek": "A line said to be the Rebbe’s, that Netanyahu will stay in office "
               "until he hands the keys to Moshiach, is going around again. What "
               "the Rebbe is on record as telling him, and where the line about "
               "the keys comes from.",
        "img": "storage/featured/nachshon-taub-albums.jpg",
        "meta": "Rabbi Boruch Merkur · The Tree of Life",
        "until": "2026-12-19",
        "first": True,
    },
]
_FEATURE_PEACEFUL_WARRIOR_5787 = [
    {
        "href": "articles/the-peaceful-warrior.html",
        "kicker": "Yud-Tes Kislev",
        "title": "The Peaceful Warrior",
        "dek": "Moshiach fights the wars of G-d and is victorious, the Rambam "
               "writes. The Mitteler Rebbe explains that he is a warrior of "
               "peace: he wins with no war at all, as in the verse “He "
               "redeemed my soul in peace,” which the Alter Rebbe was saying "
               "when he was freed on 19 Kislev.",
        "img": "storage/featured/rebbe-smiling.jpg",
        "figstyle": "max-width:15rem;justify-self:center",
        "meta": "Rabbi Boruch Merkur",
        "until": "2026-12-02",
        # 29 November 2026, his word: the shiur he wrote for 19 Kislev "should
        # be the first article", and the week's lead from the archive (The
        # Musical Chavrusa Session at Five in the Morning) moves lower. "first"
        # sets the entry at the head of the page, above the week's lead; when
        # "until" passes it leaves and the lead is first again.
        # 1 December 2026, his word: "chanuka before 19 kislev now of course".
        # Yud-Tes Kislev is past; the Chanukah lead opens the page and this
        # sits under it, beside When the Moon.
        "first": False,
    },
]
_FEATURE_MANY_WATERS_5787 = [
    {
        "href": "articles/many-waters.html",
        "kicker": "9 and 10 Kislev",
        "title": "Many Waters",
        "dek": "“Mayim rabim, many waters,” is the verse the Mitteler Rebbe "
               "opened with in Dobromysl, on the first day of the journey to "
               "his imprisonment in Vitebsk.",
        "img": "storage/art/articles/many-waters.jpg",   # the Dobromysl road, set 1 December 2026
        "meta": "Rabbi Boruch Merkur",
    },
]
_FEATURE_KINUS_5787 = [
    {
        # Put up 9 November 2026, the closing day of the 43rd Kinus. From
        # #999: Israeli ambassadors around the world on what the shluchim
        # they live beside actually do. The dek is the article's own,
        # verbatim. No photograph of its own, and the department art is off,
        # so the slot runs on the Kinus class photo we hold from #1096.
        #
        # Comes down when the Kinus spotlight does.
        "href": "articles/ambassadors-to-the-world-salute-the-rebbes-shluchim-the-real.html",
        "kicker": "The shluchim",
        "title": "Ambassadors to the World Salute the Rebbe’s Shluchim, the Real Ambassadors",
        "dek": "From the UN in New York to Addis Ababa in Ethiopia, from Bolivia in South America to Kiev in Ukraine, and from Eretz Yisroel to the embassy in Washington, Israeli ambassadors share their personal impressions of the shlichus revolution.",
        "img": "storage/featured/kinus/group-770.jpg",
        "meta": "Beis Moshiach #999",
    },
]
_FEATURE_CHOF_CHESHVAN_5787 = [
    {
        "href": "articles/he-is-a-born-rebbe.html",
        "kicker": "Chof Cheshvan",
        "title": "He Is a Born Rebbe!",
        "dek": "From the Rebbe Rayatz’s sichos from the night of Shabbos Parshas "
               "VaYeira, Chaf Cheshvan 5706, in which he tells new details about "
               "the birth and childhood of the Rebbe Rashab.",
        "img": "storage/images2/993/rashab.jpg",
        "meta": "Beis Moshiach #993 · Chabad History",
    },
]
# The week of 29 Tishrei 5787 led on "Looking for Light" by itself once the
# schedule gave Bereishis its tag, so the slot stood down rather than run the
# lead twice; kept for the shape of an entry.
_FEATURE_BEREISHIS_5787 = [
    {
        # Parshas Bereishis 5787 is Shabbos 29 Tishrei, 10 October 2026
        # (Mevarchim Cheshvan). Put up at the run of 5 October (24 Tishrei) in
        # place of the Simchas Torah Sifrei Torah piece. From #1186 (Parsha of
        # the Future, October 2019, the week of Bereishis 5780); the byline in
        # the article body is Rabbi Nissim Lagziel. The dek is the article's
        # own sentence, verbatim. The article carries no picture, so the slot
        # takes the department art the build already gives parsha pieces.
        #
        # Comes down at the run after Bereishis (week of Noach, 6 Cheshvan).
        "href": "articles/looking-for-light.html",
        "kicker": "Parshas Bereishis",
        "title": "Looking for Light",
        "dek": "This week, we start Chumash again from the very beginning. We "
               "will learn about what happened in the world during the first "
               "millennium of its existence, and it all appears in one single "
               "Torah portion – Parshas Bereishis.",
        "img": "storage/art/parsha.jpg",
        "meta": "Beis Moshiach #1186 · Lagziel",
    },
]

# A section of link-outs for a story in the news, under the editor's slot. Each
# item goes to its source on another site; no page of ours is made for it, so
# nothing here touches the sitemap. Titles and deks are the source's own,
# verbatim; every photo carries the credit its source gives it. Set
# SPOTLIGHT = None to take the section down.
#
# Put up 9 November 2026, the closing day of the 43rd Kinus HaShluchim
# (4-9 November), in place of the France band that had stood since 9 October.
# Items 1 and 2 run on our own Kinus pictures from #1096; items 3 and 4 are
# set as type.
#
# Comes down within a week of the Kinus ending: at the first run on or after
# 16 November 2026. The Kinus FEATURE above comes down with it.
#
# Came down at the run of 15 November 2026 (page for Shabbos Vayeitzei,
# 11 Kislev); kept below for the shape of an entry.
SPOTLIGHT = None
_SPOTLIGHT_KINUS_5787 = {
    "kicker": "Kinus HaShluchim 5787",
    "title": "The shluchim came in",
    "intro": "The 43rd International Conference of Chabad-Lubavitch Emissaries "
             "ran from 4 to 9 November. On Sunday morning the shluchim filled "
             "the steps in front of 770 for the class photo, and that "
             "afternoon close to seven thousand of them sat down together in "
             "Edison, New Jersey.",
    "items": [
        {
            "href": "https://www.chabad.org/news/article_cdo/aid/7608846/jewish/At-Worlds-Largest-Gathering-of-Rabbis-Thousands-Pose-for-Annual-Photo.htm",
            "title": "At World\u2019s Largest Gathering of Rabbis, Thousands Pose for Annual Photo",
            "dek": "Chabad rabbis from more than 100 countries gather for 43rd "
                   "Int\u2019l Conference of Chabad-Lubavitch Emissaries",
            # ours: the right-hand panel of the strip that ran in #1096
            "img": "storage/featured/kinus/group-770.jpg",
            "credit": "The class photo in front of 770. Beis Moshiach #1096",
            "meta": "Chabad.org \u00b7 Chabad.org Staff \u00b7 8 November 2026",
        },
        {
            "href": "https://anash.org/live-international-kinus-hashluchim-banquet-5787/",
            "title": "Live: International Kinus Hashluchim Banquet 5787",
            "dek": "Nearly 7,000 shluchim and baalebatim gathered at the New "
                   "Jersey Convention and Exposition Center in Edison for the "
                   "closing gala, with the International Roll Call.",
            # ours: the left-hand panel of the same strip
            "img": "storage/featured/kinus/banquet.jpg",
            "credit": "At the banquet. Beis Moshiach #1096",
            "meta": "Anash.org \u00b7 8 November 2026",
        },
        {
            "href": "https://collive.com/live-gala-banquet-of-kinus-hashluchim-5787/",
            "title": "Live: Gala Banquet of Kinus Hashluchim 5787",
            "dek": "Israel\u2019s ambassador to the United States, Yechiel Leiter, "
                   "gave the keynote: \u201cAcross Israel. For Every Jew.\u201d",
            "meta": "COLlive \u00b7 8 November 2026",
            "mark": "5787",
        },
        {
            "href": "https://www.lubavitch.com/from-patagonia-to-brooklyn-chabad-shluchim-gather-for-annual-conference/",
            "title": "From Patagonia to Brooklyn: Chabad Shluchim Gather for Annual Conference",
            "dek": "Some 6,500 Chabad-Lubavitch representatives and lay leaders, "
                   "in from their posts for the week.",
            "meta": "Lubavitch.com \u00b7 Tzemach Feller \u00b7 5 November 2026",
            "mark": "6,500",
        },
    ],
}

# Strands that never go out of date, given a standing place on the page beside
# whatever the parsha happens to be. The chip says which strand it is, so a
# reader can see why a piece about the Land is sitting under Ki Savo.
STANDING = {
    "shleimus-ha-aretz": "Shleimus HaAretz",
    "editorial": "Editorial",
}

FALLBACK_IMG = "storage/landing/topics.jpg"
# Curated stand-ins for a week whose own pictures will not carry a hero.
HEROES = ["storage/landing/topics.jpg", "storage/landing/archive.jpg",
          "storage/landing/parsha.jpg", "storage/landing/dvar-malchus.jpg",
          "storage/landing/moshiach-geula.jpg"]

# Commissioned editorial art, keyed by department and by season. Drop a file
# into storage/art/ and it is used automatically the next time this runs; until
# then the card is set as type. Deliberately no likenesses — the Rebbe's own
# photographs are used for that, and are not something to generate.
DEPT_ART = {
    "D'var Malchus": "sichah.jpg", "Moshiach & Geula": "geula.jpg",
    "Moshiach & Hakhel": "geula.jpg", "Parsha Thought": "parsha.jpg",
    "Chabad History": "history.jpg", "Memoirs": "memoirs.jpg",
    "Diary": "memoirs.jpg", "Halacha 2 Go": "halacha.jpg",
    "Miracle Story": "miracle.jpg", "Chinuch": "chinuch.jpg",
    "Editorial": "editorial.jpg", "Ha'yom Yom & Moshiach": "hayomyom.jpg",
    "Feature": "feature.jpg", "Profile": "feature.jpg", "Interview": "feature.jpg",
    "Shlichus Stories": "shlichus.jpg", "Tzivos Hashem": "chinuch.jpg",
}
SEASON_ART = {
    "elul": "elul.jpg", "menachem-av": "av.jpg", "tishrei": "tishrei.jpg",
    "rosh-hashanah": "tishrei.jpg", "rosh-hashana": "tishrei.jpg",
    "yom-kippur": "tishrei.jpg", "shabbos-shuva": "tishrei.jpg",
    "sukkos": "sukkos.jpg",
    "simchas-torah": "sukkos.jpg", "chanukah": "chanukah.jpg",
    "purim": "purim.jpg", "pesach": "pesach.jpg", "shavuos": "shavuos.jpg",
    "lag-baomer": "lagbaomer.jpg", "lag-bomer": "lagbaomer.jpg",
    "tisha-b-av": "av.jpg", "yud-shvat": "yudshvat.jpg",
    "basi-l-gani": "yudshvat.jpg", "yud-tes-kislev": "kislev.jpg",
}

def art_for(a, season_tags=()):
    """Commissioned images for this piece, best first.

    The piece's OWN reason comes first: a Shoftim piece must not be illustrated
    with the Elul wheat while its badge reads "Parshas Shoftim". Only then the
    week's other season art, then the department's. Every candidate is returned
    so a card whose first choice is taken falls back rather than dropping to type."""
    out = []
    def add(f):
        if f and os.path.isfile(os.path.join(ROOT, "storage", "art", f)):
            q = "storage/art/" + f
            if q not in out:
                out.append(q)
    own = a.get("_whytag")
    # A sidra of its own first: storage/art/parsha/toldos.jpg beats the one
    # generic parsha.jpg, and is keyed by the same tag the badge shows, so the
    # picture cannot contradict the label.
    if own:
        p = os.path.join(ROOT, "storage", "art", "parsha", own + ".jpg")
        if os.path.isfile(p):
            out.append("storage/art/parsha/" + own + ".jpg")
    add(SEASON_ART.get(own))                      # the date this piece is here for
    add(DEPT_ART.get((a.get("c") or "").strip())) # else what the piece is
    # deliberately NOT another date's art: a piece badged "Parshas Shoftim"
    # illustrated with the Elul wheat contradicts its own label. A neutral
    # photograph is a better fallback than a wrong one.
    return out

def is_art(a):
    """A real photograph from the article itself — always preferred over
    commissioned art, which is only ever a stand-in. Author headshots from
    category-pics stay out: two portraits of the same columnist on one page
    reads as a mistake, because it is one."""
    img = a.get("img")
    return bool(img) and "category-pics" not in img and a.get("w", 0) >= 400

def is_byline(a):
    img = a.get("img")
    return bool(img) and "category-pics" in img

def portrait_class(a):
    """Tall pictures need the crop anchored high or the subject loses his head."""
    w, h = a.get("w", 0), a.get("h", 1) or 1
    return " class=\"port\"" if w and w / h < 1.15 else ""

def blurb(a, txt=False):
    """The magazine's own words — its dek, and on a type card the opening of
    the piece as well. Verbatim; nothing here is written for it.

    The one liberty is the separator: Beis Moshiach divides the clauses of a
    dek with an asterisk, which on screen reads as a stray mark. It is set as
    a middot instead — the same break, in the glyph the web uses for it."""
    s = a.get("d") or a.get("x") or ""
    # a type card has room for both; so does a card whose dek is a bare line
    if a.get("d") and a.get("x") and (txt or len(a["d"]) < 110):
        s = a["d"] + " * " + a["x"]   # set as a middot below
    if not s:
        return ""
    return '<p class="blurb">%s</p>' % re.sub(r" \*+ ", " · ", esc(s))

# Pieces the editor has taken out of the lead. They keep their place in the
# week and run as a card in the row; they lead only if the week has nothing
# else. The page's own script reads the same list from data-nolead.
#
# 29 November 2026, his word: with The Peaceful Warrior first, The Musical
# Chavrusa Session at Five in the Morning was to "move lower", and then to come
# out of the lead altogether so another Yud-Tes Kislev piece stands second.
NOT_LEAD = {
    "the-musical-chavrusa-session-at-five-in-the-morning",
}

# The editor's pick for the week's lead. Between "from" and "until" (the build
# date here, the reader's date in the page's script) it leads the page in place
# of the builder's choice and carries its tag's chip; the builder's own pick
# drops to a card. None for no pin. 1 December 2026, his ask for a better
# Chanukah lead than "Chanuka stories": the diary of Chanukah with the Rebbe,
# over the photograph of the menorah being lit in 770.
# The Chanukah pin came down at the run of 13 December 2026, its "until" of
# 12 December past; it was:
#   {"s": "chanuka-alight-with-the-rebbe", "tag": "chanukah",
#    "from": "2026-12-01", "until": "2026-12-12"}
LEAD_PIN = None


# The invitation to send a story (submit.html), under the lead. His ask,
# 4 December 2026: readers' miracle stories in honor of Chanukah. The seasonal
# strip stands through "until" on the reader's date; after it the plain line
# takes its place by itself, so no rebuild is needed to turn it over.
SUBMIT_CALL = {"until": "2026-12-12", "kick": "Chanukah · Readers’ stories",
               "text": "Did you see a miracle? Send us your story, and we will publish readers’ stories over Chanukah.",
               "btn": "Tell us your miracle"}
SUBMIT_PLAIN = {"kick": "Readers", "text": "Have a story or an article for Beis Moshiach? Send it to the editors.",
                "btn": "Send it to us"}


def submit_html(call=None, plain=None, href="/submit.html"):
    """The strip; tools/build_he_landing.py calls it with the Hebrew words."""
    SUBMIT_CALL_, SUBMIT_PLAIN_ = (call, plain) if plain else (SUBMIT_CALL, SUBMIT_PLAIN)
    if SUBMIT_CALL_ and SUBMIT_CALL_["until"] < datetime.date.today().isoformat():
        SUBMIT_CALL_ = None        # past: not in the page at all, not only hidden

    def one(c, until=None, after=None):
        attr = (' data-until="%s"' % until if until else "") + (' data-after="%s"' % after if after else "")
        return ('<a class="subcall" href="%s"%s><span class="sc-k">%s</span>'
                '<span class="sc-t">%s</span><span class="sc-b">%s</span></a>'
                % (href, attr, esc(c["kick"]), esc(c["text"]), esc(c["btn"])))
    u = SUBMIT_CALL_["until"] if SUBMIT_CALL_ else None
    return ('<div class="subwrap">%s%s</div>'
            '<script>(function(){var t=new Date(),d=t.getFullYear()+"-"+("0"+(t.getMonth()+1)).slice(-2)+"-"+'
            '("0"+t.getDate()).slice(-2);[].forEach.call(document.querySelectorAll(".subcall"),function(a){'
            'var u=a.getAttribute("data-until"),f=a.getAttribute("data-after");'
            'if((u&&d>u)||(f&&d<=f))a.remove();});})();</script>'
            % (one(SUBMIT_CALL_, until=u) if SUBMIT_CALL_ else "", one(SUBMIT_PLAIN_, after=u)))


def lead_pin_active(data, today=None):
    lp = LEAD_PIN
    today = today or datetime.date.today().isoformat()
    return bool(lp and lp["from"] <= today <= lp["until"] and lp["s"] in data["articles"])

def feature_html(first=False):
    """The editor's slot. Empty markup when FEATURE is None, so taking it down
    leaves no heading standing over nothing.

    An entry marked "first" is not under the lead with the others: it opens
    the page, above the week's lead. first=True returns those entries,
    first=False the rest."""
    items = FEATURE if isinstance(FEATURE, list) else ([FEATURE] if FEATURE else [])
    items = [f for f in items if f and bool(f.get("first")) == first]
    if first:
        return _firsts_html(items)
    # under the lead: the same pair, each picture beside its words
    # (1 December 2026, when the Chanukah lead went above his 19 Kislev pieces)
    if items and all(f.get("img") for f in items):
        return _firsts_html(items, first=False)
    out = "".join(_one_feature(f) for f in items)
    if any((f or {}).get("until") for f in items):
        # A dated entry leaves by itself: past its last day, on the visitor's
        # own date, its kicker and its link are taken out of the layout. Set by
        # style, since .feature's display:grid outranks the hidden attribute.
        out += ("  <script>(function(){var t=new Date(),d=t.getFullYear()+'-'+('0'+(t.getMonth()+1)).slice(-2)"
                "+'-'+('0'+t.getDate()).slice(-2);document.querySelectorAll('[data-until]').forEach(function(e){"
                "if(d>e.getAttribute('data-until'))e.style.display='none';});"
                "var m=document.querySelector('main.wk');if(m&&![].some.call(document.querySelectorAll('.feature.first'),"
                "function(e){return e.style.display!=='none';}))m.classList.remove('has-first');})();</script>\n")
    return out

MEMORIAL_PAGE = "memory/rabbi-avrohom-lipskier.html"

# The memorial keeps its own page for good; the notice on the landing is the
# part that has a season. It came down a week after the petira, and goes back
# up for the shloshim — 28 Tishrei 5787, around 9 October 2026. Set this True
# to put the band back.
MEMORIAL_ON_LANDING = False

MEMORIAL_SHELL = """<!DOCTYPE html><html lang="en"><head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{name} &mdash; beismoshiach.org</title>
<meta name="description" content="{lede}">
<link rel="canonical" href="https://beismoshiach.org/{page}">
<meta property="og:type" content="article">
<meta property="og:title" content="{name}">
<meta property="og:description" content="{lede}">
<meta property="og:image" content="https://beismoshiach.org/{img}">
<link rel="preconnect" href="https://fonts.googleapis.com"><link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=Fraunces:ital,opsz,wght@0,9..144,400;0,9..144,600;0,9..144,900&family=Geist:wght@300;400;500&family=JetBrains+Mono:wght@400;500&display=swap" rel="stylesheet">
<link rel="stylesheet" href="/assets/site.css">
<style>
  .wrap{{max-width:1180px;margin:0 auto;padding:0 clamp(1rem,4vw,2.6rem)}}
  .memorial{{padding:clamp(1.8rem,4vw,3rem) 0 clamp(2rem,5vw,3.4rem);border-bottom:0}}
  /* Wide enough for the body to run in two columns beside the portrait, so
     the page is let out to suit rather than held at the reading width. */
  @media(min-width:1480px){{.wrap{{max-width:1460px}}}}
</style>
</head><body>
<header class="bm-topbar"><div class="bm-inner">
  <a class="bm-wordmark" href="/">beismoshiach<span class="bm-tld">.org</span></a>
  <nav><a href="/topics">Topics</a><a href="/parsha">Parsha</a><a href="/collections">Collections</a><a href="/science/">Convergence</a>
    <a href="/archives">Archives</a><a href="/search">Search</a><a class="langsw" href="/he/">&#1506;&#1489;&#1512;&#1497;&#1514;</a></nav>
</div></header>
<main><div class="wrap">{body}</div></main>
<footer class="colophon"><div class="wrap">
  <div class="cf-brand">beismoshiach.org</div>
  A unified archive &middot; 3,541 articles preserved.
</div></footer>
</body></html>
"""

def write_memorial_page():
    """The memorial gets its own page so the landing can carry a short notice
    and a link rather than the whole of it."""
    m = MEMORIAL
    if not m:
        return
    doc = MEMORIAL_SHELL.format(name=esc(m["name"]), lede=esc(m["lede"]),
                                page=esc(MEMORIAL_PAGE), img=esc(m["img"]),
                                body=memorial_html())
    p = os.path.join(ROOT, MEMORIAL_PAGE.replace("/", os.sep))
    os.makedirs(os.path.dirname(p), exist_ok=True)
    io_open = open(p, "w", encoding="utf-8", newline="\n")
    io_open.write(doc)
    io_open.close()
    print("%s: %d bytes" % (MEMORIAL_PAGE, len(doc)))

def memorial_band():
    """What the landing carries: the photograph, who he was, the line his
    talmid wrote about him, and a way through to the rest. The full account
    lives on its own page — a memorial should not be the whole front page for
    a week, and it reads better somewhere a person can send someone else."""
    m = MEMORIAL
    if not m or not MEMORIAL_ON_LANDING:
        return ""
    return (
        '\n<a class="memorial-brief reveal" href="/{page}">\n'
        '  <figure><img src="/{img}" alt=""></figure>\n'
        '  <div class="mb-txt">\n'
        '    <p class="kick">In memory</p>\n'
        '    <h2>{name}</h2>\n'
        '    <p class="mem-dates">{dates}</p>\n'
        '    <p class="mb-pull">{pull}</p>\n'
        '    <p class="mb-more">Read the full memorial</p>\n'
        '  </div>\n'
        '</a>\n'
    ).format(page=esc(MEMORIAL_PAGE), img=esc(m["img"]), name=esc(m["name"]),
             dates=esc(m["dates"]), pull=esc(m["pull"]))

def memorial_html():
    """The memorial in full, for its own page. Nothing here is composed from
    memory: the life is this archive's own reporting, the dates and the family
    are from the notices, which agree, and the tributes at the foot are quoted
    as printed from COLlive and CrownHeights.info, each linked to its source."""
    m = MEMORIAL
    if not m:
        return ""
    quotes = "".join(
        '<blockquote class="mq"><p>{t}</p><cite><a href="/{h}">{s}</a></cite></blockquote>'
        .format(t=esc(t), s=esc(s), h=esc(h)) for t, s, h in m.get("quotes", []))
    more = "".join('<li><a href="/{h}">{t}</a></li>'.format(h=esc(h), t=esc(t))
                   for t, h in m.get("more", []))
    sh = m.get("shiurim")
    shiurim = ""
    if sh:
        shiurim = (
            '<a class="mem-shiur" href="{h}" target="_blank" rel="noopener">'
            '<p class="kick">{k}</p><h3>{t}</h3><p class="ms-note">{n}</p>'
            '<ul>{g}</ul><p class="ms-more">Listen at tiferes.org</p></a>'
        ).format(
            h=esc(sh["href"]), k=esc(sh["kicker"]), t=esc(sh["title"]),
            n=esc(sh["note"]),
            g="".join("<li><b>{a}</b> {b}</li>".format(a=esc(a), b=esc(b))
                      for a, b in sh["groups"]))
    trib = m.get("tributes", [])
    tributes = ""
    if trib:
        tributes = (
            '<section class="mem-trib" aria-label="Stories his talmidim tell">'
            '<h3>Stories they tell</h3>' +
            "".join(
                '<blockquote><p>{t}</p><cite>{w}<a href="{u}" target="_blank"'
                ' rel="noopener">{s}</a></cite></blockquote>'.format(
                    t=esc(t), w=(esc(w) + " &middot; " if w else ""),
                    s=esc(s), u=esc(u))
                for t, w, s, u in trib) +
            '</section>')
    return (
        '\n<section class="memorial reveal" aria-label="In memory">\n'
        '  <figure class="mem-shot"><img src="/{img}" alt="">'
        '<figcaption>{cap}</figcaption></figure>\n'
        '  <div class="mem-txt">\n'
        '    <p class="kick">In memory</p>\n'
        '    <h2>{name}</h2>\n'
        '    <p class="mem-dates">{dates}</p>\n'
        '    <p class="mem-lede">{lede}</p>\n'
        '    <blockquote class="mem-pull"><p>{pull}</p></blockquote>\n'
        '    <div class="mem-body">{body}</div>\n'
        '    {quotes}\n'
        '    {shiurim}\n'
        '    {tributes}\n'
        '    <p class="mem-more">In this archive:</p><ul class="mem-list">{more}</ul>\n'
        '  </div>\n'
        '</section>\n'
    ).format(
        img=esc(m["img"]), cap=esc(m.get("caption", "")), name=esc(m["name"]),
        dates=esc(m["dates"]), lede=esc(m["lede"]),
        pull=esc(m["pull"]),
        body=_memorial_body(m.get("body", [])),
        quotes=quotes, shiurim=shiurim, tributes=tributes, more=more)

def _memorial_body(items):
    """A body item is either a paragraph or a photograph, so pictures can sit
    where they belong in the account rather than all at the top."""
    out = []
    for it in items:
        if isinstance(it, dict):
            out.append(
                '<figure class="mem-fig"><img src="/{i}" alt="" loading="lazy">'
                '<figcaption>{c}</figcaption></figure>'
                .format(i=esc(it["img"]), c=esc(it.get("caption", ""))))
        else:
            out.append("<p>%s</p>" % _em(it))
    return "".join(out)

def _em(s):
    """Body text is escaped, so <em> would come out as literal angle brackets.
    Yiddish and Hebrew phrases inside an English sentence want italics and
    nothing else does, so exactly that one tag is let back through."""
    return esc(s).replace("&lt;em&gt;", "<em>").replace("&lt;/em&gt;", "</em>")

# A video at the head of the landing, above the week's lead. The player is the
# owner's own embed, so the video stays his and plays from his page; beside it
# go pieces of ours on the same subject, so the band is not a player standing
# next to nothing. Set REEL = None to take it down.
#
# Put up 26 November 2026, Thanksgiving Day, at his request, to stand "until a
# few days after Thanksgiving".
#
# Added 27 November 2026, erev Shabbos Vayishlach, also at his suggestion: Gal
# Einai's video on Yaakov, Lavan and Eisav, which belongs to this week's sidra.
# The title is ours, drawn from the video's own caption. It sits in the same
# row; "ratio" is the video's own shape, and the columns are cut in proportion
# to it so players of different shapes stand at one height.
#
# Comes down at the run of Sunday 29 November 2026 — both videos: the first has
# had its few days and the second is for a Shabbos that will have passed.
#
# Motzaei Shabbos, 28 November 2026: "19 Kislev comes before Thanksgiving."
# The band no longer heads the page; it sits under the week's lead, which is
# Yud-Tes Kislev from tonight. I had taken it down, which is not what he said;
# it is back, in second place. The Vayishlach video is out: it was built for a
# Shabbos that passed before it was published. Its entry, for the shape of one:
#   {"kicker": "Parshas Vayishlach",
#    "title": "Yaakov between the white of Lavan and the red of Eisav",
#    "by": "Gal Einai",
#    "href": "https://www.facebook.com/reel/1839956087043437", "ratio": (9, 16)}
#
# Still comes down at the run of Sunday 29 November 2026, the date he confirmed.
#
# Came down at the run of 29 November 2026 (page for Shabbos Vayeishev,
# 25 Kislev); kept below for the shape of an entry.
#
# 30 December 2026, 20 Teves, his ask: "include this embed on beism". JEM's
# reel for the Rambam's yahrzeit; the title is the reel's own. "until" takes
# the band out on the visitor's own date after its last day, with the
# 20 Teves feature above it.
REEL = {
    "until": "2026-12-30",
    "first": True,   # right under the 20 Teves feature, not below the lead
    "videos": [
        {"kicker": "20 Teves · The Rambam’s yahrzeit",
         "title": "Optimism Forged in Hardship",
         "by": "Jewish Educational Media",
         "href": "https://www.facebook.com/reel/4568242803413905",
         "ratio": (9, 16)},
    ],
    "more_kicker": "On the Rambam, from the archive",
    "more": ["the-rebbe-and-the-rambam", "the-rambam-moshiach",
             "chitas-rambam-and-moshiach", "the-rambam-saved-the-day",
             "when-i-resolved-to-learn-rambam-each-day-the-rebbe-turned-to",
             "the-rambams-lineage-supports-this"],
}
_REEL_THANKSGIVING_5787 = {
    "videos": [
        {"kicker": "Thanksgiving",
         "title": "What the Rebbe taught about Thanksgiving",
         "by": "R’ Mendel Duchman",
         "href": "https://www.facebook.com/reel/2433892713686096",
         "ratio": (4, 3)},
    ],
    "more_kicker": "On giving thanks, from the archive",
    "more": ["to-give-thanks", "thanking-for-the-good",
             "ultimate-gratitude-and-joy", "truly-grateful-for-lifes-challenges"],
}

def reel_more():
    """The archive pieces listed beside the video that exist and read soundly."""
    out = []
    for slug in (REEL or {}).get("more", []):
        a = read_article(slug)
        if a and not looks_broken(a):
            out.append(a)
    return out

def reel_parts():
    """The video and its archive list as separate pieces, so the front page can
    set them in different columns. None when there is no video, or its "until"
    has passed at build time (the page also hides it on the reader's date)."""
    if not REEL:
        return None
    until = REEL.get("until")
    if until and until < datetime.date.today().isoformat():
        return None
    from urllib.parse import quote
    figs, cols = [], []
    un = ' data-until="%s"' % esc(until) if until else ""
    for v in REEL.get("videos", []):
        w, h = v.get("ratio", (16, 9))
        src = ("https://www.facebook.com/plugins/video.php?href=%s&show_text=false&width=640"
               % quote(v["href"], safe=""))
        cols.append("%.4ffr" % (float(w) / h))
        figs.append(
            '    <figure class="reel-f{tall}"{un}><div class="reel-v" style="aspect-ratio:{w}/{h}">'
            '<iframe src="{src}" title="{ti}" scrolling="no" loading="lazy" '
            'allow="encrypted-media; picture-in-picture; web-share" allowfullscreen></iframe></div>'
            '<figcaption><p class="kick">{k}</p><h2>{ti}</h2>'
            '<p class="meta"><a href="{hr}" target="_blank" rel="noopener">{by} · on Facebook</a></p>'
            '</figcaption></figure>\n'.format(
                tall=" tall" if h > w else "", un=un, w=w, h=h, src=esc(src), ti=esc(v["title"]),
                k=esc(v.get("kicker", "Video")), hr=esc(v["href"]), by=esc(v.get("by", ""))))
    if not figs:
        return None
    items = "".join(
        '<li><a href="articles/%s.html">%s</a>%s</li>' % (
            a["s"], esc(a["t"]),
            '<span class="by">%s</span>' % esc(a["a"]) if a.get("a") else "")
        for a in reel_more())
    more = ('    <div class="reel-t"%s><p class="kick">%s</p><ul class="reel-more">%s</ul></div>\n'
            % (un, esc(REEL.get("more_kicker", "From the archive")), items)) if items else ""
    return {"figs": figs, "cols": cols, "more": more, "until": until}

def reel_html():
    r = reel_parts()
    if not r:
        return ""
    figs, cols, more, until = r["figs"], list(r["cols"]), r["more"], r["until"]
    if more:
        # One tall reel stands narrower, so the list beside it fills its height.
        one_tall = len(figs) == 1 and " tall" in figs[0]
        cols.append("minmax(13rem,%sfr)" % (".7" if len(figs) > 1 else "2" if one_tall else "1.1"))
    hide = ("  <script>(function(){var t=new Date(),d=t.getFullYear()+'-'+('0'+(t.getMonth()+1)).slice(-2)"
            "+'-'+('0'+t.getDate()).slice(-2);var e=document.getElementById('reel');"
            "if(e&&d>e.getAttribute('data-until'))e.style.display='none';})();</script>\n") if until else ""
    return ('  <section class="reel" id="reel"%s style="--cols:%s">\n%s%s  </section>\n%s'
            % (' data-until="%s"' % esc(until) if until else "",
               " ".join(cols), "".join(figs), more, hide))

def _feature_open(f):
    m = SLUG_HREF.match(f["href"])
    if f.get("img") or not m:
        return ""
    a = read_article(m.group(1))
    if not a or not a.get("x"):
        return ""
    return '    <p class="feat-open">%s</p>\n' % esc(a["x"])

# Shows each dated feature between its "from" and "until" on the visitor's own
# date, and sets the row and the page to match what is showing. Both landings.
FIRSTS_JS = (
    "  <script>(function(){var t=new Date(),d=t.getFullYear()+'-'+('0'+(t.getMonth()+1)).slice(-2)"
    "+'-'+('0'+t.getDate()).slice(-2);var on=function(e){return e.style.display!=='none';};"
    "document.querySelectorAll('.firsts .feature').forEach(function(e){"
    "var u=e.getAttribute('data-until'),f=e.getAttribute('data-from');"
    "e.style.display=((u&&d>u)||(f&&d<f))?'none':'';});"
    "document.querySelectorAll('.firsts').forEach(function(w){"
    "var n=[].filter.call(w.querySelectorAll('.feature'),on).length;w.classList.toggle('one',n<2);"
    "w.style.display=n?'':'none';});var m=document.querySelector('main.wk');if(m)m.classList.toggle("
    "'has-first',[].some.call(document.querySelectorAll('.feature.first'),on));})();</script>\n")


def dated(f):
    """A feature's date attributes; one whose "from" is still ahead starts hidden."""
    a = (' data-from="%s"' % esc(f["from"])) if f.get("from") else ""
    a += (' data-until="%s"' % esc(f["until"])) if f.get("until") else ""
    if f.get("from") and f["from"] > datetime.date.today().isoformat():
        a += ' style="display:none"'
    return a


def _firsts_html(items, first=True):
    """His pieces at the head of the page, side by side, each picture beside
    its words, with the piece's kicker over its own heading (30 November 2026:
    two full-width rows left the first screen 60% empty and pushed the week's
    lead below the fold). One alone takes the full width. A piece past its
    "until" is left out at build time and hidden on the visitor's own date."""
    today = datetime.date.today().isoformat()
    items = [f for f in items if not f.get("until") or f["until"] >= today]
    if not items:
        return ""
    cells = []
    for f in items:
        un = dated(f)
        off = "://" in f["href"]
        fig = ('<figure%s><img src="%s" alt="" loading="eager" fetchpriority="high"></figure>' % (ink_fig(f["img"]), esc(f["img"]))
               if f.get("img") else "")
        if not first:
            fig = fig.replace(' loading="eager" fetchpriority="high"', ' loading="lazy"')
        cells.append('<a class="feature%s%s%s" href="%s"%s%s>%s<div class="feat-txt"><span class="why">%s</span>'
                     '<h2>%s</h2><p class="dek">%s</p><p class="meta">%s</p></div></a>'
                     % (" first" if first else "", "" if f.get("img") else " type", " vort" if f.get("vort") else "", esc(f["href"]),
                        ' target="_blank" rel="noopener"' if off else "", un, fig,
                        esc(f.get("kicker", "Featured")), esc(f["title"]), esc(f.get("dek", "")), esc(f.get("meta", ""))))
    # Each pair counts its own visible pieces: one left takes the full width,
    # none hides the pair; the lead steps down only while a "first" one shows.
    return ('  <div class="firsts%s reveal%s">%s</div>\n' % ("" if first else " below", "" if len(cells) > 1 else " one",
                                                           "".join(cells))
            + FIRSTS_JS)

def _one_feature(f):
    off = "://" in f["href"]
    # "until" (YYYY-MM-DD, the last day it shows) and "figstyle" (a style for
    # the picture's box, e.g. to hold a portrait to the height of the text)
    # are optional; an entry without them renders exactly as before.
    un = (' data-until="%s"' % esc(f["until"])) if f.get("until") else ""
    return (
        '\n  <p class="kick"' + un + '>{k}</p>\n'
        '  <a class="feature reveal{ty}{fi}" href="{h}"{t}' + un + '>\n'
        '{fig}'
        '    <div class="feat-txt"><h2>{ti}</h2><p class="dek">{d}</p>'
        '<p class="meta">{m}</p></div>\n'
        '{op}'
        '  </a>\n'
    ).format(
        # With no picture, the other half of the slot carries the piece's own
        # opening lines, read off the article so the two cannot drift apart.
        op=_feature_open(f),
        k=esc(f.get("kicker", "Featured")), h=esc(f["href"]),
        t=' target="_blank" rel="noopener"' if off else "",
        # A piece with no picture of its own runs as type, the full width of
        # the slot, rather than borrow a picture that is about something else.
        ty="" if f.get("img") else " type",
        fi=" first" if f.get("first") else "",
        fig=('    <figure%s><img src="%s" alt="" %s></figure>\n'
             % ((' style="%s"' % esc(f["figstyle"])) if f.get("figstyle") else "", esc(f["img"]),
                'loading="eager" fetchpriority="high"' if f.get("first") else 'loading="lazy"'))
            if f.get("img") else "",
        ti=esc(f["title"]), d=esc(f.get("dek", "")),
        m=esc(f.get("meta", "")))

def spotlight_html():
    """The news section. Empty markup when SPOTLIGHT is None."""
    s = SPOTLIGHT
    if not s or not s.get("items"):
        return ""
    items = []
    for f in s["items"]:
        if f.get("img"):
            thumb = '<img src="%s" alt="" width="300" height="200">' % esc(f["img"])
        else:   # no photo of its own: the year, set as type, holds the place
            thumb = '<span class="yr">%s</span>' % esc(f.get("mark", ""))
        credit = ('<span class="cr">%s</span>' % esc(f["credit"])) if f.get("credit") else ""
        items.append(
            '<li><a href="%s" target="_blank" rel="noopener">'
            '<span class="th">%s</span><span class="tx"><strong>%s</strong>'
            '<span class="mt">%s ↗</span>%s</span></a></li>'
            % (esc(f["href"]), thumb, esc(f["title"]), esc(f.get("meta", "")), credit))
    return (
        '\n  <section class="spot reveal" aria-label="{t}">\n'
        '    <header><p class="sk">{k}</p><h2>{t}</h2>{i}</header>\n'
        '    <ul>{c}</ul>\n'
        '  </section>\n'
    ).format(k=esc(s.get("kicker", "")), t=esc(s.get("title", "")),
             i=('<p>%s</p>' % esc(s["intro"])) if s.get("intro") else "",
             c="".join(items))

def parts_html(a):
    """A card that opens a series says so, and says how long it is.

    It is a label rather than a link: the card is already one link, and a
    second inside it is not something a browser will render. The parts link to
    each other on the articles themselves."""
    n = len(a.get("_parts") or ())
    return '<span class="ofparts">In %s parts</span>' % ("two" if n == 2 else n) if n > 1 else ""

ART_FOR_CARDS = False

def card_html(a, big=False, used=None):
    used = used if used is not None else set()
    meta = " · ".join(x for x in [a.get("a"), a.get("c"), ("#%s" % a["i"]) if a.get("i") else ""] if x)
    # say plainly what makes this timely, rather than only the department
    # the timeliness reason if there is one, else the department it ran in,
    # so every card says what it is
    why = a.get("_why") or ""
    chip = why or a.get("c") or "From the archive"
    tag = '<span class="why%s">%s</span>' % ("" if why else " plain", esc(chip))
    tag += parts_html(a)
    if big:
        img = a.get("img") or FALLBACK_IMG
        used.add(img)
        return ('<a class="lead" href="articles/{s}.html">'
                '<figure{fa}><img src="{img}" alt="" loading="eager" fetchpriority="high"></figure>'
                '<div class="lead-txt">{why}<h1>{t}</h1><p class="dek">{d}</p>{x}'
                '<p class="meta">{m}</p></div></a>').format(
            s=esc(a["s"]), img=esc(img), fa=ink_fig(img, "lead-shot"), t=esc(a["t"]), d=re.sub(r" \*+ ", " · ", esc(a.get("d", ""))),
            m=esc(meta), why=tag,
            x=('<p class="open">%s</p>' % esc(a["x"])) if a.get("x") else "")
    # a picture only if it is a real one, and only once per page
    if is_art(a) and a["img"] not in used:
        used.add(a["img"])
        return ('<a class="card" href="articles/{s}.html">'
                '<figure{fa}><img src="{img}"{pc} alt="" loading="lazy"></figure>'
                '{why}<h3>{t}</h3>{b}<p class="meta">{m}</p></a>').format(
            s=esc(a["s"]), img=esc(a["img"]), fa=ink_fig(a["img"]), t=esc(a["t"]), m=esc(meta), why=tag,
            pc=portrait_class(a), b=blurb(a))
    # the writer's own byline portrait — the article's real picture, but only
    # one to a page
    if is_byline(a) and a["img"] not in used and not any("category-pics" in u for u in used):
        used.add(a["img"])
        return ('<a class="card" href="articles/{s}.html">'
                '<figure{fa}><img src="{img}"{pc} alt="" loading="lazy"></figure>'
                '{why}<h3>{t}</h3>{b}<p class="meta">{m}</p></a>').format(
            s=esc(a["s"]), img=esc(a["img"]), fa=ink_fig(a["img"]), t=esc(a["t"]), m=esc(meta), why=tag,
            pc=portrait_class(a), b=blurb(a))
    # No department art here any more. It put a generic parsha, sichah or
    # editorial picture on an article it had nothing to do with: Noah's Ark
    # and Haman's Gallows carried art/parsha.jpg, and a reader could not tell
    # from the picture what any of those cards were about. Only 123 of the 635
    # articles in the pool own a real photograph, so this leaves most cards as
    # type — which says less, but says nothing untrue.
    #
    # ART_FOR_CARDS = True restores the old behaviour.
    if ART_FOR_CARDS:
        for art in art_for(a, a.get("_season", ())):
            if art in used:
                continue
            used.add(art)
            return ('<a class="card" href="articles/{s}.html">'
                    '<figure><img src="{img}" alt="" loading="lazy"></figure>'
                    '{why}<h3>{t}</h3>{b}<p class="meta">{m}</p></a>').format(
                s=esc(a["s"]), img=esc(art), t=esc(a["t"]), m=esc(meta), why=tag, b=blurb(a))
    # otherwise let the type carry it
    return ('<a class="card txt" href="articles/{s}.html">'
            '{why}<h3>{t}</h3>{b}<p class="meta">{m}</p></a>').format(
        s=esc(a["s"]), why=tag, t=esc(a["t"]), m=esc(meta), b=blurb(a, txt=True))

APPARATUS = re.compile(r"(?i)^(beis moshiach magazine|translated\b|presented by|"
                       r"adapted from\b|reprinted\b|photos? by|bs\W{0,2}d\b|dear reader|"
                       r"prepared for publication)")

def _norm(s):
    return re.sub(r"[^a-z0-9]+", " ", (s or "").lower()).strip()

_STOPW = set("a an the of to in on for and or is it as at by be with that this from".split())

def agrees_with_slug(slug, title):
    """The slug was made from the real title, so it is an independent record of
    it. When the two share vocabulary the heading is the title, whatever else
    it does — recur in its own prose, run long, end on a preposition. When they
    share nothing, the heading came from somewhere else."""
    sw = [w for w in _norm(slug).split() if len(w) > 2 and w not in _STOPW]
    tw = set(_norm(title).split())
    if len(sw) < 3:
        return True                       # too short to judge; assume honest
    hit = sum(1 for w in sw if w in tw or any(x.startswith(w[:5]) for x in tw))
    return hit / len(sw) >= 0.45

def reads_as_headline(a):
    """Is this <h1> a title, or a line of the article's own body?

    The old test guessed from shape — short, or a question — and threw out 415
    articles for the crime of having an ordinary magazine headline: "22 Years
    Have Come and Gone and the Silence Is Deafening", "A Beacon of Light in the
    Darkness of Soviet Russia". Over 45 characters and over 8 words is most
    real headlines, so the landing was drawing from a fraction of the archive
    and half the shleimus ha'aretz writing was unreachable.

    This checks evidence instead. If the heading is how the piece OPENS, it is
    not a title, it is the first sentence — and that is a fact about the file,
    not a hunch about the prose. Length, word count and what the last word
    happens to be are none of our business: "Reaching out to Israelis in the
    Land Down Under" is a headline, and so is "Firebrand"."""
    ti = (a.get("t") or "").strip()
    if not ti:
        return False
    if ti[0].islower():                      # "goes out" — cut mid-sentence
        return False
    if APPARATUS.match(ti):                  # export shell, credit line, preamble
        return False
    if len(ti) > 95:                         # a paragraph, not a headline
        return False
    if a.get("lift"):                        # found verbatim inside the article
        return False
    # Sentence case where a headline belongs. "It was a surreal sight" carries
    # the slug it-was-a-surreal-sight, so the slug is no help — it was minted
    # from the same mistake, and both witnesses repeat it. What still separates
    # them is capitals: the magazine sets headlines in title case, and a line
    # lifted out of a paragraph keeps its sentence case. Only applied to
    # headings long enough to judge and without the punctuation a real headline
    # would carry, so "Repent – for what?" and "Firebrand" are untouched.
    w = ti.split()
    if len(w) >= 4 and not ti.rstrip().endswith(("?", "!", ".", "”", "’", '"')):
        capped = sum(1 for x in w if x[:1].isupper())
        if capped / len(w) < 0.35:
            return False
    head = _norm(ti)
    if len(head) >= 12:
        for field in ("d", "x"):             # the dek, and the opening paragraph
            if _norm(a.get(field)).startswith(head[:60]):
                return False
    return True

def author_key(name):
    """The archive spells the same writer several ways — "Rabbi Greenberg",
    "Rabbi H. Greenberg" — so cap on the surname, not the byline."""
    n = re.sub(r"(rabbi|reb|r\.|rav|ha?rav)", " ", (name or "").lower())
    n = re.sub(r"[a-z]\.", " ", n)          # initials
    n = re.sub(r"[^a-z ]", " ", n).split()
    return n[-1] if n else "?"

def spread(items, cap=2, key="a"):
    """Keep the page from becoming one columnist. Order is preserved; anything
    over the cap for a given writer is dropped."""
    out, seen = [], {}
    for a in items:
        k = author_key(a.get(key))
        if seen.get(k, 0) >= cap:
            continue
        seen[k] = seen.get(k, 0) + 1
        out.append(a)
    return out

def split_cards(cards):
    """Pictured cards and type cards go in separate rows (30 December 2026, his
    ask for a more organized landing): mixed in one grid, a short type card
    beside a tall photo left every row ragged."""
    pic = [c for c in cards if 'class="card txt"' not in c]
    return pic, [c for c in cards if 'class="card txt"' in c]

def row_html(id_, cards, compact=False):
    """A row of pictured cards. The class n<count> sets how they share the
    width (see .row.n* in the page style), so no row ends on an orphan.
    compact: small pictures beside their words, three to a row (the archive)."""
    return '<div class="row%s reveal n%d" id="%s"%s>%s</div>' % (
        " compact" if compact else "", len(cards), id_, "" if cards else " hidden", "".join(cards))

# The front page's columns on the reader's own date: a dated piece that has
# passed hides itself, and the column it held takes the week's list (left) or
# New writing (right) in its place, so no column is left standing empty.
FRONT_JS = (
    "<script>(function(){var t=new Date(),d=t.getFullYear()+'-'+('0'+(t.getMonth()+1)).slice(-2)"
    "+'-'+('0'+t.getDate()).slice(-2),F=document.querySelector('.front');if(!F)return;"
    "F.querySelectorAll('[data-until]').forEach(function(e){if(d>e.getAttribute('data-until'))e.style.display='none';});"
    "var vis=function(q){return [].some.call(F.querySelectorAll(q),function(e){return e.style.display!=='none';});},"
    "L=F.querySelector('.rail-l'),R=F.querySelector('.rail-r');"
    "if(!vis('.rail-l .feature,.rail-l .reel-t')){var c=document.getElementById('cardlist');if(c&&!L.contains(c))L.appendChild(c);}"
    "if(!vis('.rail-r .reel-f')){var n=document.getElementById('nowbox');if(n&&!R.contains(n))R.appendChild(n);}"
    "F.classList.toggle('no-l',!vis('.rail-l .feature,.rail-l .reel-t,.rail-l #cardlist:not([hidden])'));"
    "F.classList.toggle('no-r',!vis('.rail-r .reel-f,.rail-r #nowbox:not(:empty)'));})();</script>\n")

def list_html(id_, cards):
    """The pieces without a picture of their own, as an even list of headings."""
    return '<div class="list reveal" id="%s"%s>%s</div>' % (
        id_, "" if cards else " hidden", "".join(cards))

def render_landing(data):
    wk = week_for(data)
    # ask for a deeper pool than the page needs, so capping a prolific
    # columnist still leaves real choices underneath rather than forcing a
    # third piece by the same writer
    half = half_of_week(wk)
    pinned = pinned_slugs()
    slugs = pick(data, wk, 24, half=half, skip=pinned)
    arts = [data["articles"][s] for s in slugs if s in data["articles"]]
    arts = spread(arts, cap=2)
    lead_first = arts[:1]
    arts = lead_first + sorted(arts[1:], key=lambda x: not reads_as_headline(x))
    arts = arts[:9]           # not one columnist's page, and no lifted sentences
    if len(arts) < 7:                             # top back up if the cap bit hard,
        have = {author_key(a.get("a")) for a in arts}       # new writers first
        rest = [data["articles"][s] for s in slugs
                if s in data["articles"] and data["articles"][s] not in arts]
        rest.sort(key=lambda x: (author_key(x.get("a")) in have, not reads_as_headline(x)))
        for a in rest:
            arts.append(a)
            if len(arts) >= 7:
                break
    if not arts:
        print("landing: no articles for this week — index.html left alone"); return
    # Lead on the week's strongest picture. Over half the archive's images are
    # author headshots from category-pics — fine at card size, weak blown up to
    # a hero. Everything in `arts` is already this week's material, so choosing
    # among them on image strength costs nothing in relevance.
    def is_photo(a):
        """Good enough to blow up: a real width and a landscape-ish crop.
        Headshots are small and tall, and they fall out on the numbers rather
        than on a guess about the filename."""
        return (bool(a.get("img")) and a.get("w", 0) >= 430
                and a["w"] / max(a.get("h", 1), 1) >= 1.15)
    # The date leads, then the picture. Choosing on the picture alone put
    # "Hunker Down", an editorial held by the standing strand, at the top of
    # the page on erev Rosh Hashana while three Rosh Hashana pieces sat under
    # it. A reader arriving that morning should meet the day he is in.
    # An occasion already behind the reader does not count as the day: on the
    # Wednesday of the week of 15 Tishrei a Yom Kippur photo was still beating
    # the Sukkos pieces to the top.
    whytag = getattr(pick, "why", {}) or {}
    here = set(week_tags(wk))
    seasonal = lambda a: whytag.get(a["s"], "") in here
    order = sorted(arts, key=lambda a: (a["s"] in NOT_LEAD,
                                        not (seasonal(a) and is_photo(a)),
                                        not seasonal(a),
                                        not is_photo(a)))
    lead = order[0]
    # A day's lead stands on a photograph of its own. The week takes one piece
    # from each tag in turn, so the day's turn can fall on a piece with only a
    # columnist's headshot, and the lead then borrowed the stock parsha picture:
    # on 29 November 2026, with The Musical Chavrusa Session out of the lead,
    # "In the Beginning" came up over a sand dune while three Yud-Tes Kislev
    # pieces with real photographs sat unused. When the page is led by a day
    # and the lead has no photograph, take the day's next piece that has one.
    lead_tag = (week_tags(wk) or [""])[0]
    if not is_photo(lead) and lead_tag in (wk.get("on") or {}):
        taken = {a["s"] for a in arts} | set(pinned) | NOT_LEAD
        for cand in data["tags"].get(lead_tag, []):
            a = data["articles"].get(cand)
            if a and cand not in taken and is_photo(a):
                lead = a
                if hasattr(pick, "why"):
                    pick.why[cand] = lead_tag      # so it carries the day's chip
                break
    if lead_pin_active(data):                      # the editor's pick leads
        lead = data["articles"][LEAD_PIN["s"]]
        if hasattr(pick, "why"):
            pick.why[LEAD_PIN["s"]] = LEAD_PIN["tag"]
    rest = [a for a in arts if a["s"] != lead["s"]]
    # A piece taken out of the lead was moved lower, not off the page: if it
    # is among the week's pieces it keeps a card, in place of the last one.
    for k in [a for a in rest[6:] if a["s"] in NOT_LEAD]:
        cut = [i for i, a in enumerate(rest[:6]) if a["s"] not in NOT_LEAD]
        if cut:
            rest = rest[:cut[-1]] + rest[cut[-1] + 1:6] + [k]
    rest = rest[:6]
    if not is_photo(lead):
        lead = dict(lead, _whytag=(getattr(pick, "why", {}) or {}).get(lead["s"], ""))
        commissioned = art_for(lead, week_tags(wk))
        if commissioned:
            lead = dict(lead, img=commissioned[0])
        else:
            wkno = datetime.date.fromisoformat(wk["w"]).toordinal() // 7
            lead = dict(lead, img=HEROES[wkno % len(HEROES)])
    # The archive row runs through the same season gate as everything else —
    # it is where the Sukkos piece was turning up in Av — and never repeats
    # something already on the page.
    # the editor's own placements count as on the page already
    shown = {lead["s"]} | {a["s"] for a in rest} | pinned
    season, here = data.get("season", {}), set(week_tags(wk))
    head_of = data.get("series", {})
    fam = lambda s: head_of.get(s, s)
    def eligible(s):
        # A series is one item on the page, wherever it turns up. Both halves
        # of the Ben-Ari interview sit in the archive pool, so without this
        # they came out as two cards with the same dek, part two above part one.
        s = fam(s)
        if s in shown or s not in data["articles"]:
            return False
        if any(fam(e["s"]) == s for e in ever):
            return False
        tags = set(season.get(s, []))
        return not (tags and not (tags & here))

    # Shleimus HaAretz always has a place on the page — it is a standing
    # concern of the magazine, not an occasional topic.
    ever, cand, used_authors = [], [], {author_key(a.get("a")) for a in arts if a.get("a")}
    shleimus = [data["articles"][fam(s)] for s in data["tags"].get("shleimus-ha-aretz", [])
                if eligible(s)]
    for a in sorted(shleimus, key=lambda x: not reads_as_headline(x)):
        ever.append(a); break
    # eligible() weighs a slug against what is already on the page; the
    # candidate list is built before any of it lands there, so two slugs of one
    # series both pass and both resolve to the same opening article. Hold them
    # off here as well, or the archive row prints that piece twice.
    incand = set()
    for s in data["evergreen"]:
        if len(ever) >= 6:
            break
        if not eligible(s) or fam(s) in incand:
            continue
        a = data["articles"][fam(s)]
        if author_key(a.get("a")) in used_authors:
            continue                              # a writer already on the page
        incand.add(fam(s)); cand.append(a)
    # A lifted sentence only gets a slot if nothing else can fill it.
    heads = [a for a in cand if reads_as_headline(a)]
    cand = heads + [a for a in cand if a not in heads] if len(heads) < 6 else heads
    cand.sort(key=lambda x: (not reads_as_headline(x), not is_art(x)))  # headlines, then photos
    for a in cand:
        if len(ever) >= 6:
            break
        ever.append(a); used_authors.add(author_key(a.get("a")))
    for want_headline in (True, False):           # fill if the rules left it short
        for s in data["evergreen"]:
            if len(ever) >= 6:
                break
            if not eligible(s):
                continue
            a = data["articles"].get(fam(s))
            if not a:
                continue
            if want_headline and not reads_as_headline(a):
                continue
            ever.append(a)
            incand.add(fam(s))
    # When a day is running the page, the line over the lead names it first.
    _lt = week_tags(wk)
    _occ = _lt[0] if _lt and _lt[0] in (wk.get("on") or {}) else ""
    kicker = " · ".join(x for x in [(wk.get("labels") or {}).get(_occ, "") if _occ else "",
                                    ("Parshas " + wk["p"]) if wk["p"] else "",
                                    ("Shabbos " + wk["hd"]) if wk["hd"] else ""] if x)

    # Tell the reader why each piece is here this week — "Parshas Re'eh",
    # "Menachem Av" — rather than only naming the department it ran in.
    labels = wk.get("labels", {})
    whyof = getattr(pick, "why", {}) or {}
    def dress(a):
        wt = whyof.get(a["s"], "")
        # a standing strand has no label in the week entry — it belongs to no week
        return dict(a, _season=week_tags(wk), _whytag=wt,
                    _parts=data.get("parts", {}).get(a["s"], []),
                    _why=labels.get(wt, "") or STANDING.get(wt, ""))

    used = set()
    write_memorial_page()
    lead_html = card_html(dress(lead), big=True, used=used)
    cards_pic, cards_txt = split_cards([card_html(dress(a), used=used) for a in rest])
    ever_pic, ever_txt = split_cards([card_html(dress(a), used=used) for a in ever])
    # The front page (30 December 2026): the week's lead in the centre, the
    # day's own pieces in the left column, the video or New writing in the
    # right. With no dated piece, the left column takes the week's pieces that
    # have no picture, and the right takes New writing.
    firsts = feature_html(first=True)
    rp = reel_parts() if (REEL or {}).get("first") else None
    left_today = firsts + (rp["more"] if rp else "")
    right_today = "".join(rp["figs"]) if rp else ""
    cardlist = list_html("cardlist", cards_txt)
    now = now_html(fetch_now())
    nowbox = '<div id="nowbox">%s</div>' % now if now else '<div id="nowbox"></div>'
    rail_l = left_today or (cardlist if cards_txt else "")
    rail_r = right_today or (nowbox if now else "")
    frontcls = ("" if rail_l else " no-l") + ("" if rail_r else " no-r")
    page = LANDING.replace("{{MEMORIAL}}", memorial_band()) \
                  .replace("{{FEATURE}}", feature_html()) \
                  .replace("{{RAIL_L}}", rail_l) \
                  .replace("{{RAIL_R}}", rail_r) \
                  .replace("{{FRONTCLS}}", frontcls) \
                  .replace("{{FRONTJS}}", FRONT_JS) \
                  .replace("{{HASFIRST}}", " has-first" if feature_html(first=True) else "") \
                  .replace("{{NOLEAD}}", esc(" ".join(sorted(NOT_LEAD)))) \
                  .replace("{{LEADPIN}}", esc("|".join([LEAD_PIN["s"], LEAD_PIN["tag"], LEAD_PIN["from"],
                                                        LEAD_PIN["until"]]) if LEAD_PIN else "")) \
                  .replace("{{REEL}}", "" if (REEL or {}).get("first") else reel_html()) \
                  .replace("{{SUBMIT}}", submit_html()) \
                  .replace("{{NOW}}", "" if rail_r == nowbox else nowbox) \
                  .replace("{{PINNED}}", esc(" ".join(sorted(pinned)))) \
                  .replace("{{SPOTLIGHT}}", spotlight_html()) \
                  .replace("{{SPLIT}}", " split" if spotlight_html() else "") \
                  .replace("{{KICKER}}", esc(kicker)) \
                  .replace("{{LEAD}}", lead_html) \
                  .replace("{{CARDS}}", row_html("cards", cards_pic) + ("" if rail_l == cardlist else cardlist)) \
                  .replace("{{EVER}}", row_html("ever", ever_pic, compact=True) + list_html("everlist", ever_txt)) \
                  .replace("{{WEEK}}", esc("%s-%d|%s" % (wk["w"], half, ",".join(week_tags(wk)))))
    open(os.path.join(ROOT, "index.html"), "w", encoding="utf-8").write(page)
    print("index.html: lead '%s' + %d cards + %d evergreen (week %s)"
          % (lead["t"][:44], len(rest), len(ever), wk["w"]))

LANDING = r"""<!DOCTYPE html><html lang="en"><head>
<!-- pwa:start -->
<link rel="manifest" href="/manifest.webmanifest">
<link rel="apple-touch-icon" href="/apple-touch-icon.png">
<link rel="icon" type="image/png" sizes="192x192" href="/icon-192.png">
<meta name="mobile-web-app-capable" content="yes">
<meta name="apple-mobile-web-app-capable" content="yes">
<meta name="apple-mobile-web-app-title" content="Beis Moshiach">
<meta name="apple-mobile-web-app-status-bar-style" content="default">
<meta name="theme-color" content="#0042AF">
<script defer src="/pwa.js"></script>
<!-- pwa:end -->
<meta charset="UTF-8">
<link rel="icon" href="data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAGAAAABgCAYAAADimHc4AAAHKUlEQVR4AeybC4hUZRTH/zPrmquVurq0lkmKRoqpEaEFPZCVggJZLYWiEMLQEKQHtZEggb0MQ0MqShEthdJtTTKzx2YJKQnaSvkI0VhdXTVz85G6Ojt1ROE/Z8b7zd373ZlNj/hjzzffd8853//P3JdrEkDaKJ4GYsB/+tvfYilgBhRL+Qt1zYALQhTrh3cDZnQvAVOsjfmqOy1ZAsZX3ot5vBtwMbH9zE8BMyA/nWJbZQbEJm1+ic2A/HSKbZUZEJu0+SW+Mg3IT5uCrDIDCiLzpYtENuCJkkowjScqwPAzgcSXbqVjzPA9v8SN6TIw8hkje2LC7iKyAWEL2vpMBcyATD0KPjIDCi55ZkGnAXy+yxU/N7ULmMVbkmD4eiAxny8lzmzHPZJjgnBnyFyhcx1LVIBZubgzmMlP3wim5TjAZGZ3j5wGuFPYiigKmAFR1PNwrBngQcQoKbIM0OdEnZzviSWe895pMC9WlYHJOj7kc4Lup2JEdwShr1O6vs4n1yWmpe0EmJrne4JZ+mkJGL5eSKzr63q6nywD9AJ/Y8uUSwEzIJcqBfzMDCig2LlKJfU5iu9pJZbzPKOT8PlS4h2HD4Jxrefzr8S6n63HysDofHrMvUqsz8lSg9HH90heDab5yEkEoY+X6wAjGjJ6vX0DtCIFHpsBBRZclzMDtCIFHidn/Z0Cw+cviXU/Tz4zCcznZw8giAXb3wWj8+kxn58lvmv0RDBTP1yAIEbcVgVG9sDoenrMveYTjxpfDUaugwzXlljXs2+AVqTAYzOgwILrcmaAVsTz2JUusgHplpcQRKfyejB8jy2xq8Fre3UGw7lyxZUD+4Bx5a/s1Q1Mrpz8Wek/q8Hc0LcEjKueno9sgE5o43AKmAHh9PK+2gzwLmm4hFkG8D2sxDpd074UGJTejDBIzjDo+r7H+j2Pay/pvmVg+l3XCkaua4yr36Rrgc3Hq4AZEK++zuxmgFOieBdkGcDvUSTm9zASHzvSCmb2uAaE4YFHHkcQfP6U+M7bU2BccvA9ucR8jy8xv7fJFb8/eTuCmD3xFJi1X6fADLnvQTA3DR8FRvefZYBeYON4Fbg8DYhXM6/ZzQCvcoZPlmXAHw0bwfxU/wmYed8vRhS+Wv4RmI21dWD0M8Kw6VPBJPZ/BgZfLgPz0MwxYPjfpyXm2u2JWYtc8bZ1q8GwlhJri7IM0AtsHK8CZkC8+jqzmwFOieJdENqAfUdrwexvPQqG5yRuOjQFjH4GcG0v2WkgmPT145DB2EVIE8luo8G48ut+Vh6eBKauZSkyOLUedcTKltfA6GuYq35oA1wJbT6cAmZAOL28rzYDvEsaLqHTAHkfwyTOfgOm7WQ9GJ6TmO/Rz8fh+svILXXO56B7/+SeVWDazu0CE7JcxjOF1OLcEuNMI5jEngYwYes5Dcg/oa1sjwJmQHtU83iMGeBRzPakCm1AunQMGL7nljjR43Uw6QnfgWnedQCMq2nJySSGVYNJ9x8Ohp8ZJHbl514k5l4lxtC5YLgXidtumQbGVU/PhzZAJ7BxNAXMgGj6RT7aDIgsYbQEoQ2o7vEYmLGlfRBEddndYH7Z8i0Y17uTP+sXgjnUuwrM4eMVYA41fwHGJQ/3IjH3KnHQ3mRO1jD8zCSxq35oA1wJbT6cAmZAOL28rzYDIkoa9fAOb8DyBTvB6A33vqYrmNpnfwQDz3/kvB6E65qm2+nwBuiGL7exGVBkR82Ajm7A+OkPg3n1gxlgXnnjUTAL185CGFz7bx20BszZlh1gDuzdDIbXSuzK7+p1xc4lYBatrgIzZ00NGNZCYld9+wa4FIp53gyIWWBXejPApVDM804DBgzuC2bIhMFgRtyfAlN+z70IZGR/lBOu/TVtPgnmndEfIwheK7HOvylxGkyvkUkwuveSfv3BJCuvAqPXdyofAEbX12OnAfoAG/tV4P9pgF8NiprNDCiq/IDTgHN/7QaDDcvBpLfWgeHfmTkfr5sDEPK7NYxr/4mmc2Dkd/wZ/f98ea3ErvzpDT+DSe6YDybVuAcM71Vi3pvErJXErvpOA1wJbD6aAmZANP0iH20GRJYwWgLvBqQOpsC42gt6ty5zie49wchnjCu/nr8j3QWMnm9rPgNGz/seezfAd4OXez4zoMgOmwEd3YDGg53BbNs7FMxvZ14As/OH38HwWol/3TQIjO/98/VCYr5eSKzrSU9B8F4k5r1KvLWhKxjWSmJdT49DfAP0oTb2oYAZ4EPFCDnMgAji+TjUaUDtvBVg3poyF0HcOrkGjF778lOzwCxJNYPxsamgHKvSJ8Do/vSY9yIx9y7xzJplYMa+PR9MUC8y5zRAFhnxKWAGxKdtXpnNgLxkim9RlgF8Pm5PrFvVOfj8K7Fr/Zvrd4PR+fSY10qs5131XOul5yBc+fV8lgF6gY3jVcAMiFdfZ3YzwCFR3NP/AgAA///uMxayAAAABklEQVQDAPahuMqaeBpcAAAAAElFTkSuQmCC">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Beis Moshiach Magazine · Moshiach, Geulah, the Rebbe &amp; Chassidus</title>
<meta name="description" content="Beis Moshiach, the weekly Chabad magazine: Moshiach and Geulah, the Rebbe, Chassidus, the parsha and the stories of Chassidim, in 3,541 articles.">
<!-- The imago badge holds the bottom-right corner (18px up, 37px tall), so the
     install chip sits above it and leaves it clear once the chip is gone. -->
<meta name="pwa-install-offset" content="66">
<link rel="canonical" href="https://beismoshiach.org/">
<meta property="og:type" content="website"><meta property="og:site_name" content="beismoshiach.org">
<meta property="og:title" content="Beis Moshiach Magazine · Moshiach, Geulah, the Rebbe &amp; Chassidus">
<meta property="og:description" content="Beis Moshiach, the weekly Chabad magazine: Moshiach and Geulah, the Rebbe, Chassidus, the parsha and the stories of Chassidim, in 3,541 articles.">
<meta property="og:url" content="https://beismoshiach.org/">
<link rel="preconnect" href="https://fonts.googleapis.com"><link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=Fraunces:ital,opsz,wght@0,9..144,400;0,9..144,600;0,9..144,900;1,9..144,400&family=Geist:wght@300;400;500&family=JetBrains+Mono:wght@400;500&display=swap" rel="stylesheet">
<link rel="stylesheet" href="assets/site.css">
<style>
  /* Landing — CULTURE/PUBLISHING playbook: one enormous photograph, an
     oversized display voice against small monospaced metadata, generous space,
     motion that narrates rather than decorates. */
  body{background:var(--parchment)}
  .wk{max-width:1240px;margin:0 auto;padding:0 clamp(1.25rem,4vw,3.5rem)}
  .kick{font-family:var(--mono);font-size:.68rem;letter-spacing:.1em;text-transform:uppercase;
        color:var(--royal);display:flex;align-items:center;gap:.7rem;margin:clamp(2rem,5vw,3.5rem) 0 1.1rem}
  .kick::after{content:"";flex:1;height:1px;background:var(--rule)}
  .lead{display:grid;grid-template-columns:1.05fr .95fr;gap:clamp(1.5rem,4vw,3.2rem);align-items:center;
        padding-bottom:clamp(2rem,5vw,3.5rem);border-bottom:1px solid var(--rule)}
  .lead-shot{margin:0;overflow:hidden;border-radius:3px;background:var(--parchment-deep)}
  /* Photographs of the Rebbe are never cropped to fit a box. The art is 3:2
     and the archive photos are close to it, so heights stay even anyway. */
  .lead-shot img{display:block;width:100%;height:auto;
        transform:scale(1.02);transition:transform 1.4s var(--ease)}
  .lead:hover .lead-shot img{transform:scale(1)}
  /* 28-44px, his ruling on headings (15 October 2026) */
  .lead h1{font-family:var(--display);font-weight:900;font-size:clamp(1.75rem,3.2vw,2.75rem);
        line-height:.98;letter-spacing:-.02em;margin:0 0 1rem;color:var(--ink)}
  .lead:hover h1{color:var(--royal)}
  /* the invitation to send a story, under the lead (submit.html) */
  .subwrap{margin:1.1rem 0 1.4rem}
  .subcall{display:flex;align-items:center;gap:1rem;flex-wrap:wrap;padding:.75rem 1rem;
        border:1px solid var(--rule);border-left:4px solid var(--royal);border-radius:4px;
        background:var(--surface,#fff);color:var(--ink);text-decoration:none}
  .subcall .sc-k{font-family:var(--mono);font-size:.72rem;letter-spacing:.06em;text-transform:uppercase;color:var(--royal)}
  .subcall .sc-t{flex:1 1 320px;font-size:1rem;line-height:1.45}
  .subcall .sc-b{font-weight:700;font-size:.95rem;color:#fff;background:var(--royal);border-radius:4px;padding:.45rem 1rem;white-space:nowrap}
  .subcall:hover .sc-b{opacity:.9}
  .dek{font-size:1.05rem;line-height:1.6;color:var(--ink-soft);margin:0 0 1.1rem;max-width:46ch}
  /* the piece's own opening, under the magazine's dek */
  .lead-txt .open{font-size:.94rem;line-height:1.65;color:var(--ink-soft);opacity:.86;
        margin:0 0 1.1rem;max-width:48ch;border-left:2px solid var(--parchment-edge);
        padding-left:.9rem}
  .meta{font-family:var(--mono);font-size:.7rem;letter-spacing:.04em;color:var(--royal);margin:0}
  /* Pictured cards on a twelve-column grid, shared out by how many there are
     (row_html sets n<count>): three or six run in threes, four in fours, two
     in halves, five as two over three, one beside its words. No orphan at the
     end of a row, and every picture in a row the same height. */
  .row{display:grid;align-items:start;grid-template-columns:repeat(12,minmax(0,1fr));
       gap:clamp(1.2rem,2.5vw,1.8rem) clamp(1rem,2.5vw,1.8rem);padding-bottom:1.6rem}
  .row>.card{grid-column:span 4}
  .row.n2>.card,.row.n5>.card:nth-child(-n+2){grid-column:span 6}
  .row.n4>.card{grid-column:span 3}
  .row.n1>.card{grid-column:1/-1;display:grid;grid-template-columns:minmax(0,1fr) minmax(0,1fr);
       gap:clamp(1.2rem,3vw,2.4rem);align-items:center}
  .row.n1>.card figure{margin:0}
  .row[hidden],.list[hidden]{display:none}
  @media(max-width:900px){.row>.card,.row.n4>.card,.row.n5>.card:nth-child(-n+2){grid-column:span 6}
    .row.n3>.card:last-child,.row.n5>.card:last-child{grid-column:1/-1}}
  @media(max-width:560px){.row>.card,.row.n4>.card,.row.n5>.card:nth-child(-n+2){grid-column:1/-1}
    .row.n1>.card{grid-template-columns:1fr}}
  /* The pieces without a picture of their own: an even list of headings under
     the pictures, each on a hairline, rather than boxes of type in the grid. */
  .list{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));column-gap:clamp(1rem,2.5vw,1.8rem);
       padding-bottom:clamp(1.6rem,4vw,2.6rem)}
  .row:not([hidden])+.list{margin-top:-.4rem}
  .list .card.txt{display:block;padding:1rem 0 1.1rem;background:none;border:0;border-top:1px solid var(--rule);
       border-radius:0;transform:none}
  .list .card.txt:hover{transform:none}
  .list .card.txt h3{font-size:1.12rem;margin-bottom:.35rem}
  .list .card.txt .blurb{-webkit-line-clamp:3;line-clamp:3;font-size:.9rem;margin-bottom:.45rem}
  @media(max-width:900px){.list{grid-template-columns:repeat(2,minmax(0,1fr))}}
  @media(max-width:560px){.list{grid-template-columns:1fr}}
  /* THE FRONT PAGE (30 December 2026, his ask for a good-looking desktop
     landing): three columns on hairline rules, as a magazine's front. The
     week's lead in the centre, the day's own pieces left, the video or New
     writing right; everything that matters this week inside the first screen. */
  .wk.en{max-width:1320px}
  .front{display:grid;grid-template-columns:17.5rem minmax(0,1fr) 16.5rem;align-items:start;
       padding:1.6rem 0 1.9rem;border-bottom:1px solid var(--rule)}
  .front>div{min-width:0}
  .front .rail-l{padding-right:1.8rem;border-right:1px solid var(--rule)}
  .front .front-c{padding:0 1.9rem}
  .front .rail-r{padding-left:1.8rem;border-left:1px solid var(--rule)}
  .front.no-l{grid-template-columns:minmax(0,1fr) 16.5rem}
  .front.no-r{grid-template-columns:17.5rem minmax(0,1fr)}
  .front.no-l.no-r{grid-template-columns:minmax(0,1fr)}
  .front.no-l .rail-l,.front.no-r .rail-r{display:none}
  .front.no-l .front-c{padding-left:0}
  .front.no-r .front-c{padding-right:0}
  .front .kick{margin:0 0 .75rem}
  .wk .front .lead{display:block;padding:0;border:0}
  .wk .front .lead-shot{margin:0 0 1.05rem}
  .wk .front .lead h1{font-size:clamp(1.9rem,2.45vw,2.6rem);font-weight:900;line-height:1.02;margin:0 0 .7rem}
  .wk .front .lead .dek{max-width:none;font-size:1.06rem;margin:0 0 .8rem}
  .wk .front .lead .open{display:none}
  .front.no-l.no-r .lead{display:grid;grid-template-columns:1.05fr .95fr;gap:2.4rem;align-items:center}
  .front.no-l.no-r .lead-shot{margin:0}
  /* left: his dated pieces, stacked, picture over words */
  .rail-l .firsts,.rail-l .firsts.one{display:block;padding:0;border:0}
  .rail-l .firsts .feature,.rail-l .firsts.one .feature{display:block;padding:0 0 1.2rem;margin:0 0 1.1rem;
       border-bottom:1px solid var(--rule)}
  .rail-l .firsts .feature figure{margin:0 0 .85rem}
  .rail-l .firsts .feature h2{font-size:1.5rem;line-height:1.08}
  .rail-l .firsts .feature .dek{font-size:.95rem;line-height:1.55;-webkit-line-clamp:4;line-clamp:4}
  .rail-l .reel-more li:nth-child(n+5){display:none}
  .rail-l .reel-more li:nth-child(4){border-bottom:0}
  .rail-l .reel-more li{padding:.55rem 0}
  .rail-l .reel-more a{font-size:1rem;line-height:1.25}
  .rail-l .list{display:block;padding:0;margin:0}
  .rail-l .list::before{content:"Also this week";display:block;font-family:var(--mono);font-size:.68rem;
       letter-spacing:.1em;text-transform:uppercase;color:var(--royal);margin:0 0 .4rem}
  .rail-l .list .card.txt{padding:.85rem 0}
  .rail-l .list .card.txt:first-child{border-top:0;padding-top:.2rem}
  .rail-l .list .card.txt h3{font-size:1.12rem}
  .rail-l .list .card.txt:nth-child(n+4) .blurb{display:none}
  /* right: the video, or New writing */
  .reel-f{margin:0}
  .reel-f .reel-v{position:relative;background:#0a0a0b;border-radius:3px;overflow:hidden}
  .reel-f .reel-v iframe{position:absolute;inset:0;width:100%;height:100%;border:0}
  .rail-r .reel-f .kick{margin:0 0 .55rem}
  .rail-r .reel-f h2{font-family:var(--display);font-weight:700;font-size:1.3rem;line-height:1.12;
       letter-spacing:-.01em;margin:.75rem 0 .35rem;color:var(--ink)}
  .reel-f .meta a{color:inherit}
  .rail-r .now{display:block;padding:0;margin:0;border:0}
  .rail-r .now-lead{display:block}
  .rail-r .now-lead figure{margin:0 0 .75rem}
  .rail-r .now-lead h2{font-size:1.3rem;line-height:1.12}
  .rail-r .now-open{font-size:.93rem;display:-webkit-box;-webkit-box-orient:vertical;-webkit-line-clamp:5;
       line-clamp:5;overflow:hidden}
  .rail-r .now-rest{margin-top:1rem}
  .rail-r .now-rest a:first-child{border-top:1px solid var(--rule);padding-top:.7rem}
  /* a drawing on paper takes the page's own parchment (ink() in the build) */
  @media not (prefers-color-scheme:dark){
    .wk figure.ink{background:var(--parchment);isolation:isolate}
    figure.ink img{filter:brightness(var(--ink,1));mix-blend-mode:multiply}
  }
  /* section heads: the magazine's own, a heavy rule over a display line */
  .kick.sec,.wk>#nowbox>.kick{font-family:var(--display);font-size:1.35rem;font-weight:700;letter-spacing:-.005em;
       text-transform:none;color:var(--ink);margin:2.6rem 0 1.2rem;padding-top:.65rem;border-top:2px solid var(--ink)}
  .kick.sec::after,.wk>#nowbox>.kick::after{display:none}
  /* the archive: small pictures beside their words, three to a row */
  .row.compact{grid-template-columns:repeat(3,minmax(0,1fr));row-gap:1.5rem}
  .row.compact>.card{grid-column:auto;display:grid;grid-template-columns:8.5rem minmax(0,1fr);
       column-gap:1rem;align-content:start}
  .row.compact>.card>*{grid-column:2}
  .row.compact>.card>figure{grid-column:1;grid-row:1/span 5;margin:0;align-self:start;background:none}
  .row.compact .card h3{font-size:1.05rem}
  .row.compact .card .blurb{-webkit-line-clamp:2;line-clamp:2;font-size:.86rem}
  .row.compact .card .why{margin-bottom:.35rem}
  /* between a laptop and a phone: the right column goes under the other two */
  @media(max-width:1180px){
    .front,.front.no-l{grid-template-columns:15rem minmax(0,1fr)}
    .front.no-l{grid-template-columns:minmax(0,1fr)}
    .front .front-c{padding-right:0}
    .front .rail-r{grid-column:1/-1;border-left:0;padding:1.4rem 0 0;margin-top:1.5rem;border-top:1px solid var(--rule)}
    .rail-r .reel-f{display:grid;grid-template-columns:12rem minmax(0,1fr);gap:1.4rem;align-items:start}
    .rail-r .now{display:grid;grid-template-columns:minmax(0,2fr) minmax(0,1fr);gap:1.8rem}
    .rail-r .now-lead{display:grid;grid-template-columns:minmax(0,1fr) minmax(0,1fr);gap:1.4rem}
    .rail-r .now-rest{margin-top:0}
    .row.compact{grid-template-columns:repeat(2,minmax(0,1fr))}
  }
  @media(max-width:820px){
    .front,.front.no-l,.front.no-r{grid-template-columns:minmax(0,1fr)}
    .front .front-c{order:-1;padding:0}
    .front .rail-l{border-right:0;padding:1.4rem 0 0;margin-top:1.5rem;border-top:1px solid var(--rule)}
    .rail-r .reel-f{grid-template-columns:9rem minmax(0,1fr)}
    .rail-r .now,.rail-r .now-lead{grid-template-columns:1fr}
    .row.compact{grid-template-columns:1fr}
  }
  /* THE PHONE (30 December 2026): the week's lead stays large; everything
     after it reads as a news app's rows, a small picture beside its heading,
     so the page is a scan rather than a long scroll of full-width cards. */
  @media(max-width:560px){
    .front{padding:1rem 0 1.3rem}
    .front .rail-l,.front .rail-r{margin-top:1.2rem;padding-top:1.1rem}
    .wk .front .lead h1{font-size:1.75rem}
    .wk .front .lead .dek{font-size:1rem;display:-webkit-box;-webkit-box-orient:vertical;
         -webkit-line-clamp:4;line-clamp:4;overflow:hidden}
    .kick.sec,.wk>#nowbox>.kick{font-size:1.2rem;margin:1.9rem 0 .8rem}
    /* a picture beside its words, everywhere below the lead */
    .row,.row.compact{grid-template-columns:minmax(0,1fr);row-gap:0;padding-bottom:.4rem}
    .row>.card,.row.n1>.card,.row.compact>.card,.row.n5>.card:nth-child(-n+2){grid-column:1/-1;display:grid;
         grid-template-columns:7rem minmax(0,1fr);column-gap:.9rem;align-items:start;align-content:start;
         padding:.85rem 0;border-top:1px solid var(--rule)}
    .row>.card:first-child{border-top:0;padding-top:.1rem}
    .row>.card>*{grid-column:2}
    .row>.card>figure{grid-column:1;grid-row:1/span 5;margin:0;align-self:start;background:none}
    .row .card h3,.row.compact .card h3{font-size:1.02rem;line-height:1.25;margin:0 0 .3rem}
    .row .card .blurb{display:none}
    .row .card .why{margin-bottom:.3rem}
    .list{padding-bottom:1rem}
    .list .card.txt{padding:.8rem 0}
    .list .card.txt h3{font-size:1.05rem}
    .list .card.txt .blurb{-webkit-line-clamp:2;line-clamp:2}
    /* the day's pieces and the video, the same way */
    .rail-l .firsts .feature,.rail-l .firsts.one .feature{display:grid;grid-template-columns:7rem minmax(0,1fr);
         gap:.9rem;align-items:start}
    .rail-l .firsts .feature figure{margin:0}
    .rail-l .firsts .feature h2{font-size:1.15rem}
    .rail-l .firsts .feature .dek{-webkit-line-clamp:3;line-clamp:3;font-size:.9rem}
    .rail-r .reel-f{grid-template-columns:7rem minmax(0,1fr);gap:.9rem}
    .rail-r .reel-f h2{font-size:1.1rem;margin-top:.2rem}
    .rail-r .now-lead,.wk>#nowbox .now-lead{display:grid;grid-template-columns:7rem minmax(0,1fr);gap:.9rem}
    .rail-r .now-lead h2,.wk>#nowbox .now-lead h2{font-size:1.1rem}
    .now-lead img{max-height:none}
    .now-open{display:-webkit-box;-webkit-box-orient:vertical;-webkit-line-clamp:3;line-clamp:3;overflow:hidden;font-size:.9rem}
    .subwrap{margin-top:1.6rem}
    .wk .now-lead,.wk .rail-r .now-lead{grid-template-columns:7rem minmax(0,1fr)}
  }
  /* New writing: picture beside its words, the other posts beside that. */
  .now{grid-template-columns:minmax(0,2fr) minmax(0,1fr)}
  .now-lead{display:grid;grid-template-columns:minmax(0,1fr) minmax(0,1fr);gap:1.4rem;align-items:start}
  .now-lead:not(:has(figure)){display:block!important}   /* no picture: the words take the whole width */
  .now-lead figure{margin:0;background:none}
  /* Never larger than the file and never cropped: a 370px newsletter portrait
     was being stretched across the column and cut to a pixelated close-up of
     the Rebbe's face (30 December 2026). */
  .now-lead img{width:auto;max-width:100%;height:auto;max-height:18rem;object-fit:contain}
  @media(max-width:760px){.now-lead{grid-template-columns:1fr}.now{grid-template-columns:minmax(0,1fr);gap:1rem}}
  .subwrap{margin:2.2rem 0 0}
  .card{display:block;color:inherit}
  .card figure{margin:0 0 .8rem;overflow:hidden;border-radius:3px;background:var(--parchment-deep)}
  .card img{display:block;width:100%;height:auto;aspect-ratio:3/2;object-fit:cover;
        object-position:center;background:var(--parchment-deep);transition:transform .7s var(--ease)}
  .card img.port{object-position:center 18%}   /* keep heads in frame */
  .card:hover img{transform:scale(1.05)}
  .card h3{font-family:var(--display);font-weight:600;font-size:1.12rem;line-height:1.25;
        margin:0 0 .4rem;color:var(--ink)}
  .card:hover h3{color:var(--royal)}
  /* A headline alone asks the reader to gamble. Give them the magazine's own
     opening lines and let the writing do the inviting. Clamped so a long dek
     and a short one still make a level row. */
  .card .blurb{font-size:.9rem;line-height:1.55;color:var(--ink-soft);margin:0 0 .55rem;
        display:-webkit-box;-webkit-box-orient:vertical;-webkit-line-clamp:3;
        line-clamp:3;overflow:hidden}
  /* the type card has the whole box to itself, so it can afford to say more */
  .card.txt .blurb{-webkit-line-clamp:7;line-clamp:7;font-size:.94rem;margin-bottom:.8rem}
  @media(max-width:560px){.card .blurb{-webkit-line-clamp:4;line-clamp:4}}
  /* No picture worth printing? Let the type carry it — a set-in card rather
     than a columnist's headshot stretched into a photograph. */
  .card.txt{display:flex;flex-direction:column;justify-content:center;align-self:start;
        padding:1.1rem 1.2rem;background:var(--parchment-deep);border:1px solid var(--parchment-edge);
        border-left:3px solid var(--gold-bright);border-radius:3px;
        transition:border-color .2s,transform .3s var(--ease)}
  .card.txt:hover{transform:translateY(-2px);border-color:var(--royal);border-left-color:var(--royal)}
  .card.txt h3{font-size:1.3rem}
  /* Why this piece is here this week — the parsha or the date it belongs to. */
  .why{display:inline-block;font-family:var(--mono);font-size:.58rem;letter-spacing:.1em;
        text-transform:uppercase;color:var(--royal);background:var(--royal-soft);
        border-radius:2px;padding:.28rem .5rem;margin:0 0 .5rem}
  .lead-txt .why{font-size:.64rem;margin-bottom:.9rem}
  .why.plain{color:var(--ink-soft);background:transparent;padding-left:0}
  .ways{display:flex;flex-wrap:wrap;gap:.6rem;padding-bottom:clamp(2.5rem,6vw,4rem)}
  .ways a{font-family:var(--mono);font-size:.72rem;letter-spacing:.06em;text-transform:uppercase;
        border:1px solid var(--parchment-edge);border-radius:999px;padding:.6rem 1.1rem;color:var(--ink);
        transition:border-color .2s,color .2s,background .2s}
  .ways a:hover{border-color:var(--gold-bright);color:var(--royal);background:var(--parchment-deep)}
  @media(max-width:820px){.lead{grid-template-columns:1fr}.lead-shot{order:-1}}
  /* The editor's slot. Deliberately quieter than the lead — picture smaller,
     heading a step down — so it reads as a second invitation rather than
     competing with the week's own story for the same eye. */
  .feature{display:grid;grid-template-columns:.8fr 1.2fr;gap:clamp(1.2rem,3vw,2.4rem);
        align-items:center;text-decoration:none;color:inherit;
        padding-bottom:clamp(1.6rem,4vw,2.6rem);border-bottom:1px solid var(--rule)}
  .feature figure{margin:0;overflow:hidden;border-radius:3px;background:var(--parchment-deep)}
  .feature img{display:block;width:100%;height:auto;
        transition:transform 1.2s var(--ease)}
  .feature:hover img{transform:scale(1.03)}
  .feature h2{font-family:var(--display);font-weight:700;
        font-size:clamp(1.5rem,3vw,2.3rem);line-height:1.05;letter-spacing:-.015em;
        margin:0 0 .7rem;color:var(--ink)}
  .feature:hover h2{color:var(--royal)}
  .feature .dek{margin-bottom:.7rem}
  .feature.type{grid-template-columns:1fr 1fr;align-items:start}
  /* An entry the editor has set first opens the page. Its heading takes the
     weight, and the week's lead under it steps down to second place. */
  .feature.first h2{font-size:clamp(1.9rem,3.6vw,2.75rem)}
  .feature.first .dek{font-size:1.06rem;line-height:1.6;max-width:34rem}
  .wk.has-first .lead h1{font-size:clamp(1.5rem,3vw,2.3rem);font-weight:700}
  /* His pieces at the head: a pair, each picture beside its words, so the
     week's lead still reaches the first screen. */
  .firsts{display:grid;grid-template-columns:1fr 1fr;gap:clamp(1rem,2.5vw,2rem);
        padding:1.4rem 0 1.4rem;border-bottom:1px solid var(--rule)}
  .firsts .feature{grid-template-columns:minmax(7rem,10rem) minmax(0,1fr);gap:1.1rem;align-items:start;
        padding:0;border-bottom:0}
  .firsts .feature.type{grid-template-columns:1fr}
  .firsts .feature figure{order:0}
  .firsts .feature h2{font-size:clamp(1.35rem,2.1vw,1.85rem);line-height:1.08;margin:0 0 .5rem}
  .firsts .feature .dek{font-size:.98rem;line-height:1.6;margin:0 0 .5rem;max-width:none;
        display:-webkit-box;-webkit-box-orient:vertical;-webkit-line-clamp:5;line-clamp:5;overflow:hidden}
  .firsts .feature .why{margin-bottom:.45rem}
  .firsts.one{grid-template-columns:1fr}
  .firsts.one .feature{grid-template-columns:minmax(9rem,13rem) minmax(0,40rem)}
  /* A vort is the quotation itself: never clamped, in the reading face, and
     the wider half of the row. */
  .firsts:not(.one):has(.vort){grid-template-columns:1.45fr 1fr}
  .firsts .feature.vort .dek{display:block;-webkit-line-clamp:none;line-clamp:none;overflow:visible;
        color:var(--ink);font-size:1.12rem;line-height:1.55}
  @media(max-width:900px){.firsts:not(.one):has(.vort){grid-template-columns:1fr}}
  @media(max-width:900px){.firsts{grid-template-columns:1fr}}
  @media(max-width:560px){.firsts .feature,.firsts.one .feature{grid-template-columns:6.5rem minmax(0,1fr)}}
  .wk.has-first .top .kick{margin-top:1.4rem}
  .wk.has-first .lead{align-items:start}
  .firsts.below{margin:0 0 .4rem;padding-top:1.2rem}
  .reel{display:grid;grid-template-columns:var(--cols,1.2fr .8fr);gap:clamp(1.1rem,2.4vw,2rem);align-items:start;
        padding-bottom:1.5rem;margin:1.5rem 0;border-bottom:1px solid var(--rule)}
  .reel-f{margin:0;min-width:0}
  .reel-f figcaption{margin-top:.8rem}
  .reel .kick{margin-top:0;margin-bottom:.6rem}
  .reel-v{position:relative;aspect-ratio:4/3;background:#0a0a0b;border-radius:3px;overflow:hidden}
  .reel-v iframe{position:absolute;inset:0;width:100%;height:100%;border:0}
  .reel h2{font-family:var(--display);font-weight:700;font-size:clamp(1.15rem,1.7vw,1.5rem);
        line-height:1.15;letter-spacing:-.01em;margin:0 0 .4rem;color:var(--ink)}
  .reel .meta a{color:inherit}
  .reel-more{list-style:none;margin:0;padding:0}
  .reel-more li{padding:.6rem 0;border-bottom:1px solid var(--rule)}
  .reel-more li:last-child{border-bottom:0;padding-bottom:0}
  .reel-more a{display:block;font-family:var(--display);font-weight:600;font-size:1.1rem;
        line-height:1.25;color:var(--ink);text-decoration:none}
  .reel-more a:hover{color:var(--royal)}
  .reel-more .by{display:block;margin-top:.2rem;font-family:var(--mono);font-size:.7rem;
        letter-spacing:.04em;color:var(--ink-soft)}
  @media(max-width:820px){.reel{grid-template-columns:1fr}.reel-f.tall .reel-v{max-width:13rem}}
  .feature .feat-open{margin:0;font-family:var(--display);font-size:1.18rem;line-height:1.5;
    color:var(--ink);border-left:2px solid var(--royal);padding-left:1.1rem}
  @media(max-width:820px){.feature.type{grid-template-columns:1fr}}
  @media(max-width:820px){.feature{grid-template-columns:1fr}.feature figure{order:-1}}
  /* A story in the news: a heading of its own and link-outs to the source. */
  /* Set apart from the magazine's own pieces: a royal panel, smaller than
     the editor's slot, thumbnails rather than photographs at width. */
  .spot{--sp-bg:#0042AF;--sp-ink:#FEF1D0;--sp-soft:#FEF1D0b3;--sp-line:#FEF1D02e;
        background:var(--sp-bg);color:var(--sp-ink);border-radius:4px;
        border-top:4px solid var(--gold-bright);max-width:960px;
        margin:clamp(2rem,5vw,3rem) auto;padding:clamp(1.2rem,3vw,1.9rem) clamp(1.1rem,3vw,2rem)}
  @media (prefers-color-scheme:dark){.spot{--sp-bg:#0B1F4D}}
  .spot header{display:grid;grid-template-columns:auto 1fr;column-gap:1.4rem;align-items:baseline;
        padding-bottom:1rem;border-bottom:1px solid var(--sp-line)}
  .spot .sk{font-family:var(--mono);font-size:.62rem;letter-spacing:.12em;text-transform:uppercase;
        color:var(--gold-bright);margin:0;grid-column:1/-1}
  .spot h2{font-family:var(--display);font-weight:700;font-size:clamp(1.35rem,2.6vw,1.8rem);
        line-height:1.1;margin:.35rem 0 0;color:var(--sp-ink)}
  .spot header p:not(.sk){font-size:.86rem;line-height:1.55;color:var(--sp-soft);margin:.35rem 0 0}
  @media(max-width:700px){.spot header{grid-template-columns:1fr}}
  .spot ul{list-style:none;margin:0;padding:0;display:grid;grid-template-columns:repeat(2,1fr);
        column-gap:1.6rem}
  @media(max-width:700px){.spot ul{grid-template-columns:1fr}}
  .spot li{border-bottom:1px solid var(--sp-line)}
  .spot li:nth-last-child(-n+2){border-bottom:0}
  @media(max-width:700px){.spot li:nth-last-child(2){border-bottom:1px solid var(--sp-line)}}
  .spot li a{display:flex;gap:.9rem;align-items:flex-start;padding:.9rem 0;color:inherit}
  /* 3:2, the photos' own shape: the Rebbe's photograph is not cropped to fit */
  .spot .th{flex:0 0 108px;aspect-ratio:3/2;border-radius:3px;overflow:hidden;background:#FEF1D01a;
        display:flex;align-items:center;justify-content:center}
  .spot .th img{width:100%;height:100%;object-fit:contain;filter:saturate(.9)}
  .spot .yr{font-family:var(--display);font-weight:900;font-size:1.05rem;color:var(--gold-bright)}
  .spot .tx{display:flex;flex-direction:column;gap:.3rem;min-width:0}
  .spot strong{font-family:var(--display);font-weight:600;font-size:1rem;line-height:1.25}
  .spot li a:hover strong{text-decoration:underline;text-decoration-color:var(--gold-bright);
        text-underline-offset:3px}
  .spot .mt{font-family:var(--mono);font-size:.62rem;letter-spacing:.03em;color:var(--sp-soft)}
  .spot .cr{font-family:var(--mono);font-size:.56rem;color:var(--sp-soft);opacity:.8}
  /* Split opening: the week's lead and the news box share the top of the
     page, half and half; the lead stacks its picture over its text. */
  .top.split{display:grid;grid-template-columns:1fr 1fr;gap:clamp(1.5rem,3.5vw,2.8rem);
        align-items:start;padding-bottom:clamp(2rem,5vw,3.5rem);border-bottom:1px solid var(--rule)}
  .top.split .lead{grid-template-columns:1fr;gap:1.3rem;padding-bottom:0;border-bottom:0}
  .top.split .lead-shot{order:-1}
  .top.split .lead h1{font-size:clamp(2rem,3.8vw,3.2rem)}
  .top.split .spot{max-width:none;margin:clamp(2rem,5vw,3.5rem) 0 0}
  .top.split .spot header{grid-template-columns:1fr}
  .top.split .spot ul{grid-template-columns:1fr}
  .top.split .spot li:nth-last-child(2){border-bottom:1px solid var(--sp-line)}
  @media(max-width:900px){.top.split{grid-template-columns:1fr}
    .top.split .spot{margin-top:0}}
  /* Motion narrates: sections arrive as you reach them. Native scroll-driven,
     no library; entirely absent when the visitor asks for less motion. */
  @media (prefers-reduced-motion:no-preference){
    @supports (animation-timeline:view()){
      .reveal{animation:rise linear both;animation-timeline:view();animation-range:entry 0% entry 55%}
      @keyframes rise{from{opacity:0;transform:translateY(18px)}to{opacity:1;transform:none}}
    }
  }
</style></head><body>
<header class="bm-topbar"><div class="bm-inner">
  <a class="bm-wordmark" href="/">beismoshiach<span class="bm-tld">.org</span></a>
  <nav><a href="/topics">Topics</a><a href="/parsha">Parsha</a><a href="/collections">Collections</a><a href="/science/">Convergence</a>
    <a href="/archives">Archives</a><a href="/search">Search</a><a class="langsw" href="/he/">עברית</a></nav>
</div></header>
<main class="wk en{{HASFIRST}}" data-week="{{WEEK}}" data-pinned="{{PINNED}}" data-nolead="{{NOLEAD}}" data-leadpin="{{LEADPIN}}">
{{MEMORIAL}}
  <section class="front{{FRONTCLS}}">
  <div class="rail-l">{{RAIL_L}}</div>
  <div class="front-c"><p class="kick" id="kick">This week · {{KICKER}}</p>
  <div id="lead">{{LEAD}}</div></div>
  <div class="rail-r">{{RAIL_R}}</div>
  </section>
{{FRONTJS}}{{SPOTLIGHT}}
{{REEL}}{{FEATURE}}
  <p class="kick sec">More for this week</p>
  {{CARDS}}
{{NOW}}
  <p class="kick sec" id="weekpoll-kick">The week&rsquo;s question</p>
  <!-- Filled by assets/poll.js from /api/poll. Both this and the kicker above
       remove themselves on any week the editor has not set a question, so the
       page never announces an absence. Written by admin-poll.html. -->
  <section id="weekpoll" class="reveal" aria-label="The week&rsquo;s question" hidden></section>
  <p class="kick sec">From the archive</p>
  {{EVER}}
{{SUBMIT}}
  <p class="kick sec">Ways in</p>
  <nav class="ways reveal">
    <a href="/collections">Collections</a><a href="/archives">The archive · 3,541 articles</a>
    <a href="/topics">Topics</a><a href="/parsha">By parsha</a><a href="/search">Search</a>
    <a href="/science/">Moshiach &amp; Science</a>
    <a href="https://www.moshiach101.info/" target="_blank" rel="noopener">Moshiach 101 ↗</a>
    <a id="installapp" href="#" hidden>Install the app</a>
  </nav>
</main>
<footer class="colophon"><div class="wrap">
  <div class="cf-brand">beismoshiach.org</div>
  A unified archive · 3,541 articles preserved.<br>
  <span style="opacity:.6">Chosen each week for the parsha and the Chabad calendar.</span>
</div></footer>
<script>
/* Keep the page current without a rebuild: the schedule is precomputed, so the
   browser only has to look up the visitor's own week and re-render if it has
   moved on since this HTML was written. */
(function(){
  var main=document.querySelector('.wk'); if(!main) return;
  fetch('assets/weekly.json',{cache:'no-cache'}).then(function(r){return r.json();}).then(function(d){
    var today=new Date().toISOString().slice(0,10);
    var wk=null;
    for(var i=0;i<d.schedule.length;i++){ if(d.schedule[i].w>=today){ wk=d.schedule[i]; break; } }
    /* which half of the run-up to Shabbos: 0, then 1 from Wednesday. The page
       is built for one slot; when the reader's own slot has moved past it, the
       week's pool is turned over here rather than waiting for a rebuild. */
    var half=((Date.parse(wk.w)-Date.parse(today))/864e5)>3?0:1;
    /* An occasion the reader is already past leaves the week: a week can hold
       two, and the page leads on whichever stands first. The day itself is
       never dropped — the same rule the builder applies. */
    var ON=wk.on||{},UNTIL=wk.until||{},TAGS=(wk.tags||[]),past=TAGS.filter(function(t){
      return ON[t]&&(UNTIL[t]||ON[t])<today;});
    if(past.length) TAGS=TAGS.filter(function(t){return past.indexOf(t)<0;});
    /* An occasion that is today, or begins tomorrow, runs the page; the parsha
       takes it back when the day is out. The same rule the builder applies. */
    var tomorrow=new Date(Date.parse(today)+864e5).toISOString().slice(0,10);
    var front=TAGS.filter(function(t){return ON[t]&&ON[t]<=tomorrow;});
    if(front.length) TAGS=front.concat(TAGS.filter(function(t){return front.indexOf(t)<0;}));
    /* The slot carries the tag order, so the page turns over when a day
       arrives or passes and not only when the week or its half does. */
    var slot=wk.w+'-'+half+'|'+TAGS.join(',');
    if(slot===main.dataset.week) return;                    // already current
    var seen={},list=[],here={};
    TAGS.forEach(function(t){here[t]=1;});
    var inSeason=function(s){var st=(d.season||{})[s]||[];
      return !st.length||st.some(function(x){return here[x];});};
    var why={},SER=d.series||{},PRT=d.parts||{};
    /* The feature slot and the spotlight are rendered server-side and this
       script never sees them, so without this a piece the editor placed by
       hand comes back as a card as well. */
    var PIN={}; (main.dataset.pinned||'').split(/\s+/).forEach(function(s){ if(s) PIN[s]=1; });
    /* a later part folds onto its opening, so a series takes one slot and
       takes it in order — the same rule the builder applies */
    var headOf=function(s){return SER[s]||s;};
    TAGS.forEach(function(t){(d.tags[t]||[]).forEach(function(s0){
      var s=headOf(s0);
      if(!seen[s]&&!PIN[s]&&inSeason(s0)){seen[s]=1;list.push(s);why[s]=t;}});});
    if(list.length<13&&d.evergreen.length){
      var off=Math.floor(Date.parse(wk.w)/6048e5)%d.evergreen.length;
      for(var j=0;j<d.evergreen.length&&list.length<13;j++){
        var s=headOf(d.evergreen[(off+j)%d.evergreen.length]);
        if(seen[s]||PIN[s]) continue;
        if(!inSeason(s)) continue;               /* out of season? wait its turn */
        seen[s]=1;list.push(s);
      }
    }
    if(half&&list.length>7) list=list.slice(3).concat(list.slice(0,3));
    var arts=list.map(function(s){var a=d.articles[s];
      return a?Object.assign({},a,{_why:why[s]||''}):null;}).filter(Boolean);
    /* the same rules the builder applies, so a week that turns over without a
       rebuild does not slide back to one columnist and lifted sentences */
    var akey=function(n){n=(n||'').toLowerCase().replace(/\b(rabbi|reb|rav|harav)\b/g,' ')
        .replace(/\b[a-z]\./g,' ').replace(/[^a-z ]/g,' ').trim().split(/\s+/);
      return n.length?n[n.length-1]:'?';};
    var headline=function(a){var ti=(a.t||'').trim();
      if(!ti||ti.split(/\s+/).length<2) return false;
      if(ti[0]===ti[0].toLowerCase()&&ti[0]!==ti[0].toUpperCase()) return false;
      if(/^(it|he|she|they|there|we|this|that)\s+(was|were|is|are|had|have|has|will|would|could|began|went)/i.test(ti)) return false;
      if(/[?!]$/.test(ti)) return true;
      return ti.length<=45||ti.split(/\s+/).length<=8;};
    var seenA={},kept=[];
    arts.forEach(function(a){var k=akey(a.a);
      if((seenA[k]||0)>=2) return; seenA[k]=(seenA[k]||0)+1; kept.push(a);});
    if(kept.length>1){var h=kept.slice(1).sort(function(x,y){
      return (headline(x)?0:1)-(headline(y)?0:1);}); kept=[kept[0]].concat(h);}
    arts=kept;
    if(!arts.length) return;
    var esc=function(x){return String(x==null?'':x).replace(/[&<>"]/g,function(c){
      return {'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c];});};
    var meta=function(a){return [a.a,a.c,a.i?('#'+a.i):''].filter(Boolean).join(' · ');};
    var FB='storage/landing/topics.jpg';
    var used={};
    var art=function(a){return a.img&&a.img.indexOf('category-pics')<0&&a.w>=400;};
    var AM=d.art||{season:{},dept:{}};
    var LB=wk.labels||{};
    var whyOf=function(a){return LB[a._why||'']||'';};
    var parts=function(a){var n=(PRT[a.s]||[]).length;
      return n>1?'<span class="ofparts">In '+(n===2?'two':n)+' parts</span>':'';};
    var chip=function(a){var w=whyOf(a);
      return '<span class="why'+(w?'':' plain')+'">'+esc(w||a.c||'From the archive')+'</span>'+parts(a);};
    /* Beis Moshiach separates dek clauses with an asterisk; set it as a
       middot, which is what that break looks like on screen */
    var sep=function(s){return s.replace(/ \*+ /g,' · ');};
    /* the magazine's own dek, verbatim; a type card gets the opening too */
    var blurb=function(a,txt){var s=a.d||a.x||'';
      if(a.d&&a.x&&(txt||a.d.length<110)) s=a.d+' * '+a.x;
      return s?'<p class="blurb">'+sep(esc(s))+'</p>':'';};
    var picCard=function(a,src){ used[src]=1;
      return '<a class="card" href="articles/'+esc(a.s)+'.html">'+
        '<figure><img src="'+esc(src)+'" alt="" loading="lazy"></figure>'+
        chip(a)+'<h3>'+esc(a.t)+'</h3>'+blurb(a)+'<p class="meta">'+esc(meta(a))+'</p></a>';};
    var artFor=function(a){        /* the piece's own reason first, then the week's, then dept */
      var o=[],own=a._why,push=function(f){if(f&&o.indexOf(f)<0)o.push(f);};
      push(AM.season[own]);                       /* the date it is here for */
      push(AM.dept[(a.c||'').trim()]);            /* else what it is */
      return o;};   /* never another date's art — it would contradict the badge */
    var card=function(a){
      if(art(a)&&!used[a.img]) return picCard(a,a.img);
      /* No department art on cards. It put a generic parsha, sichah or
         editorial picture on an article it had nothing to do with, and the
         build stopped doing it (ART_FOR_CARDS); this is the same rule here,
         or it all comes back the first time a week rolls over. */
      return '<a class="card txt" href="articles/'+esc(a.s)+'.html">'+
        chip(a)+'<h3>'+esc(a.t)+'</h3>'+blurb(a,1)+'<p class="meta">'+esc(meta(a))+'</p></a>';};
    /* lead on the strongest picture — headshots read poorly at hero size */
    var photo=function(a){return a.img&&a.img.indexOf('category-pics')<0&&a.w>=430&&a.w/Math.max(a.h,1)>=1.15;};
    var HEROES=['storage/landing/topics.jpg','storage/landing/archive.jpg','storage/landing/parsha.jpg','storage/landing/dvar-malchus.jpg','storage/landing/moshiach-geula.jpg'];
    /* pieces the editor has taken out of the lead: a card, never the lead,
       unless the week has nothing else. The builder's NOT_LEAD. */
    var NOL={}; (main.dataset.nolead||'').split(/\s+/).forEach(function(s){ if(s) NOL[s]=1; });
    var may=arts.filter(function(a){return !NOL[a.s];});
    var L=may.filter(photo)[0];
    /* the editor's pick for the lead, between its dates: the builder's LEAD_PIN */
    var LP=(main.dataset.leadpin||'').split('|');
    if(LP[0]&&today>=LP[2]&&today<=LP[3]&&d.articles[LP[0]]){
      L=Object.assign({},d.articles[LP[0]],{_why:LP[1]});
      arts=arts.filter(function(a){return a.s!==L.s;}); }
    if(L) used[L.img]=1;
    if(!L){L=Object.assign({},may[0]||arts[0]);
      var AM0=d.art||{season:{},dept:{}},hero=null;
      TAGS.forEach(function(t){if(!hero&&AM0.season[t])hero=AM0.season[t];});
      if(!hero)hero=AM0.dept[(L.c||'').trim()];
      L.img=hero||HEROES[Math.floor(Date.parse(wk.w)/6048e5)%HEROES.length];}
    arts=[L].concat(arts.filter(function(a){return a.s!==L.s;}));
    /* a piece taken out of the lead keeps a card: the builder's rule */
    arts.slice(7).filter(function(k){return NOL[k.s];}).forEach(function(k){
      arts.splice(arts.indexOf(k),1);
      for(var i=Math.min(6,arts.length-1);i>=1;i--){ if(!NOL[arts[i].s]){ arts.splice(i,1); break; } }
      arts.splice(6,0,k); });
    var occ=(TAGS[0]&&ON[TAGS[0]])?((wk.labels||{})[TAGS[0]]||''):'';
    document.getElementById('kick').textContent='This week · '+(occ?occ+' · ':'')+
      ((wk.p?('Parshas '+wk.p):'')+(wk.p&&wk.hd?' · ':'')+(wk.hd?('Shabbos '+wk.hd):''));
    document.getElementById('lead').innerHTML='<a class="lead" href="articles/'+esc(L.s)+'.html">'+
      '<figure class="lead-shot"><img src="'+esc(L.img||FB)+'" alt=""></figure>'+
      '<div class="lead-txt">'+chip(L)+'<h1>'+esc(L.t)+'</h1><p class="dek">'+sep(esc(L.d||''))+'</p>'+
      (L.x?'<p class="open">'+esc(L.x)+'</p>':'')+
      '<p class="meta">'+esc(meta(L))+'</p></div></a>';
    /* pictured cards in the row, type cards in the list under it: the
       builder's split_cards */
    var cs=arts.slice(1,7).map(card),
        pics=cs.filter(function(c){return c.indexOf('class="card txt"')<0;}),
        txts=cs.filter(function(c){return c.indexOf('class="card txt"')>=0;}),
        row=document.getElementById('cards'),lst=document.getElementById('cardlist');
    row.innerHTML=pics.join(''); row.className='row reveal n'+pics.length; row.hidden=!pics.length;
    if(lst){lst.innerHTML=txts.join(''); lst.hidden=!txts.length;}
    main.dataset.week=slot;
  }).catch(function(){/* the rendered week stands */});
})();
</script>
<script>
/* Offer the app where the other ways in are listed. The link only appears when
   the browser says the site is actually installable.

   pwa.js owns the install event and the record of having asked, so this defers
   to it rather than catching beforeinstallprompt itself — two listeners racing
   for one event means whichever fires second calls prompt() on an event already
   spent, and the corner chip and this link would forget each other's answer. */
/* pwa.js is deferred, so it has not run yet at this point in the body — a
   deferred script executes after parsing but before DOMContentLoaded, which
   is exactly the moment to look for it. */
addEventListener('DOMContentLoaded',function(){
  var a=document.getElementById('installapp'); if(!a) return;
  var pwa=window.pwaInstall;
  if(!pwa||pwa.standalone) return;                 // nothing to offer
  pwa.onAvailable(function(){ a.hidden=false; });
  a.addEventListener('click',function(e){
    e.preventDefault();
    a.hidden=true;                                  // asked once, either way
    pwa.prompt();
  });
  addEventListener('appinstalled',function(){ a.hidden=true; });
});
</script>
<script src="assets/poll.js" defer></script>
<!-- chanukah:start -->
<script>
/* Chanukah light: a hairline of gold at the top of the page with that night's lights,
   added from the right. No wash or glow behind content (his standing rule).
   Self-dating: shows only from the first evening through Zos Chanukah, 5787-5791.
   Preview any night with ?chanukah=1..8 (9 = Zos Chanukah). Nothing to remove afterward. */
(function () {
  var E = [[2026, 11, 4], [2027, 11, 24], [2028, 11, 12], [2029, 11, 1], [2030, 11, 20]]; // first-candle evenings, month 0-based
  var now = new Date(), d = -1, q = /[?&]chanukah=(\d)/.exec(location.search);
  if (q) d = q[1] === '9' ? 7.8 : +q[1] - 0.5;
  else for (var i = 0; i < E.length; i++) {
    var x = (now - new Date(E[i][0], E[i][1], E[i][2], 16, 0)) / 864e5;
    if (x >= 0 && x < 8.07) { d = x; break; }
  }
  if (d < 0) return;
  var night = Math.min(8, Math.floor(d) + 1), zos = d >= 7.66;
  var he = /^he|^yi/i.test(document.documentElement.lang || '');
  var en = ['first', 'second', 'third', 'fourth', 'fifth', 'sixth', 'seventh', 'eighth'];
  var hw = ['ראשון', 'שני', 'שלישי', 'רביעי', 'חמישי', 'שישי', 'שביעי', 'שמיני'];
  var label = zos ? (he ? 'זאת חנוכה' : 'Zos Chanukah')
                  : (he ? 'נר ' + hw[night - 1] + ' של חנוכה' : 'Chanukah · the ' + en[night - 1] + ' night');

  function go() {
    var b = document.body; if (!b || document.getElementById('chanukah-light')) return;
    function isDark(el) {                     // first painted background at or above el
      for (; el && el.nodeType === 1; el = el.parentElement) {
        var m = getComputedStyle(el).backgroundColor.match(/\d+(\.\d+)?/g);
        if (m && (m.length < 4 || +m[3] > 0.1)) return (0.2126 * m[0] + 0.7152 * m[1] + 0.0722 * m[2]) / 255 < 0.45;
      }
      return false;
    }
    var hd = isDark(document.elementFromPoint(innerWidth / 2, 1) || b);
    var css = document.createElement('style');
    css.textContent =
      '#chanukah-light{position:absolute;top:0;left:0;width:100%;height:0;z-index:2147483000;pointer-events:none}' +
      '#chanukah-light .cl-line{position:absolute;top:0;left:0;right:0;height:1px;' +
        'background:linear-gradient(90deg,transparent,rgba(232,170,80,' + (hd ? .55 : .7) + ') 28%,rgba(255,210,140,.95) 50%,rgba(232,170,80,' + (hd ? .55 : .7) + ') 72%,transparent)}' +
      '#chanukah-light .cl-row{position:absolute;top:-2px;left:50%;transform:translateX(-50%);display:flex;gap:11px;align-items:flex-start;pointer-events:auto;padding:0 4px 4px}' +
      '#chanukah-light i{width:4px;height:4px;border-radius:50%;background:transparent;display:block;margin-top:2px}' +
      '#chanukah-light i.on{background:radial-gradient(circle,#fff6dc 0,#ffc25a 45%,#f08a1c 100%);' +
        'box-shadow:0 0 2px 1px rgba(240,140,30,' + (hd ? .8 : .6) + ');animation:cl-b 4.2s ease-in-out infinite}' +
      '#chanukah-light i.sh{margin:0 5px;width:5px;height:5px;margin-top:0}' +
      '@keyframes cl-b{0%,100%{opacity:1}50%{opacity:.72}}' +
      '@media (prefers-reduced-motion:reduce){#chanukah-light i.on{animation:none}}' +
      '@media print{#chanukah-light{display:none}}';
    var w = document.createElement('div'); w.id = 'chanukah-light';
    var row = '';
    for (var k = 1; k <= 8; k++) {           // slots left to right; the newest candle is on the left,
      if (k === 5) row += '<i class="on sh"></i>'; // the first one on the far right
      var lit = k > 8 - night;
      row += '<i' + (lit ? ' class="on" style="animation-delay:-' + (k * 0.53).toFixed(2) + 's"' : '') + '></i>';
    }
    w.innerHTML = '<div class="cl-line"></div>' +
      '<div class="cl-row" role="img" aria-label="' + label + '" title="' + label + '">' + row + '</div>';
    b.appendChild(css); b.appendChild(w);
  }
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', go); else go();
})();
</script>
<!-- chanukah:end -->
</body></html>"""

if __name__ == "__main__":
    main()
