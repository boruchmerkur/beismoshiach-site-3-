# -*- coding: utf-8 -*-
"""File a new article into the archive: site search, the author's page, its tag
pages and, for a date, its group on the Parsha page.

    python3 tools/file_new_article.py            # every article in NEW
    python3 tools/file_new_article.py --check    # report only, write nothing

Why this exists. The archive's indexes were all written once, when the site was
imported in July 2026: search.html carries the whole search index inside it,
and the author, tag and Parsha pages are fixed lists. A new article written
since (Many Waters, 19 November 2026; The Peaceful Warrior, 29 November) went
into the sitemap and onto the landing, and nowhere else: site search did not
find it, the author's page did not list it, and once the landing moved on
nothing on the site linked to it. He asked on 29 November whether new content
is searchable and in the archives. Run this when a new article is published,
after its own builder.

Everything here is read off the article's own page: the title, the byline, the
date, the standfirst and the body text, byte for byte. Nothing is written to
the article itself. Safe to run twice: an article already filed is updated in
search and left alone in the lists.

The tag pages and the Parsha page are also what tools/build_weekly.py reads,
so a piece filed under a date (yud-tes-kislev) comes round on the landing in
that week in later years.
"""
import base64, gzip, html, io, json, os, re, sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# slug -> (tag pages under articles/tag/, Parsha-page group or None)
NEW = {
    "many-waters":          (["9-kislev", "10-kislev", "mitteler-rebbe"], None),
    "the-peaceful-warrior": (["19-kislev", "mitteler-rebbe", "moshiach-geula"], "yud-tes-kislev"),
    "when-the-moon-draws-near": (["19-kislev", "chanuka", "moshiach-geula"], "yud-tes-kislev"),
    "the-tenth-of-teves-the-conception-of-moshiach": (["10-teives", "vayechi", "moshiach-geula"], "vayechi"),
}

AUTHOR_PAGES = {"Rabbi Boruch Merkur": "authors/rabbi-boruch-merkur.html",
                "The Rebbe": "authors/the-rebbe.html"}

CHECK = "--check" in sys.argv


def rd(p):
    return io.open(os.path.join(ROOT, p), encoding="utf-8", newline="").read()


def wr(p, s):
    if CHECK:
        return
    io.open(os.path.join(ROOT, p), "w", encoding="utf-8", newline="").write(s)


def text(s):
    s = re.sub(r"<(script|style)[^>]*>.*?</\1>", " ", s, flags=re.S | re.I)
    s = re.sub(r"</(p|div|h\d|li|blockquote)>|<br\s*/?>", " ", s, flags=re.I)
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", s))).strip()


MONTHS = "January February March April May June July August September October November December".split()


def read_article(slug):
    a = rd("articles/%s.html" % slug)
    if re.search(r'<meta name="robots" content="[^"]*noindex', a):
        raise SystemExit("%s is noindex: not filing a page Google is told to skip" % slug)
    eb = re.search(r'<div class="entry-eyebrow">(.*?)</div>', a, re.S).group(1)
    au = text(re.search(r'<span class="au">(.*?)</span>', eb, re.S).group(1))
    m = re.search(r"(%s) (\d{1,2}), (\d{4})" % "|".join(MONTHS), text(eb))
    iso = "%s-%02d-%02d" % (m.group(3), MONTHS.index(m.group(1)) + 1, int(m.group(2)))
    title = text(re.search(r'<h1 class="entry-title">(.*?)</h1>', a, re.S).group(1))
    pull = text((re.search(r'<p class="entry-pull">(.*?)</p>', a, re.S) or [None, ""])[1])
    body = text(re.search(r'<div class="entry-body">(.*?)</article>', a, re.S).group(1))
    return {"slug": slug, "t": title, "a": au, "d": iso, "when": "%s %d, %s" % (m.group(1), int(m.group(2)), m.group(3)),
            "dept": (re.search(r'class="dept" href="(category/[^"]+)"', eb) or [None, None])[1],
            "p": pull, "b": (pull + " " + body).strip()}


def li(art, prefix):
    return ('<li><a class="lt" href="%s%s.html">%s</a><span class="lm">%s · %s</span>'
            '<span class="lsum">%s</span></li>'
            % (prefix, art["slug"], html.escape(art["t"], quote=False), html.escape(art["a"], quote=False),
               art["when"], html.escape(art["p"], quote=False)))


