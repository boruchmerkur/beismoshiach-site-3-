# -*- coding: utf-8 -*-
"""The Tree of Life newsletter's Hebrew issues as pages on the Hebrew site,
and every new Hebrew page filed into Hebrew search.

    python3 tools/build_he_newsletter.py           # write
    python3 tools/build_he_newsletter.py --check   # report only

Why this exists. The Hebrew Beis Moshiach broke off in 2019; he ruled on
30 November 2026 that the Hebrew site's current content is his own writing.
His newsletter now has a Hebrew edition (the manifest's pdfHe/subtitleHe),
which was only a PDF. Each such issue becomes he/articles/tree-of-life-<n>-<parsha>.html,
read from his desk file in Downloads\\data\\pieces (the file whose title is
the issue's Hebrew title; its "## Article" is the text the Hebrew PDF was
built from). Paragraphs go in whole and escaped as they stand: no quote
marks, letters or verses are touched. The "## Sources" line is printed; the
notes marked "לא לדפוס" are not.

Then every Hebrew page under he/articles/ that is not yet in he/search.html
(these pages and the Hebrew pieces other tools add) is filed into it, read
off the page itself, as tools/file_new_article.py does for English.
"""
import base64, datetime, gzip, html, io, json, os, re, sys, urllib.parse, urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PIECES = os.path.join(os.path.expanduser("~"), "Downloads", "data", "pieces")
TOL = "https://thetreeoflifebooks.com/assets/newsletter/"
CHECK = "--check" in sys.argv
BYLINE = "הרב ברוך מרקר"

sys.path.insert(0, os.path.join(ROOT, "tools"))
from build_he_landing import PARSHA, _heb_date, text  # noqa: E402


def get(url):
    return urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "beismoshiach-build"}), timeout=30)


def esc(s):
    return html.escape(s or "", quote=False)


def slug_for(issue):
    return "tree-of-life-%s-%s" % (issue["number"], issue.get("slug") or "issue")


def desk_file(title):
    """His desk file for the issue: first line '# <Hebrew title>' with an
    '## Article' section. The desk copy is preferred over a print copy."""
    found = []
    for f in os.listdir(PIECES):
        if not f.endswith(".md"):
            continue
        p = os.path.join(PIECES, f)
        try:
            s = io.open(p, encoding="utf-8").read()
        except Exception:
            continue
        if s.split("\n", 1)[0].strip() == "# " + title and "\n## Article\n" in s:
            found.append((0 if "desk" in f else 1, p, s))
    return sorted(found)[0][1:] if found else (None, None)


def sec(s, name):
    m = re.search(r"(?ms)^## %s\n(.*?)(?=^## |\Z)" % re.escape(name), s)
    return m.group(1).strip() if m else ""


def english_post(subtitle):
    try:
        posts = json.load(io.open(os.path.join(ROOT, "assets", "moshiach101.json"), encoding="utf-8"))
    except Exception:
        return ""
    for p in posts:
        if p.get("t", "").strip().lower() == (subtitle or "").strip().lower():
            return p.get("h", "")
    return ""


def local_picture(url):
    """The issue's picture, held on our own site (storage/newsletter/)."""
    if not url.startswith("https://thetreeoflifebooks.com/"):
        return ""
    name = os.path.basename(urllib.parse.urlparse(url).path)
    rel = "storage/newsletter/" + name
    p = os.path.join(ROOT, rel)
    if not os.path.isfile(p) and not CHECK:
        os.makedirs(os.path.dirname(p), exist_ok=True)
        data = get(url).read()
        io.open(p, "wb").write(data)
    return rel


