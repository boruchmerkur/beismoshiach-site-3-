# -*- coding: utf-8 -*-
"""Build "When the Moon Draws Near the Sun", in English and in Hebrew.

His ask, 30 November 2026: the sicha of Shabbos Vayishlach, 16 Kislev 5752
(the moon waning as it draws near the sun, from 19 Kislev to Chanukah),
presented and translated "for the relevant sites to feature on their landings",
then "promote and put it on BM too".

The text is not kept here. It is read from the torah.today article as built
(public/pieces/articles/<ID>.json in the torah.today repo): the English and the
Hebrew, whose verses were cut there from the corpus by word position and never
typed. Nothing is retyped here. The two lines of the print are the images cut
from the page of the Dvar Malchus PDF.

    python tools/build_moon_near_sun.py

Writes articles/<SLUG>.html (shell borrowed from an existing article, as
build_peaceful_warrior.py does), he/articles/<SLUG>.html (shell borrowed from
the Hebrew Peaceful Warrior page), copies the pictures into storage/featured/,
and adds both pages to sitemap.xml once. The landing's slot is the FEATURE entry
in tools/build_weekly.py; the Hebrew landing reads the same entry.
"""
import html, io, json, os, re, shutil, sys

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TT = r"C:\Users\BoruchMerkur\Projects\torah-today\public"
ID = "2026-11-30-when-the-moon-draws-near"
SLUG = "when-the-moon-draws-near"
URL = "https://beismoshiach.org/articles/%s.html" % SLUG
URL_HE = "https://beismoshiach.org/he/articles/%s.html" % SLUG
PUBLISHED = "2026-11-30"          # 20 Kislev 5787
IMG = "storage/featured/moon-near-sun.jpg"
ORIG = ["storage/featured/moon-near-sun-print-157.png",
        "storage/featured/moon-near-sun-print-160.png"]

E = html.escape
HEB = re.compile("[\u0590-\u05FF][\u0590-\u05FF\u05F3\u05F4'\" ]*[\u0590-\u05FF]|[\u0590-\u05FF]")

a = json.load(io.open(os.path.join(TT, "pieces", "articles", ID + ".json"), encoding="utf-8"))
en = [p.strip() for p in a["article"].split("\n\n") if p.strip()]
he = [p.strip() for p in a["articleHe"].split("\n\n") if p.strip()]
if len(en) < 10 or len(he) < 10:
    raise SystemExit("the article has %d/%d paragraphs; refusing a cut text" % (len(en), len(he)))
if "{{" in a["articleHe"]:
    raise SystemExit("the Hebrew still carries a placeholder")
if len(a.get("orig") or []) != len(ORIG):
    raise SystemExit("expected %d lines of the print" % len(ORIG))

# the pictures: the photograph as a jpg (og:image), the print as it was cut
try:
    from PIL import Image
except ImportError:
    raise SystemExit("needs Pillow for the photograph")
src = os.path.join(TT, a["img"].lstrip("/").replace("/", os.sep))
Image.open(src).convert("RGB").save(os.path.join(ROOT, IMG.replace("/", os.sep)), "JPEG", quality=86)
for o, dst in zip(a["orig"], ORIG):
    shutil.copyfile(os.path.join(TT, o["src"].lstrip("/").replace("/", os.sep)),
                    os.path.join(ROOT, dst.replace("/", os.sep)))


def para(t):
    """One English paragraph: escaped, with any Hebrew run marked as Hebrew."""
    out, i = [], 0
    for m in HEB.finditer(t):
        out.append(E(t[i:m.start()], quote=False))
        out.append('<span lang="he" dir="rtl">%s</span>' % E(m.group(0), quote=False))
        i = m.end()
    out.append(E(t[i:], quote=False))
    return "<p>%s</p>" % "".join(out)


CAPST = ('font-family:var(--mono);font-size:.7rem;line-height:1.5;margin-top:.5rem;'
         'color:var(--ink-soft,inherit);opacity:.8')


def photo(cap, credit, side, srcp):
    return ('<figure style="float:%s;width:min(46%%,300px);margin:.3rem %s 1rem %s">'
            '<img src="%s" alt="%s" style="margin:0;width:100%%">'
            '<figcaption style="%s">%s %s</figcaption></figure>'
            % (side, "0" if side == "right" else "1.6rem", "1.6rem" if side == "right" else "0",
               srcp, E(a["imgAlt"]), CAPST, E(cap, quote=False), E(credit, quote=False)))


