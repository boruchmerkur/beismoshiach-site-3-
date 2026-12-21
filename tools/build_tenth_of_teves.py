# -*- coding: utf-8 -*-
"""Build "The Tenth of Teves: The Conception of Moshiach", the archive page of
the vort that led both landings on 10 Teves 5787.

His ask, 20 December 2026: a short page with the Hebrew, the English and note
114; 21 December: "it needs to be archived and indexed of course".

The Hebrew is notes 36 and 114 letter for letter from the page images of the
print (Sefer HaSichos 5752 vol. 1, pp. 230 and 237), not from the OCR, which
drops brackets and misreads letters. Don't re-take it from there. The heading
and note 36's English are the wording he passed on 20 December.

    python tools/build_tenth_of_teves.py

Then: tools/file_new_article.py (search, author, tags, Parsha page). The
sitemap line is staged against the committed file, never `git add sitemap.xml`.
"""
import html, io, json, os, re, subprocess, sys

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SLUG = "the-tenth-of-teves-the-conception-of-moshiach"
URL = "https://beismoshiach.org/articles/%s.html" % SLUG
PUBLISHED = "2026-12-20"
IMG = "storage/art/geula.jpg"
TITLE = "The Tenth of Teves: The Conception of Moshiach"
DEK = ("The siege of Yerushalayim began on the Tenth of Teves. In two notes to his "
       "address of 5752, the Rebbe finds in that same day the beginning of the Redemption.")
P230 = "https://torah.today/mikraos/?coll=sichos&amp;v=2&amp;p=234"
P237 = "https://torah.today/mikraos/?coll=sichos&amp;v=2&amp;p=241"

HE36 = ("ירושלמי ברכות פ״ב ה״ד. ועוד. — ולהעיר, שזמן העיבור הוא (לכל הפחות) ז׳ חדשים לפני "
        "הלידה, ועפ״ז י״ל שזמן העיבור דמשיח הוא בעשרה בטבת, ז׳ חדשים לפני תשעה באב "
        "(יום לידת משיח). וראה לקמן הערה 114.")
HE114 = ("להעיר ש„הגוף נהנה מן הגוף״ הו״ע היחוד שממנו נעשה העיבור והלידה, ושייך במיוחד "
         "לעשרה בטבת, התחלת החורבן — ע״ד כרובין המעורין זב״ז בשעה שנכנסו נכרים להיכל "
         "(כיון שחייב אדם לפקוד את אשתו בשעה שהוא יוצא לדרך (ראה סה״מ מלוקט ח״ב ע׳ רסט. "
         "וש״נ)), ולכן ה״ז התחלת הגאולה, ע״י העיבור והלידה דמשיח (ראה לעיל הערה 36).")

BODY = """<figure style="float:right;width:min(44%,300px);margin:.3rem 0 1rem 1.6rem"><img src="../{img}" alt="Sunrise over the stone of the hills" style="margin:0;width:100%"></figure>
<p>On the Tenth of Teves the king of Babylon laid siege to Yerushalayim. It was the first of the events that ended in the Destruction, and all four fasts are fixed by those events. In his address of Asara B’Teves and Shabbos Vayechi 5752, the Rebbe says that the first of the fasts is also the first in their good:</p>
<blockquote><p>“The Tenth of Teves is the beginning and the opening of the good in all of the fasts, and it is therefore greater and stronger than the other fasts (including Tisha B’Av, on which Moshiach Tzidkeinu was born, the beginning of the Redemption), as with the opening of every new thing in matters of holiness.”</p></blockquote>
<p><strong>SEVEN MONTHS BEFORE TISHA B’AV</strong></p>
<p>That Moshiach was born on the day the Beis HaMikdash was destroyed is told in the Jerusalem Talmud (Berachos 2:4). The Rebbe’s note on those words, note 36, counts back from the birth:</p>
<blockquote><p>“The time of conception is (at the very least) seven months before the birth. Accordingly, it may be said that the time of Moshiach’s conception is on the Tenth of Teves, seven months before Tisha B’Av (the day of Moshiach’s birth).”</p></blockquote>
<p><strong>THE KERUVIM</strong></p>
<p>Later in the address the Rebbe turns to the month itself. The Gemara (Megilla 13a) calls Teves “a month in which the body derives benefit from the body.” The Rebbe explains this of the Creator and His people: the “body,” so to speak, Above, His very Essence and Being, derives benefit from the body of every single Jew below. Note 114 ties this to the note before it:</p>
<blockquote><p>“It should be noted that ‘the body derives benefit from the body’ is the union from which conception and birth come about, and it belongs especially to the Tenth of Teves, the beginning of the Destruction. This is similar to the Keruvim, which were intertwined with one another at the time that foreigners entered the Heichal (since a man is obligated to be with his wife at the time that he sets out on a journey). Therefore this is the beginning of the Redemption, through the conception and birth of Moshiach.”</p></blockquote>
<p>The Keruvim are the two golden figures over the Aron, the Holy Ark. The Gemara (Yoma 54a–b) says that the embrace of the Keruvim was shown to those who came up for the festivals, as the sign of how dear they are to G-d, and that when the nations broke into the Heichal they found the two figures embracing.</p>
<p>From the same address: <a href="iron-in-yerushalayim-1.html">Iron in Yerushalayim</a>.</p>
<div lang="he" dir="rtl" style="clear:both;border-top:1px solid var(--rule,#ccc);margin-top:2rem;padding-top:1.2rem;text-align:right;font-family:'Frank Ruhl Libre','David Libre',David,serif;font-size:1.12rem;line-height:1.75">
<p><strong>ספר השיחות ה׳תשנ״ב, ח״א, ע׳ 230, הערה 36</strong></p>
<p>{he36}</p>
<p><strong>שם, ע׳ 237, הערה 114</strong></p>
<p>{he114}</p>
</div>
<p style="font-size:.86rem;line-height:1.6;opacity:.8;border-top:1px solid var(--rule,#ccc);padding-top:1rem;margin-top:2rem"><b>Sources.</b> Sefer HaSichos 5752, vol. 1, Asara B’Teves and Shabbos Parshas Vayechi: <a href="{p230}" target="_blank" rel="noopener">p. 230 and note 36</a>; <a href="{p237}" target="_blank" rel="noopener">p. 237 and note 114</a>, which refers to Sefer HaMaamarim Melukat, vol. 2, p. 269.</p>""".format(
    img=IMG, he36=html.escape(HE36, quote=False), he114=html.escape(HE114, quote=False), p230=P230, p237=P237)