def into_list(path, art, prefix, count_re, count_fmt, ul_re=r'<ul class="artlist">'):
    """Put the article at the head of the page's list and raise its count."""
    s = rd(path)
    if ('href="%s%s.html"' % (prefix, art["slug"])) in s:
        return "already listed"
    m = re.search(ul_re, s)
    if not m:
        return "NO LIST FOUND"
    s = s[:m.end()] + li(art, prefix) + s[m.end():]
    c = re.search(count_re, s)
    if c:
        s = s[:c.start(1)] + str(int(c.group(1)) + 1) + s[c.end(1):]
    wr(path, s)
    return "listed" + ("" if c else " (no count to raise)")


def into_parsha(group, art):
    p = "parsha.html"
    s = rd(p)
    m = re.search(r'<h2 class="grp" id="%s">.*?<span class="gc">(\d+)</span></h2>\s*<ul class="artlist">'
                  % re.escape(group), s, re.S)
    if not m:
        return "NO GROUP %s" % group
    if ('href="articles/%s.html"' % art["slug"]) in s:
        return "already listed"
    item = ('<li><a class="lt" href="articles/%s.html">%s</a><span class="lm">%s · %s</span></li>'
            % (art["slug"], html.escape(art["t"], quote=False), html.escape(art["a"], quote=False), art["when"]))
    n = int(m.group(1)) + 1
    s = s[:m.start(1)] + str(n) + s[m.end(1):m.end()] + item + s[m.end():]
    s, k = re.subn(r'(<a class="pchip" href="#%s">[^<]*<b>)\d+(</b>)' % re.escape(group),
                   lambda x: x.group(1) + str(n) + x.group(2), s)
    wr(p, s)
    return "listed (%d)" % n


def search_upsert(arts, tags):
    p = "search.html"
    s = rd(p)
    m = re.search(r'(<script id="payload" type="application/octet-stream">\s*)(H4sI[A-Za-z0-9+/=]+)', s)
    db = json.loads(gzip.decompress(base64.b64decode(m.group(2))).decode("utf-8"))
    have = {r.get("u"): i for i, r in enumerate(db)}
    done = []
    for a in arts:
        row = {"t": a["t"], "a": a["a"], "c": None, "i": [], "g": tags[a["slug"]], "d": a["d"],
               "l": "en", "p": a["p"] or None, "b": a["b"], "u": "articles/%s.html" % a["slug"]}
        u = row["u"]
        if u in have:
            db[have[u]] = row; done.append(a["slug"] + " updated")
        else:
            db.insert(0, row); done.append(a["slug"] + " added")
    raw = json.dumps(db, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    b64 = base64.b64encode(gzip.compress(raw, 9, mtime=0)).decode("ascii")
    wr(p, s[:m.start(2)] + b64 + s[m.end(2):])
    return done, len(db)


def main():
    arts = [read_article(s) for s in NEW]
    done, n = search_upsert(arts, {s: v[0] for s, v in NEW.items()})
    print("search: %s; %d articles in the index" % (", ".join(done), n))
    for a in arts:
        tags, group = NEW[a["slug"]]
        ap = AUTHOR_PAGES.get(a["a"])
        if ap:
            print("%s · author page: %s" % (a["slug"], into_list(ap, a, "../articles/",
                  r'<p class="intro">(\d+) articles by', None)))
        if a["dept"]:           # the department named on the article's own line
            print("%s · %s: %s" % (a["slug"], a["dept"], into_list("articles/" + a["dept"], a, "../",
                  r'<p class="intro">(\d+) articles in', None)))
        for t in tags:
            tp = "articles/tag/%s.html" % t
            if not os.path.isfile(os.path.join(ROOT, tp)):
                print("%s · tag %s: NO SUCH TAG PAGE" % (a["slug"], t)); continue
            print("%s · tag %s: %s" % (a["slug"], t, into_list(tp, a, "../",
                  r'<p class="intro">(\d+) tagged', None)))
        if group:
            print("%s · Parsha page #%s: %s" % (a["slug"], group, into_parsha(group, a)))
    if CHECK:
        print("(--check: nothing written)")


if __name__ == "__main__":
    main()