def prints(head, caps, up):
    figs = "".join(
        '<figure style="margin:1rem 0"><img src="%s%s" alt="%s" loading="lazy" '
        'style="width:420px;max-width:100%%;background:#fff;padding:10px;border:1px solid var(--rule,#ccc)">'
        '<figcaption style="%s">%s</figcaption></figure>'
        % (up, p, E(o.get("alt") or ""), CAPST, E(c, quote=False))
        for p, o, c in zip(ORIG, a["orig"], caps))
    return ('<div style="clear:both;margin-top:2rem;border-top:1px solid var(--rule,#ccc);padding-top:1rem">'
            '<p style="font-family:var(--mono);font-size:.72rem;letter-spacing:.08em;text-transform:uppercase;'
            'opacity:.75">%s</p>%s</div>' % (E(head), figs))


SOURCES = "; ".join(s.strip() for s in a["sources"].split("\n") if s.strip())

# ---- English -------------------------------------------------------------
FIG = photo(a["imgCaption"], a["imgCredit"], "right", "../" + IMG)
BODY = "\n\n".join([para(en[0]), FIG] + [para(p) for p in en[1:]])
BODY += "\n\n" + prints("From the print", [o["cap"] for o in a["orig"]], "../")
BODY += ('\n\n<p style="clear:both;font-size:.86rem;line-height:1.6;opacity:.8;'
         'border-top:1px solid var(--rule,#ccc);padding-top:1rem;margin-top:2rem">'
         '<b>Sources.</b> %s.</p>' % E(SOURCES, quote=False))
BODY += ('\n\n<p><a href="https://torah.today%s">%s →</a></p>'
         % (E(a["link"]["href"]), E(a["link"]["label"])))
BODY += '\n\n<p class="backlinks"><a href="../he/articles/%s.html" lang="he">בעברית</a></p>' % SLUG

TITLE, DEK = a["title"], a["dek"]
shell = io.open(os.path.join(ROOT, "articles", "the-final-push.html"), encoding="utf-8").read()
head = shell[:shell.index("<body")]
head = re.sub(r"<title>.*?</title>", "<title>%s · Beis Moshiach</title>" % E(TITLE), head, flags=re.S)
head = re.sub(r'<link rel="canonical"[^>]*>\s*', "", head)
head = re.sub(r'<meta (?:name|property)="(?:description|og:[a-z_:]+|twitter:[a-z:]+)"[^>]*>\s*', "", head)
head = re.sub(r'<script type="application/ld\+json">.*?</script>\s*', "", head, flags=re.S)
ld = {"@context": "https://schema.org", "@type": "Article", "headline": TITLE,
      "inLanguage": "en", "mainEntityOfPage": URL,
      "publisher": {"@type": "Organization", "name": "Beis Moshiach"},
      "isPartOf": "beismoshiach.org archive",
      "author": {"@type": "Person", "name": "Rabbi Boruch Merkur"},
      "datePublished": PUBLISHED, "description": DEK,
      "image": "https://beismoshiach.org/" + IMG}
head = head.replace("</head>", (
    '<link rel="canonical" href="{u}">\n'
    '<link rel="alternate" hreflang="he" href="{uh}">\n'
    '<meta name="description" content="{d}">\n'
    '<meta property="og:type" content="article">\n'
    '<meta property="og:title" content="{t}">\n'
    '<meta property="og:description" content="{d}">\n'
    '<meta property="og:url" content="{u}">\n'
    '<meta property="og:image" content="https://beismoshiach.org/{i}">\n'
    '<meta property="og:site_name" content="beismoshiach.org">\n'
    '<meta name="twitter:card" content="summary_large_image">\n'
    '<meta name="twitter:title" content="{t}">\n'
    '<meta name="twitter:description" content="{d}">\n'
    '<script type="application/ld+json">{ld}</script>\n</head>').format(
        u=URL, uh=URL_HE, d=E(DEK), t=E(TITLE), i=IMG, ld=json.dumps(ld, ensure_ascii=False)))
if "noindex" in head:
    raise SystemExit("the shell carries a noindex; not publishing over it")

page = head + """<body>
<header class="bm-topbar">
  <div class="bm-inner">
    <a class="bm-wordmark" href="/">beismoshiach<span class="bm-tld">.org</span></a>
    <nav>
      <a href="/topics">Topics</a>
      <a href="/parsha">Parsha</a>
      <a href="/collections">Collections</a><a href="/science/">Convergence</a>
      <a href="/archives">Archives</a>
      <a href="/search">Search</a>
      <a class="langsw" href="/he/">עברית</a>
    </nav>
  </div>
</header>
<main class="wrap"><article class="entry">
  <div class="entry-eyebrow"><span class="au">Rabbi Boruch Merkur</span> · <span>November 30, 2026 · 20 Kislev 5787</span></div>
  <h1 class="entry-title">%s</h1>
  <p class="entry-pull">%s</p>
  <div class="entry-body">%s</div>
</article></main>
</body></html>
""" % (E(TITLE), E(DEK), BODY)
out = os.path.join(ROOT, "articles", SLUG + ".html")
io.open(out, "w", encoding="utf-8", newline="\n").write(page)
print("wrote %s  (%d words)" % (os.path.relpath(out, ROOT), len(re.sub(r"<[^>]+>", " ", BODY).split())))