def page(issue, s):
    title = issue["subtitleHe"]
    paras = [p.strip() for p in re.split(r"\n\s*\n", sec(s, "Article")) if p.strip()]
    src = re.split(r"\n\s*\n", sec(s, "Sources"))[0].strip()
    src = re.sub(r"^מקורות:\s*", "", src)
    if "לא לדפוס" in src:
        src = ""
    photo = sec(s, "Photo").split("\n")[0].strip()
    cap = sec(s, "Photo credit")
    pic = local_picture(photo) if photo else ""
    ps = PARSHA.get(issue.get("parsha") or "", "")
    eyebrow = "עץ החיים · גליון %s%s · %s" % (issue["number"], " · פרשת " + ps if ps else "", _heb_date(issue["date"]))
    body = []
    if pic:
        body.append('<figure class="he-fig"><img src="../../%s" alt="" loading="eager"><figcaption>%s</figcaption></figure>'
                    % (esc(urllib.parse.quote(pic)), esc(cap)))
    for p in paras:
        body.append('<p class="orn">* &nbsp; * &nbsp; *</p>' if p == "***" else "<p>%s</p>" % esc(p))
    body.append("<p><b>%s</b></p>" % BYLINE)
    if src:
        body.append('<p class="he-sources"><b>מקורות:</b> %s</p>' % esc(src))
    body.append('<p><a href="%s" target="_blank" rel="noopener">הגליון המודפס (PDF) ←</a></p>' % esc(TOL + issue["pdfHe"]))
    eng = english_post(issue.get("subtitle"))
    slug = slug_for(issue)
    url = "https://beismoshiach.org/he/articles/%s.html" % slug
    desc = paras[0] if paras else title
    desc = desc if len(desc) <= 160 else desc[:160].rsplit(" ", 1)[0] + "…"
    ld = {"@context": "https://schema.org", "@type": "Article", "headline": title, "inLanguage": "he",
          "datePublished": issue["date"], "author": {"@type": "Person", "name": BYLINE},
          "publisher": {"@type": "Organization", "name": "Tree of Life Books", "url": "https://thetreeoflifebooks.com"},
          "mainEntityOfPage": url}
    if pic:
        ld["image"] = "https://beismoshiach.org/" + urllib.parse.quote(pic)
    tmpl = io.open(os.path.join(ROOT, "he", "articles", "the-peaceful-warrior.html"), encoding="utf-8", newline="").read()
    head = tmpl[:tmpl.find("<title>")]
    tail = tmpl[tmpl.find("<!-- network-block"):]
    fonts = re.search(r'<link rel="preconnect".*?</head>', tmpl, re.S).group(0)
    icon = re.search(r'<link rel="icon" href="data:[^"]+">', tmpl).group(0)
    return (head + "<title>%s — בית משיח</title>" % esc(title)
            + '<link rel="canonical" href="%s">' % url + icon
            + '<meta name="description" content="%s">' % html.escape(desc, quote=True)
            + '<meta property="og:type" content="article"><meta property="og:locale" content="he_IL">'
            + '<meta property="og:title" content="%s"><meta property="og:url" content="%s">' % (html.escape(title, quote=True), url)
            + (('<meta property="og:image" content="%s">' % ld["image"]) if pic else "")
            + '<script type="application/ld+json">%s</script>' % json.dumps(ld, ensure_ascii=False)
            + fonts.replace("</head>", "<style>.he-fig{margin:0 0 1.4rem}"
                            # the opening sentence beside the photograph, not under it
                            "@media(min-width:760px){.he-fig{float:left;width:44%;margin:.3rem 1.6rem 1rem 0}}"
                            ".he-fig img{max-width:100%;height:auto;border-radius:3px;"
                            "display:block}.he-fig figcaption{font-size:.85rem;color:var(--ink-soft);margin-top:.4rem}"
                            ".he-sources{font-size:.9rem;color:var(--ink-soft);border-top:1px solid var(--rule);padding-top:.8rem}"
                            ".orn{text-align:center;color:var(--gold)}</style></head>")
            + '<body class="he-body"><header class="bm-topbar"><div class="bm-inner"><a class="bm-wordmark" href="../../he/">בית משיח'
            + '<span class="bm-tld"> · עברית</span></a><nav><a href="../../he/">ראשי</a><a href="../../he/topics.html">מדורים</a>'
            + '<a href="../../he/search.html">חיפוש</a><a class="langsw" href="../../index.html">English</a></nav></div></header>'
            + '<main class="wrap"><article class="entry"><div class="entry-eyebrow">%s</div><h1 class="he-title">%s</h1>'
            % (esc(eyebrow), esc(title))
            + '<div class="he-content">%s</div>' % "".join(body)
            + '<p class="backlinks">%s<a href="../">← לכל הכתבות</a></p></article></main>'
            % (('<a href="%s">English</a> · ' % esc(eng)) if eng else "")
            + tail)


