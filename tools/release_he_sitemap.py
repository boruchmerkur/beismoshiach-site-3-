# -*- coding: utf-8 -*-
"""Put the Hebrew pages into the sitemap, a batch at a time.

    python3 tools/release_he_sitemap.py --check          # what the next batch would be
    python3 tools/release_he_sitemap.py --batch 400      # stage the next 400 into the committed sitemap

Why this exists. Not one Hebrew page was in the published sitemap (he asked
on 30 November 2026 to put them in, in batches). Google dropped ~95% of
another site after thousands of pages went in at once, so they go a few
hundred per release, with the predeploy gate run on each.

What goes in: a page committed under he/ that is indexable (no noindex),
whose canonical is its own address, and that carries at least MIN_CHARS of
its own text. Shorter pages stay out (they stay readable, just not offered
to Google). Order: his own Hebrew pages and the Hebrew front page first,
then the archive newest first.

How. The working sitemap.xml holds the held-back SEO pass, so it is never
`git add`ed. The batch is written into a copy of the COMMITTED sitemap
(git show HEAD:sitemap.xml) and staged with hash-object + update-index;
any URL the working copy lacks is appended there too. Commit after, then
gate and push as usual.
"""
import html, io, os, re, subprocess, sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SITE = "https://beismoshiach.org/"
MIN_CHARS = 1500
CHECK = "--check" in sys.argv
N = int(sys.argv[sys.argv.index("--batch") + 1]) if "--batch" in sys.argv else 400


def git(*a, inp=None):
    return subprocess.run(["git", "-C", ROOT] + list(a), input=inp, capture_output=True, check=True).stdout


def blobs(paths):
    """Many committed files in one pass (git cat-file --batch)."""
    out = git("cat-file", "--batch", inp=("\n".join("HEAD:" + p for p in paths) + "\n").encode("utf-8"))
    res, i = {}, 0
    for p in paths:
        nl = out.index(b"\n", i)
        size = int(out[i:nl].split()[2])
        res[p] = out[nl + 1:nl + 1 + size].decode("utf-8", "replace")
        i = nl + 1 + size + 1
    return res


def visible(s):
    m = re.search(r'<div class="he-content">(.*?)</article>', s, re.S) or re.search(r"<main.*?</main>", s, re.S)
    t = m.group(0) if m else s
    t = re.sub(r"<(script|style)[^>]*>.*?</\1>", " ", t, flags=re.S)
    t = re.sub(r"<p hidden[^>]*>.*?</p>", " ", t, flags=re.S)
    return len(re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", t))).strip())


def main():
    sm = git("show", "HEAD:sitemap.xml").decode("utf-8")
    have = set(re.findall(r"<loc>([^<]+)</loc>", sm))
    paths = [p for p in git("ls-files", "-z", "he").decode("utf-8").split("\0")
             if p.endswith(".html") and (p.startswith("he/articles/") or p == "he/index.html")]
    pages = blobs(paths)
    cands, short, other = [], 0, 0
    for p, s in pages.items():
        url = SITE + ("he/" if p == "he/index.html" else p)
        if url in have:
            continue
        if re.search(r'<meta name="robots" content="[^"]*noindex', s):
            other += 1; continue
        c = re.search(r'<link rel="canonical" href="([^"]+)"', s)
        if c and c.group(1) != url:        # no canonical tag = its own address
            other += 1; continue
        if p != "he/index.html" and visible(s) < MIN_CHARS:
            short += 1; continue
        eb = (re.search(r'<div class="entry-eyebrow">(.*?)</div>', s, re.S) or [None, ""])[1]
        d = re.search(r"(\d{4}-\d\d-\d\d)", eb)
        own = p == "he/index.html" or not d     # the July import dates its pieces 2012-…; his own carry a Hebrew date
        cands.append((0 if own else 1, "" if own else "~" + (d.group(1) if d else "0000"), url))
    # own pages first; then newest first ("~" + date sorts after "" and we reverse the date)
    cands.sort(key=lambda c: (c[0], "".join(chr(255 - ord(ch)) for ch in c[1])))
    batch = [c[2] for c in cands[:N]]
    print("Hebrew pages in the published sitemap: %d · waiting: %d · left out as short (<%d chars): %d · "
          "noindex or canonical elsewhere: %d" % (sum(1 for u in have if "/he/" in u), len(cands), MIN_CHARS, short, other))
    print("this batch: %d (first %s, last %s)" % (len(batch), batch[0] if batch else "-", batch[-1] if batch else "-"))
    if CHECK or not batch:
        return
    eol = "\r\n" if "\r\n" in sm else "\n"
    add = "".join("<url><loc>%s</loc></url>%s" % (u, eol) for u in batch)
    new = sm.replace("</urlset>", add + "</urlset>", 1)
    sha = git("hash-object", "-w", "--no-filters", "--stdin", inp=new.encode("utf-8")).decode().strip()
    git("update-index", "--cacheinfo", "100644,%s,sitemap.xml" % sha)
    wp = os.path.join(ROOT, "sitemap.xml")
    w = io.open(wp, encoding="utf-8", newline="").read()
    missing = [u for u in batch if "<loc>%s</loc>" % u not in w]
    if missing:
        weol = "\r\n" if "\r\n" in w else "\n"
        w = w.replace("</urlset>", "".join("  <url><loc>%s</loc></url>%s" % (u, weol) for u in missing) + "</urlset>", 1)
        io.open(wp, "w", encoding="utf-8", newline="").write(w)
    print("staged sitemap.xml: %d -> %d URLs; working copy gained %d" % (len(have), len(have) + len(batch), len(missing)))


if __name__ == "__main__":
    main()
