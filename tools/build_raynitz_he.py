# -*- coding: utf-8 -*-
"""Hebrew pages from the weekly Beis Moshiach issue PDFs that Avrohom'le
Raynitz sends him (his word, 30 December 2026: "we can use their content on
our heb site too of course"; and "only spend time on the timely material").

    py tools/build_raynitz_he.py            # write the pages in ARTICLES, file them in Hebrew search
    py tools/build_raynitz_he.py --check    # report only

Each entry names the issue PDF, the printed pages, and what the print shows
that the text layer garbles: the subheads (display face) and the standfirst,
read off the page image, and any line the extractor (tools/raynitz_extract.py)
could not put back in order, each one checked against the print and written
here as a (wrong, right) pair. The body is the PDF's own text layer as the
extractor gives it; nothing is reworded, spelled or corrected.

Since 30 December 2026 the extractor reads each line by its letters'
positions on the page, which puts the mixed lines (dashes, quote marks,
numbers) in print order by itself; the (wrong, right) pairs it made
unnecessary were removed. Every line that differs from the raw text layer is
still read against the page image before a piece goes up, the Rebbe's words
(D'var Malchus) above all.
"""
import html, io, json, os, re, sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools"))
from raynitz_extract import extract          # noqa: E402
from build_he_newsletter import search_fill  # noqa: E402

CHECK = "--check" in sys.argv
PDFS = os.path.join(os.path.expanduser("~"), "Downloads", "beismoshiach-raynitz")

ARTICLES = [
    {
        # D'var Malchus, pp. 4-5 continued on 8 (between the letter box and the ad).
        # Every line that differs from the raw text layer (34) read against the
        # page image on 30 December 2026; title off the spread, source off the pull quote.
        "slug": "harambam-rabbeinu-hazaken-vetochna-shel-parshas-shemos",
        "pdf": "1537/1537 ALL LR.pdf", "pages": [4, 5, 8], "clip": {8: (400, 580)},
        "skip": [],
        "issue": 1537, "date": "2026-12-30", "hdate": "כ\"ב טבת ה'תשפ\"ז", "parsha": "שמות",
        "kicker": "דבר מלכות · משיחת ש\"פ שמות תשמ\"ח",
        "title": "הרמב\"ם, רבינו הזקן ותוכנה של פרשת שמות",
        "by": "",
        "dek": "",
        "fix": [],
    },
    {
        "slug": "hagvir-hagaon-vehachozer-r-pinchas-reizes",
        "pdf": "1537/1537 ALL LR.pdf", "pages": list(range(36, 44)), "clip": {43: (0, 575)},
        "skip": ["שניאור זלמן ברגר"],
        "issue": 1537, "date": "2026-12-30", "hdate": "כ\"ב טבת ה'תשפ\"ז", "parsha": "שמות",
        "kicker": "לדמותו של חסיד מדורות ראשונים · לרגל כ\"ד טבת",
        "title": "הגביר, הגאון והחוזר",
        "by": "שניאור זלמן ברגר",
        "dek": "הוא היה מעילויי הדור בליטא, גביר עצום שהשתמש בהונו ובמעמדו כדי להגן על חסידים ולהפיץ מעיינות "
               "החסידות, ו\"החוזר\" המופלא שהתגלגל על הרצפה בעקבות רבו כדי לא להחסיר ולא להוסיף אפילו מילה אחת • "
               "מסע מרתק בעקבות דמותו רבת-ההוד של הגאון החסיד ר' פנחס רייזעס-שיק משקלוב - החל מההיכרות הראשונה "
               "עם ה'מגיד' המסתורי, דרך מהפכת ה'חדרים' בליאזנא וההדפסה הדרמטית של 'הלכות תלמוד תורה', ועד לכבוד "
               "הנדיר שהעניק לו הרבי מלך המשיח בהדפסת \"הנחות הר\"פ\"",
        "heads": {
            "'מהפכת ה'חדרים והברכה לתורה וגדולה": "מהפכת ה'חדרים' והברכה לתורה וגדולה",
            "\"\"לא חסר ולא יתיר אומנותו של ה'חוזר'-": "\"לא חסר ולא יתיר\" - אומנותו של ה'חוזר'",
            "\"!\"אוי רעבע": "\"אוי רעבע!\"",
            "\"עמי במחיצתי אינך צריך לוולדות\"-": "\"עמי במחיצתי - אינך צריך לוולדות\"",
            "\"\"הפעלדמארשאל החסידי נפטר": "\"הפעלדמארשאל החסידי\" נפטר",
        },
        "fix": [],
    },
    {
        "slug": "unexpected-surprise-printing-tanya-vancouver-island",
        "pdf": "1537/1537 ALL LR.pdf", "pages": [50, 51], "clip": {},
        "skip": [],
        "issue": 1537, "date": "2026-12-30", "hdate": "כ\"ב טבת ה'תשפ\"ז", "parsha": "שמות",
        "kicker": "סיפורים מבית חב\"ד · לרגל כ\"ד טבת",
        "title": "הפתעה לא צפויה בעת הדפסת התניא",
        "by": "",
        "dek": "היהודי מרוסיה שציית לדברי הרבי באופן מיידי ושבר במפתיע את ה'צום' • שניאור זלמן חדש התגלה על המפה • "
               "התרגשות שיא מלימוד 'תורה אור' בעת נסיעה בטרמפ • סיפורי שליחות מרגשים הקשורים לבעל ההילולא רבינו "
               "הזקן - מוגש לרגל כ\"ד טבת",
        # each story's own title, before the paragraph that opens it
        "before": [
            ("מספר הרב מאיר קפלן", "ואז מצאנו פתאום את 'שניאור זלמן'..."),
            ("מספר הרב מנחם דב דוברוסקין", "טרמפ שהוביל לשיעור ב'תורה אור'"),
            ("מספר הרב מנחם מענדל בלמו", "עלויות הדפסה בכ\"ד בטבת"),
            ("מספר הרב מנחם מענדל הראל", "כשהתניא נעלם"),
            ("בכינוס השלוחים השנה", "ציות מיידי"),
        ],
        "fix": [],
    },
]


