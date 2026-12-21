# -*- coding: utf-8 -*-
"""The Hebrew page of "The Tenth of Teves: The Conception of Moshiach".

His ask, 21 December 2026 ("Hebrew page too"). Everything under the heading is
the Rebbe's own words, read letter by letter from the page images of the print
(Sefer HaSichos 5752 vol. 1, pp. 230 and 237), not from the OCR. Words the
print breaks at a line's end are joined; the other notes' numbers are left out.
The lighter type on p. 230 prints a tav with only a small foot: "ביתר שאת
וביתר עוז" was settled against "והפתיחה" in the same type.

    python tools/build_tenth_of_teves_he.py

Writes he/articles/<slug>.html, points the English page's language button at
it, and files it in Hebrew search and under דבר מלכות. Safe to run twice.
"""
import html, io, json, os, re, sys

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools"))
SLUG = "the-tenth-of-teves-the-conception-of-moshiach"
URL = "https://beismoshiach.org/he/articles/%s.html" % SLUG
EN = "https://beismoshiach.org/articles/%s.html" % SLUG
IMG = "storage/art/geula.jpg"
DATE = "2026-12-20"
TITLE = "זמן העיבור דמשיח – בעשרה בטבת"
PULL = "משיחות עשרה בטבת ושבת פרשת ויחי ה׳תשנ״ב"
P230 = "https://torah.today/mikraos/?coll=sichos&v=2&p=234"
P237 = "https://torah.today/mikraos/?coll=sichos&v=2&p=241"
DEPT = "דבר מלכות"

TEXT = [
    ("h", "ספר השיחות ה׳תשנ״ב, ח״א, ע׳ 230", P230),
    ("p", "ד׳ הצומות נקבעו בגלל ד׳ מאורעות הקשורים עם החורבן שאירעו בהמשך זה לזה — ועל סדר "
          "המאורעות: בעשרה בטבת — „סמך מלך בבל . . על ירושלים והביאה במצור״, בשבעה עשר בתמוז — "
          "„הובקעה ירושלים״, בתשעה באב — „חרב הבית בראשונה ובשני׳״, ובשלישי בתשרי — „נהרג גדלי׳ "
          "בן אחיקם ונכבת גחלת ישראל הנשארת כו׳״."),
    ("p", "וכיון שבעשרה בטבת היתה התחלת (כל המשך המאורעות של) החורבן, ובהתחלה יש תוקף גדול יותר "
          "לגבי ההמשך שלאח״ז ולפעמים גם לגבי סוף כל הענין, לכן יש בו חומר גדול יותר משאר הצומות "
          "הקשורים עם המשך וסוף החורבן."),
    ("p", "ומזה מובן גם בנוגע לענין הטוב שבצומות — שעשרה בטבת הוא ההתחלה והפתיחה להענין הטוב "
          "שבכל הצומות (כדלקמן), שלכן, ה״ז ביתר שאת וביתר עוז מבשאר הצומות (כולל גם תשעה באב שבו "
          "נולד משיח צדקנו{36}, התחלת הגאולה), כבכל פתיחת דבר חדש בעניני קדושה."),
    ("h", "הערה 36", None),
    ("p", "ירושלמי ברכות פ״ב ה״ד. ועוד. — ולהעיר, שזמן העיבור הוא (לכל הפחות) ז׳ חדשים לפני הלידה, "
          "ועפ״ז י״ל שזמן העיבור דמשיח הוא בעשרה בטבת, ז׳ חדשים לפני תשעה באב (יום לידת משיח). "
          "וראה לקמן הערה 114."),
    ("h", "שם, ע׳ 237", P237),
    ("p", "זאת ועוד: חודש טבת (כולל ובמיוחד העשירי שבו) הוא „ירח שהגוף נהנה מן הגוף״{114} — שהגוף "
          "כביכול דלמעלה, מהותו ועצמותו ית׳, נהנה (כביכול) מהגוף (דלמטה) דכאו״א מישראל, שקאי "
          "(בעיקר) על המעמד ומצב דלעתיד לבוא, שאז הנשמה ניזונית מן הגוף, ויתירה מזה, הנאת העצמות "
          "כביכול מן הגוף."),
    ("h", "הערה 114", None),
    ("p", "להעיר ש„הגוף נהנה מן הגוף״ הו״ע היחוד שממנו נעשה העיבור והלידה, ושייך במיוחד לעשרה "
          "בטבת, התחלת החורבן — ע״ד כרובין המעורין זב״ז בשעה שנכנסו נכרים להיכל (כיון שחייב אדם "
          "לפקוד את אשתו בשעה שהוא יוצא לדרך (ראה סה״מ מלוקט ח״ב ע׳ רסט. וש״נ)), ולכן ה״ז התחלת "
          "הגאולה, ע״י העיבור והלידה דמשיח (ראה לעיל הערה 36)."),
]


def rd(p):
    return io.open(os.path.join(ROOT, p), encoding="utf-8", newline="").read()


def wr(p, s):
    io.open(os.path.join(ROOT, p), "w", encoding="utf-8", newline="").write(s)


