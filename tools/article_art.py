"""Put a picture made for an article on that article.

His ask, 29 December 2026: "cant we get better pics for our articles?" Most
archive pictures are small scans from the magazine's old site (600px or less),
and after the AP claim of 2 December no news, stock or press photo may go on
the site. So each article gets a Midjourney picture of its own:

    storage/art/articles/<slug>.jpg      the picture (3:2)
    tools/article_art.json               {slug: {"alt": ..., "prompt": ...}}

This script, for every slug in the JSON whose picture exists:
  - puts the picture at the head of the article, above the body, as
    <figure class="entry-fig art-lead">; the article's own pictures stay where
    they are, untouched;
  - points og:image, twitter:image and the JSON-LD "image" at it, so a shared
    link shows it.
build_weekly.py prefers the same file for the landing card by itself.

Run again at any time: it is idempotent (an existing art-lead figure is
rewritten in place, never doubled).

    py tools/article_art.py            # rewrite the working copies
    py tools/article_art.py --stage    # ALSO stage the change against HEAD

--stage exists because articles/*.html in the working tree may carry a
held-back pass that must not ride along: it applies the same change to the
HEAD version of each file and stages that blob alone (git update-index
--cacheinfo), leaving the working copy's other edits unstaged.
"""
import html, json, os, re, subprocess, sys

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SITE = "https://beismoshiach.org/"


def dims(path):
    from PIL import Image
    with Image.open(path) as im:
        return im.size


def apply(t, slug, alt, w, h):
    rel = "storage/art/articles/%s.jpg" % slug
    url = SITE + rel
    t = re.sub(r'(<meta property="og:image" content=")[^"]*(")', lambda m: m.group(1) + url + m.group(2), t)
    t = re.sub(r'(<meta name="twitter:image" content=")[^"]*(")', lambda m: m.group(1) + url + m.group(2), t)
    t = re.sub(r'("image":\s*")[^"]*(")', lambda m: m.group(1) + url + m.group(2), t, count=1)
    fig = ('<figure class="entry-fig art-lead" style="margin:1.2rem 0 1.4rem">'
           '<img src="../%s" alt="%s" width="%d" height="%d" '
           'style="display:block;width:100%%;height:auto;border-radius:3px" fetchpriority="high"></figure>'
           % (rel, html.escape(alt, quote=True), w, h))
    if 'class="entry-fig art-lead"' in t:
        t = re.sub(r'<figure class="entry-fig art-lead".*?</figure>', lambda m: fig, t, count=1, flags=re.S)
    else:
        i = t.find('<div class="entry-body">')
        if i < 0:
            raise SystemExit("no entry-body in %s" % slug)
        t = t[:i] + fig + "\n  " + t[i:]
    # The new picture takes the place of an archive picture that OPENS the
    # body (a paragraph or figure holding nothing but one image), so the page
    # does not show two pictures stacked. Pictures further down stay.
    # A writer's own portrait (category-pics, floated beside the text) is the
    # byline, not an illustration: it stays.
    t = LEAD_IMG.sub(lambda m: m.group(0) if ("category-pics" in m.group(0) or "float" in m.group(0))
                     else m.group(1), t, count=1)
    return t


LEAD_IMG = re.compile(
    r'(<div class="entry-body">)\s*(?:<p>|<figure[^>]*>)\s*(?:<span[^>]*>\s*)*'
    r'<img[^>]*>\s*(?:</span>\s*)*(?:<figcaption>.*?</figcaption>\s*)?(?:</p>|</figure>)', re.S)


def git(*a, inp=None):
    return subprocess.run(["git", *a], cwd=ROOT, input=inp, capture_output=True, check=True).stdout


def main():
    stage = "--stage" in sys.argv
    spec = json.load(open(os.path.join(ROOT, "tools", "article_art.json"), encoding="utf-8"))
    done = 0
    for slug, s in spec.items():
        pic = os.path.join(ROOT, "storage", "art", "articles", slug + ".jpg")
        page = os.path.join(ROOT, "articles", slug + ".html")
        if not os.path.isfile(pic):
            print("  no picture yet:", slug)
            continue
        if not os.path.isfile(page):
            print("  NO ARTICLE:", slug)
            continue
        w, h = dims(pic)
        t = open(page, encoding="utf-8", newline="").read()
        n = apply(t, slug, s["alt"], w, h)
        if n != t:
            open(page, "w", encoding="utf-8", newline="").write(n)
        if stage:
            path = "articles/%s.html" % slug
            head = git("show", "HEAD:" + path).decode("utf-8")
            new = apply(head, slug, s["alt"], w, h).encode("utf-8")
            blob = git("hash-object", "-w", "--no-filters", "--stdin", inp=new).decode().strip()
            git("update-index", "--cacheinfo", "100644,%s,%s" % (blob, path))
            git("add", "storage/art/articles/%s.jpg" % slug)
        done += 1
        print("  set:", slug, "%dx%d" % (w, h))
    print(done, "articles carry their own picture")


if __name__ == "__main__":
    main()