E = html.escape
shell = io.open(os.path.join(ROOT, "articles", "the-peaceful-warrior.html"), encoding="utf-8").read()
head = shell[:shell.index("<body")]
head = re.sub(r"<title>.*?</title>", "<title>%s · Beis Moshiach</title>" % E(TITLE), head, flags=re.S)
head = re.sub(r'<link rel="canonical"[^>]*>\s*', "", head)
head = re.sub(r'<meta (?:name|property)="(?:description|og:[a-z_:]+|twitter:[a-z:]+|article:[a-z_:]+)"[^>]*>\s*', "", head)
head = re.sub(r'<script type="application/ld\+json">.*?</script>\s*', "", head, flags=re.S)
if "noindex" in head:
    raise SystemExit("the shell carries a noindex; not publishing over it")
ld = {"@context": "https://schema.org", "@type": "Article", "headline": TITLE, "inLanguage": "en",
      "mainEntityOfPage": URL, "publisher": {"@type": "Organization", "name": "Beis Moshiach"},
      "isPartOf": "beismoshiach.org archive", "author": {"@type": "Person", "name": "The Rebbe"},
      "datePublished": PUBLISHED, "image": "https://beismoshiach.org/" + IMG, "description": DEK}
meta = ('<link rel="canonical" href="{u}">\n<meta name="description" content="{d}">\n'
        '<meta property="og:type" content="article">\n<meta property="og:title" content="{t}">\n'
        '<meta property="og:description" content="{d}">\n<meta property="og:url" content="{u}">\n'
        '<meta property="og:image" content="https://beismoshiach.org/{i}">\n'
        '<meta name="twitter:card" content="summary_large_image">\n<meta name="twitter:title" content="{t}">\n'
        '<meta name="twitter:description" content="{d}">\n'
        '<script type="application/ld+json">{ld}</script>\n</head>').format(
            u=URL, d=E(DEK), t=E(TITLE), i=IMG, ld=json.dumps(ld, ensure_ascii=False))
assert head.count("</head>") == 1
head = head.replace("</head>", meta)

# the foot of an archive page (comments, colophon, related sites), as committed
foot = subprocess.run(["git", "show", "HEAD:articles/iron-in-yerushalayim-1.html"], cwd=ROOT,
                      capture_output=True, check=True).stdout.decode("utf-8")
cite = ('  <div class="citebox"><span class="cl">Cite this article</span>\n    <code id="cite">The Rebbe. &quot;%s.&quot; '
        'Beis Moshiach (December 20, 2026). </code><button onclick="navigator.clipboard.writeText(document.getElementById('
        "'cite').textContent.trim());this.textContent='Copied'\">Copy</button></div>\n" % E(TITLE))
tail = cite + "</article></main>\n" + foot[foot.index('<section id="comments"'):]
top = shell[shell.index("<body"):shell.index('<main class="wrap">')]
page = (head + top + '<main class="wrap"><article class="entry">\n'
        '  <div class="entry-eyebrow"><span class="au">The Rebbe</span> · '
        '<a class="dept" href="category/d-var-malchus.html">D’var Malchus</a> · <span>December 20, 2026 · 10 Teves 5787</span></div>\n'
        '  <h1 class="entry-title">%s</h1>\n  <p class="entry-pull">%s</p>\n  <div class="entry-body">%s</div>\n'
        '  <div class="tagrow"><a href="tag/10-teives.html">10-teives</a> <a href="tag/vayechi.html">VaYechi</a> '
        '<a href="tag/moshiach-geula.html">moshiach-geula</a></div>\n'
        % (E(TITLE), E(DEK), BODY) + tail)
out = os.path.join(ROOT, "articles", SLUG + ".html")
io.open(out, "w", encoding="utf-8", newline="\n").write(page)
print("wrote", os.path.relpath(out, ROOT), len(re.sub(r"<[^>]+>", " ", BODY).split()), "words")