# ---- Hebrew search ----------------------------------------------------------
def search_fill(written_dates):
    p = os.path.join(ROOT, "he", "search.html")
    s = io.open(p, encoding="utf-8", newline="").read()
    m = re.search(r'DATA=JSON\.parse\(pako\.inflate\(Uint8Array\.from\(atob\("([A-Za-z0-9+/=]+)"\)', s)
    db = json.loads(gzip.decompress(base64.b64decode(m.group(1))).decode("utf-8"))
    have = {r.get("u") for r in db}
    added = []
    for f in sorted(os.listdir(os.path.join(ROOT, "he", "articles"))):
        u = "articles/" + f
        if not f.endswith(".html") or u in have or re.match(r"^\d", f):
            continue          # the July import is all filed; its names start with digits
        a = io.open(os.path.join(ROOT, "he", "articles", f), encoding="utf-8", newline="").read()
        if re.search(r'<meta name="robots" content="[^"]*noindex', a):
            continue
        t = text(re.search(r'<h1 class="he-title">(.*?)</h1>', a, re.S).group(1))
        pull = text((re.search(r'<p class="entry-pull">(.*?)</p>', a, re.S) or [None, ""])[1])
        b = text(re.search(r'<div class="he-content">(.*?)</article>', a, re.S).group(1))
        d = written_dates.get(f[:-5]) or english_date(f[:-5]) or ""
        db.insert(0, {"t": t, "c": None, "i": [], "g": [], "d": d, "p": pull, "u": u, "b": (pull + " " + b).strip()})
        added.append(f[:-5])
    if added and not CHECK:
        raw = json.dumps(db, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
        b64 = base64.b64encode(gzip.compress(raw, 9, mtime=0)).decode("ascii")
        io.open(p, "w", encoding="utf-8", newline="").write(s[:m.start(1)] + b64 + s[m.end(1):])
    return added, len(db)


def english_date(slug):
    """A Hebrew piece's date from its English page, when it has one."""
    p = os.path.join(ROOT, "articles", slug + ".html")
    if not os.path.isfile(p):
        return ""
    months = "January February March April May June July August September October November December".split()
    m = re.search(r"(%s) (\d{1,2}), (\d{4})" % "|".join(months),
                  text(re.search(r'<div class="entry-eyebrow">(.*?)</div>', io.open(p, encoding="utf-8").read(), re.S).group(1)))
    return "%s-%02d-%02d" % (m.group(3), months.index(m.group(1)) + 1, int(m.group(2))) if m else ""


def main():
    man = json.load(get(TOL + "manifest.json"))
    dates = {}
    for issue in man.get("issues", []):
        if not (issue.get("pdfHe") and issue.get("subtitleHe")):
            continue
        path, s = desk_file(issue["subtitleHe"])
        slug = slug_for(issue)
        if not s:
            print("issue %s: no desk file titled %s in %s" % (issue["number"], issue["subtitleHe"], PIECES))
            continue
        out = page(issue, s)
        dst = os.path.join(ROOT, "he", "articles", slug + ".html")
        old = io.open(dst, encoding="utf-8", newline="").read() if os.path.isfile(dst) else None
        if out != old and not CHECK:
            io.open(dst, "w", encoding="utf-8", newline="").write(out)
        dates[slug] = issue["date"]
        print("issue %s: he/articles/%s.html %s (from %s)" % (issue["number"], slug,
              "unchanged" if out == old else ("would write" if CHECK else "written"), os.path.basename(path)))
    added, n = search_fill(dates)
    print("Hebrew search: %s; %d in the index%s" % (", ".join(added) or "nothing new", n, " (--check)" if CHECK else ""))


if __name__ == "__main__":
    main()