esc = lambda s: html.escape(s, quote=False)
body = ['<figure class="he-fig"><img src="../../%s" alt="" loading="eager"></figure>' % IMG]
for row in TEXT:
    t = re.sub(r"\{(\d+)\}", r"<sup>\1</sup>", esc(row[1]))
    if row[0] == "h":
        if row[2]:
            t = '<a href="%s" target="_blank" rel="noopener">%s</a>' % (esc(row[2]), t)
        t = "<b>%s</b>" % t
    body.append("<p>%s</p>" % t)

tmpl = rd("he/articles/the-peaceful-warrior.html")
head = tmpl[:tmpl.find("<title>")]
tail = tmpl[tmpl.find("<!-- network-block"):]
fonts = re.search(r'<link rel="preconnect".*?</head>', tmpl, re.S).group(0)
icon = re.search(r'<link rel="icon" href="data:[^"]+">', tmpl).group(0)
topbar = re.search(r'<body class="he-body">.*?</header>', tmpl, re.S).group(0).replace(
    'href="../../index.html">English', 'href="../../articles/%s.html">English' % SLUG)
if "noindex" in head + fonts:
    raise SystemExit("the shell carries a noindex")
ALT = ('<link rel="alternate" hreflang="en" href="%s"><link rel="alternate" hreflang="he" href="%s">' % (EN, URL))
desc = "%s: %s" % (PULL, "שזמן העיבור דמשיח הוא בעשרה בטבת, ז׳ חדשים לפני תשעה באב (יום לידת משיח).")
ld = {"@context": "https://schema.org", "@type": "Article", "headline": TITLE, "inLanguage": "he",
      "datePublished": DATE, "author": {"@type": "Person", "name": "הרבי"},
      "publisher": {"@type": "Organization", "name": "Beis Moshiach"},
      "mainEntityOfPage": URL, "image": "https://beismoshiach.org/" + IMG}
page = (head + "<title>%s — בית משיח</title>" % esc(TITLE) + '<link rel="canonical" href="%s">' % URL + ALT + icon
        + '<meta name="description" content="%s">' % html.escape(desc, quote=True)
        + '<meta property="og:type" content="article"><meta property="og:locale" content="he_IL">'
        + '<meta property="og:title" content="%s"><meta property="og:url" content="%s">' % (html.escape(TITLE, quote=True), URL)
        + '<meta property="og:image" content="%s">' % ld["image"]
        + '<script type="application/ld+json">%s</script>' % json.dumps(ld, ensure_ascii=False)
        + fonts.replace("</head>", "<style>.he-fig{margin:0 0 1.2rem}"
                        "@media(min-width:760px){.he-fig{float:left;width:40%;margin:.3rem 1.6rem 1rem 0}}"
                        ".he-fig img{max-width:100%;height:auto;border-radius:3px;display:block}"
                        ".he-content sup{font-size:.65em;line-height:0}</style></head>")
        + topbar
        + '<main class="wrap"><article class="entry"><div class="entry-eyebrow">%s · הרבי · %s</div>' % (DEPT, DATE)
        + '<h1 class="he-title">%s</h1><p class="entry-pull">%s</p>' % (esc(TITLE), esc(PULL))
        + '<div class="he-content">%s</div>' % "".join(body)
        + '<p class="backlinks"><a href="../../articles/%s.html">English</a> · <a href="../">← לכל הכתבות</a></p></article></main>' % SLUG
        + tail)
out = "he/articles/%s.html" % SLUG
wr(out, page)
print("wrote", out, sum(len(r[1]) for r in TEXT), "letters of text")

# the English page: its language button opens this page
p = "articles/%s.html" % SLUG
s = rd(p)
s2 = s.replace('<a class="langsw" href="/he/">', '<a class="langsw" href="/he/articles/%s.html">' % SLUG)
if "hreflang" not in s2:
    s2 = re.sub(r'(<link rel="canonical"[^>]*>)', lambda m: m.group(1) + ALT, s2, count=1)
if s2 != s:
    wr(p, s2)
print("english page:", "linked" if s2 != s else "already linked")

# its department
p = "he/t/דבר-מלכות.html"
s = rd(p)
if SLUG not in s:
    li = ('<li><a class="lt" href="../articles/%s.html">%s</a><span class="lm">%s · הרבי · %s</span><span class="lsum">%s</span></li>'
          % (SLUG, esc(TITLE), DEPT, DATE, esc(PULL)))
    s = s.replace('<ul class="artlist">', '<ul class="artlist">' + li, 1)
    n = int(re.search(r'<p class="intro">(\d+) כתבות', s).group(1))
    s = s.replace('<p class="intro">%d כתבות' % n, '<p class="intro">%d כתבות' % (n + 1), 1)
    wr(p, s)
    t = rd("he/topics.html")
    a = '<span class="dn">%s</span><span class="dc">%d</span>' % (DEPT, n)
    assert t.count(a) == 1
    t = t.replace(a, a.replace(str(n), str(n + 1)))
    t = re.sub(r'(<p class="intro">)(\d+)( כתבות)', lambda m: m.group(1) + str(int(m.group(2)) + 1) + m.group(3), t, count=1)
    wr("he/topics.html", t)
    print("listed under", DEPT, n + 1)
else:
    print("already listed under", DEPT)

from build_he_newsletter import search_fill  # noqa: E402
print("Hebrew search:", search_fill({SLUG: DATE}))