def esc(s):
    return html.escape(s or "", quote=False)


def body_of(a):
    paras = extract(os.path.join(PDFS, a["pdf"]), 0, 0, 10.8 if a.get("body") == 10.8 else 11.0,
                    tuple(a["skip"]), a["clip"], a["pages"])
    out = []
    for k, t in paras:
        for wrong, right in a["fix"]:
            t = t.replace(wrong, right)
        if k == "h":
            t = a.get("heads", {}).get(t, t)
        for start, title in a.get("before", []):
            if k == "p" and t.startswith(start):
                out.append(("h", title))
        out.append((k, t))
    return out


def page(a, paras):
    url = "https://beismoshiach.org/he/articles/%s.html" % a["slug"]
    eyebrow = "%s · בית משיח · גיליון %s · פרשת %s · %s" % (a["kicker"], a["issue"], a["parsha"], a["hdate"])
    lead = a["dek"] or next((t for k, t in paras if k == "p"), "")
    desc = lead if len(lead) <= 160 else lead[:160].rsplit(" ", 1)[0] + "…"
    ld = {"@context": "https://schema.org", "@type": "Article", "headline": a["title"], "inLanguage": "he",
          "datePublished": a["date"], "mainEntityOfPage": url,
          "publisher": {"@type": "Organization", "name": "Beis Moshiach", "url": "https://beismoshiach.org"}}
    if a["by"]:
        ld["author"] = {"@type": "Person", "name": a["by"]}
    body = ['<p class="entry-pull">%s</p>' % esc(a["dek"])] if a["dek"] else []
    if a["by"]:
        body.append('<p class="he-by"><b>%s</b></p>' % esc(a["by"]))
    for k, t in paras:
        body.append(("<h2>%s</h2>" if k == "h" else "<p>%s</p>") % esc(t))
    tmpl = io.open(os.path.join(ROOT, "he", "articles", "the-peaceful-warrior.html"), encoding="utf-8", newline="").read()
    head = tmpl[:tmpl.find("<title>")]
    tail = tmpl[tmpl.find("<!-- network-block"):]
    fonts = re.search(r'<link rel="preconnect".*?</head>', tmpl, re.S).group(0)
    icon = re.search(r'<link rel="icon" href="data:[^"]+">', tmpl).group(0)
    return (head + "<title>%s — בית משיח</title>" % esc(a["title"])
            + '<link rel="canonical" href="%s">' % url + icon
            + '<meta name="description" content="%s">' % html.escape(desc, quote=True)
            + '<meta property="og:type" content="article"><meta property="og:locale" content="he_IL">'
            + '<meta property="og:title" content="%s"><meta property="og:url" content="%s">'
            % (html.escape(a["title"], quote=True), url)
            + '<script type="application/ld+json">%s</script>' % json.dumps(ld, ensure_ascii=False)
            + fonts.replace("</head>", "<style>.he-content h2{font-size:1.2rem;margin:1.6rem 0 .5rem;color:var(--gold-deep,#8a6a1f)}"
                            ".entry-pull{font-size:1.08rem;line-height:1.6}.he-by{margin:.2rem 0 1.2rem}</style></head>")
            + '<body class="he-body"><header class="bm-topbar"><div class="bm-inner"><a class="bm-wordmark" href="../../he/">בית משיח'
            + '<span class="bm-tld"> · עברית</span></a><nav><a href="../../he/">ראשי</a><a href="../../he/topics.html">מדורים</a>'
            + '<a href="../../he/search.html">חיפוש</a><a class="langsw" href="../../index.html">English</a></nav></div></header>'
            + '<main class="wrap"><article class="entry"><div class="entry-eyebrow">%s</div><h1 class="he-title">%s</h1>'
            % (esc(eyebrow), esc(a["title"]))
            + '<div class="he-content">%s</div>' % "".join(body)
            + '<p class="backlinks"><a href="../">← לכל הכתבות</a></p></article></main>'
            + tail)


def main():
    dates = {}
    for a in ARTICLES:
        paras = body_of(a)
        out = page(a, paras)
        dst = os.path.join(ROOT, "he", "articles", a["slug"] + ".html")
        old = io.open(dst, encoding="utf-8", newline="").read() if os.path.isfile(dst) else None
        if out != old and not CHECK:
            io.open(dst, "w", encoding="utf-8", newline="").write(out)
        dates[a["slug"]] = a["date"]
        print("he/articles/%s.html: %d paragraphs, %s" % (a["slug"], len(paras),
              "unchanged" if out == old else ("would write" if CHECK else "written")))
    added, n = search_fill(dates)
    print("Hebrew search: %s; %d in the index%s" % (", ".join(added) or "nothing new", n, " (--check)" if CHECK else ""))


if __name__ == "__main__":
    main()