# ---- Hebrew: the Hebrew Peaceful Warrior page is the shell -----------------
hs = io.open(os.path.join(ROOT, "he", "articles", "the-peaceful-warrior.html"), encoding="utf-8").read()
TH, DH = a["titleHe"], a["dekHe"]
hs = re.sub(r"<title>.*?</title>", "<title>%s — בית משיח</title>" % E(TH), hs, count=1, flags=re.S)
hs = re.sub(r'(<link rel="canonical" href=")[^"]*(">)', r"\g<1>%s\g<2>" % URL_HE, hs, count=1)
hs = re.sub(r'(<meta name="description" content=")[^"]*(">)', lambda m: m.group(1) + E(DH) + m.group(2), hs, count=1)
for k, v in (("og:title", TH), ("og:description", DH), ("og:url", URL_HE),
             ("og:image", "https://beismoshiach.org/" + IMG), ("twitter:title", TH), ("twitter:description", DH)):
    hs = re.sub(r'(<meta (?:name|property)="%s" content=")[^"]*(">)' % re.escape(k),
                lambda m, v=v: m.group(1) + E(v) + m.group(2), hs)
if "the-peaceful-warrior" in hs[:hs.index("<body")] or "הלוחם" in hs[:hs.index("<body")]:
    raise SystemExit("the Hebrew head still names the Peaceful Warrior")
hfig = ('<figure style="max-width:19rem;margin:.3rem 0 1rem"><img src="../../%s" alt="" style="width:100%%">'
        '<figcaption style="%s">%s %s</figcaption></figure>'
        % (IMG, CAPST, E(a["imgCaptionHe"], quote=False), E(a["imgCredit"], quote=False)))
HB = "".join("<p>%s</p>" % E(p, quote=False) for p in he[:1]) + hfig \
     + "".join("<p>%s</p>" % E(p, quote=False) for p in he[1:])
HB += prints("מתוך הדפוס", [o.get("capHe") or o["cap"] for o in a["orig"]], "../../")
HB += ('<p style="clear:both;font-size:.86rem;line-height:1.6;opacity:.8;border-top:1px solid var(--rule,#ccc);'
       'padding-top:1rem;margin-top:2rem"><b>מקורות.</b> <span dir="ltr">%s</span></p>' % E(SOURCES, quote=False))
HB += '<p><b>הרב ברוך מערקור</b></p>'
HB += ('<p><a href="https://torah.today%s">%s ←</a></p>' % (E(a["link"]["href"]), E(a["link"]["labelHe"])))
main = ('<main class="wrap"><article class="entry"><div class="entry-eyebrow">כ׳ כסלו תשפ״ז</div>'
        '<h1 class="he-title">%s</h1><p class="entry-pull">%s</p><div class="he-content">%s</div>'
        '<p class="backlinks"><a href="../../articles/%s.html">English</a> · <a href="../">← לכל הכתבות</a></p>'
        '</article></main>' % (E(TH), E(DH), HB, SLUG))
i, j = hs.index('<main class="wrap">'), hs.index("</main>") + len("</main>")
hs = hs[:i] + main + hs[j:]
# the JSON-LD names the site, not the piece; nothing in it to change
outh = os.path.join(ROOT, "he", "articles", SLUG + ".html")
io.open(outh, "w", encoding="utf-8", newline="").write(hs)
print("wrote %s" % os.path.relpath(outh, ROOT))

# the sitemap: one line each, once, before the closing tag; nothing else in it is touched
sm = os.path.join(ROOT, "sitemap.xml")
raw = io.open(sm, "rb").read()
for u in (URL, URL_HE):
    line = ("<url><loc>%s</loc></url>" % u).encode("utf-8")
    if line in raw:
        print("sitemap: already lists", u)
        continue
    nl = b"\r\n" if b"\r\n" in raw else b"\n"
    i = raw.rfind(b"</urlset>")
    if i < 0:
        raise SystemExit("sitemap.xml has no </urlset>")
    raw = raw[:i] + line + nl + raw[i:]
    print("sitemap: added", u)
io.open(sm, "wb").write(raw)
