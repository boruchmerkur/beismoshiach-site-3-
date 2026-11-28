# -*- coding: utf-8 -*-
"""Build "The Peaceful Warrior", his drush for Yud-Tes Kislev 5787.

His ask, 28-29 November 2026: the piece "with a suitable pic on all the relevant
landings for the next 3-4 days", and for the Chabad pages "a nice pic ... of the
Rebbe smiling". The text is his approved English, read from the torah.today repo
(src/shiurim/padah/feature.en.md), where it was written and checked against the
corpus; nothing is retyped here. The two Hebrew words in it are set as Hebrew.

    python tools/build_peaceful_warrior.py

Writes articles/the-peaceful-warrior.html (shell borrowed from an existing
article, as build_many_waters.py does) and adds the page to sitemap.xml once.
The landing's slot is the FEATURE entry in tools/build_weekly.py.
"""
import html, io, json, os, re, sys

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = r"C:\Users\BoruchMerkur\Projects\torah-today\src\shiurim\padah\feature.en.md"
SLUG = "the-peaceful-warrior"
URL = "https://beismoshiach.org/articles/%s.html" % SLUG
PUBLISHED = "2026-11-29"          # 19 Kislev 5787
IMG = "storage/featured/rebbe-smiling.jpg"
CAPTION = ("The Rebbe: “The Geulah of 19 Kislev too belongs to the future "
           "Geulah” (19 Kislev 5719).")

SOURCES = [
    "Mishneh Torah, Kings and Wars 11:4; Tzephaniah 3:9",
    "Zechariah 4:6, with Metzudas David",
    "Tehillim 55:19, with Radak on 55:1",
    "Igros Kodesh of the Alter Rebbe, letters 59, 60 and 164",
    "Jerusalem Talmud, Sotah 1:8",
    "Sefer HaSichos 5751 vol. 1, Shabbos Vayishlach, 14 Kislev §8",
    "Shaarei Teshuva (the Mitteler Rebbe), part 1, Pada b’Shalom ch. 11 (55c–d); Yeshayahu 2:2, 11:7",
    "Toras Menachem 5712, maamar Pada b’Shalom, 19 Kislev",
    "Sefer HaSichos 5752 vol. 1, Shabbos Vayishlach, 16 Kislev §10 and notes 80–81; Shemos Rabbah 15:26; Yeshayahu 30:26",
    "Toras Menachem 5720, maamar Pada b’Shalom, 19 Kislev; Zechariah 13:2",
    "Toras Menachem 5719, 19 Kislev §41",
    "Berachos 8a",
    "Toras Menachem 5724, 19 Kislev §11",
    "Toras Menachem 5731, Shabbos Vayishlach §3; Ovadiah 1:21",
]

E = html.escape
HEB = re.compile("[\u0590-\u05FF][\u0590-\u05FF\u05F3\u05F4'\" ]*[\u0590-\u05FF]|[\u0590-\u05FF]")


def para(t):
    """One paragraph: escaped, with any Hebrew run marked as Hebrew."""
    out, i = [], 0
    for m in HEB.finditer(t):
        out.append(E(t[i:m.start()], quote=False))
        out.append('<span lang="he" dir="rtl">%s</span>' % E(m.group(0), quote=False))
        i = m.end()
    out.append(E(t[i:], quote=False))
    return "<p>%s</p>" % "".join(out)


parts = [p.strip() for p in io.open(SRC, encoding="utf-8").read().strip().split("\n\n")]
if not parts[0].startswith("# ") or not (parts[1].startswith("*") and parts[1].endswith("*")):
    raise SystemExit("the source does not open with a title and a subtitle")
TITLE = parts[0][2:].strip()
DEK = parts[1].strip("*").strip()
body = [p for p in parts[2:] if not p.startswith("[")]
if len(body) < 8:
    raise SystemExit("the source has only %d paragraphs; refusing a cut text" % len(body))
if not os.path.isfile(os.path.join(ROOT, IMG.replace("/", os.sep))):
    raise SystemExit("picture missing: %s" % IMG)

FIG = ('<figure style="float:right;width:min(44%%,250px);margin:.3rem 0 1rem 1.6rem">'
       '<img src="../%s" alt="The Rebbe, smiling" style="margin:0;width:100%%">'
       '<figcaption style="font-family:var(--mono);font-size:.7rem;line-height:1.5;'
       'margin-top:.5rem;color:var(--ink-soft,inherit);opacity:.8">%s</figcaption></figure>'
       % (IMG, E(CAPTION, quote=False)))
BODY = "\n\n".join([para(body[0]), FIG] + [para(p) for p in body[1:]])
BODY += ('\n\n<p style="clear:both;font-size:.86rem;line-height:1.6;opacity:.8;'
         'border-top:1px solid var(--rule,#ccc);padding-top:1rem;margin-top:2rem">'
         '<b>Sources.</b> %s.</p>' % E("; ".join(SOURCES), quote=False))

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
    '<meta name="description" content="{d}">\n'
    '<meta property="og:type" content="article">\n'
    '<meta property="og:title" content="{t}">\n'
    '<meta property="og:description" content="{d}">\n'
    '<meta property="og:url" content="{u}">\n'
    '<meta property="og:image" content="https://beismoshiach.org/{i}">\n'
    '<meta property="og:site_name" content="beismoshiach.org">\n'
    '<meta name="twitter:card" content="summary">\n'
    '<meta name="twitter:title" content="{t}">\n'
    '<meta name="twitter:description" content="{d}">\n'
    '<script type="application/ld+json">{ld}</script>\n</head>').format(
        u=URL, d=E(DEK), t=E(TITLE), i=IMG, ld=json.dumps(ld, ensure_ascii=False)))
if "noindex" in head:
    raise SystemExit("the shell carries a noindex; not publishing over it")

words = len(re.sub(r"<[^>]+>", " ", BODY).split())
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
  <div class="entry-eyebrow"><span class="au">Rabbi Boruch Merkur</span> · <span>November 29, 2026 · 19 Kislev 5787</span></div>
  <h1 class="entry-title">%s</h1>
  <p class="entry-pull">%s</p>
  <div class="entry-body">%s</div>
</article></main>
</body></html>
""" % (E(TITLE), E(DEK), BODY)

out = os.path.join(ROOT, "articles", SLUG + ".html")
io.open(out, "w", encoding="utf-8", newline="\n").write(page)
print("wrote %s  (%d words, %d paragraphs)" % (os.path.relpath(out, ROOT), words, len(body)))

# the sitemap: one line, once, before the closing tag; nothing else in it is touched
sm = os.path.join(ROOT, "sitemap.xml")
raw = io.open(sm, "rb").read()
line = ("<url><loc>%s</loc></url>" % URL).encode("utf-8")
if line in raw:
    print("sitemap: already lists it")
else:
    nl = b"\r\n" if b"\r\n" in raw else b"\n"
    i = raw.rfind(b"</urlset>")
    if i < 0:
        raise SystemExit("sitemap.xml has no </urlset>")
    io.open(sm, "wb").write(raw[:i] + line + nl + raw[i:])
    print("sitemap: added", URL)
