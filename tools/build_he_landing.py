# -*- coding: utf-8 -*-
"""Build the Hebrew front page, he/index.html, from the Hebrew archive.

    python3 tools/build_he_landing.py

Why this exists. The Hebrew side was imported once in July 2026 and its front
page was a bare list: the twelve newest pieces (December 2018) and a list of
departments, with no pictures, although most Hebrew articles carry one. He
asked on 29 November 2026 why the Hebrew site was so weak. This gives it the
English front page's shape: the week's lead with its photograph, then more
pieces for the week, each marked with why it is there (the parsha, or the day
of the Chabad calendar), chosen from the archive by the same week as the
English landing (tools/build_weekly.py: week_for, week_tags).

Nothing in the articles is written to. Headlines and openings are read off
each article's own page as they stand; a long opening is cut at a word with
an ellipsis, and a long headline is clamped on screen, never shortened in the
markup. Run it after tools/build_weekly.py (the scheduled refresh does both).
"""
import datetime, hashlib, html, io, json, os, re, sys, urllib.parse

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools"))
import build_weekly as B  # noqa: E402  (week logic, the landing's own CSS)

HE = os.path.join(ROOT, "he")
ART = os.path.join(HE, "articles")

PARSHA = {
    "Bereishis": "בראשית", "Noach": "נח", "Lech Lecha": "לך לך", "Vayeira": "וירא",
    "Chayei Sarah": "חיי שרה", "Toldos": "תולדות", "Vayeitzei": "ויצא", "Vayishlach": "וישלח",
    "Vayeishev": "וישב", "Mikeitz": "מקץ", "Vayigash": "ויגש", "Vayechi": "ויחי",
    "Shemos": "שמות", "Shmos": "שמות", "Va'eira": "וארא", "Bo": "בא", "Beshalach": "בשלח", "Yisro": "יתרו",
    "Mishpatim": "משפטים", "Terumah": "תרומה", "Tetzaveh": "תצוה", "Ki Sisa": "כי תשא",
    "Vayakhel": "ויקהל", "Pekudei": "פקודי", "Vayikra": "ויקרא", "Tzav": "צו",
    "Shemini": "שמיני", "Tazria": "תזריע", "Metzora": "מצורע", "Acharei Mos": "אחרי מות",
    "Kedoshim": "קדושים", "Emor": "אמור", "Behar": "בהר", "Bechukosai": "בחקותי",
    "Bamidbar": "במדבר", "Nasso": "נשא", "Beha'aloscha": "בהעלותך", "Shelach": "שלח",
    "Korach": "קרח", "Chukas": "חקת", "Balak": "בלק", "Pinchas": "פנחס", "Mattos": "מטות",
    "Masei": "מסעי", "Devarim": "דברים", "Va'eschanan": "ואתחנן", "Eikev": "עקב",
    "Re'eh": "ראה", "Shoftim": "שופטים", "Ki Seitzei": "כי תצא", "Ki Savo": "כי תבוא",
    "Nitzavim": "נצבים", "Vayeilech": "וילך", "Haazinu": "האזינו",
}
# other spellings the magazine used
SPELL = {"תצוה": "תצו?וה", "חקת": "חו?קת", "בחקותי": "בחו?קותי", "פנחס": "פי?נחס", "נשא": "נש?א"}

Q = "[\"״”'׳’]?"          # gershayim / geresh in any of their typings
OCC = {   # tag: (label, pattern)
    "yud-tes-kislev": ("י״ט כסלו", "י" + Q + "ט" + Q + r"\s*(?:ב)?כסלו"),
    "chanukah": ("חנוכה", "חנוכה|חנוכת הבית|נרות חנוכה"),
    # the keys are the English calendar's own tags (30 December 2026)
    "5-teives": ("ה׳ טבת", r"(?<![א-ת])(?:ה[\"״”'׳’]|הי)\s*(?:ב)?טבת"),
    "10-teives": ("עשרה בטבת", "עשרה בטבת"),
    "24-teives": ("כ״ד טבת", "כ" + Q + "ד" + Q + r"\s*(?:ב)?טבת"),
    "yud-shvat": ("יו״ד שבט", "(?:יו" + Q + "ד|י" + Q + r")\s*(?:ב)?שבט"),
    "chof-beis-shvat": ("כ״ב שבט", "כ" + Q + "ב" + Q + r"\s*(?:ב)?שבט"),
    "tu-b-shvat": ("ט״ו בשבט", "ט" + Q + "ו" + Q + r"\s*בשבט"),
    "purim": ("פורים", "פורים"),
    "pesach": ("פסח", r"(?<![א-ת])פסח(?![א-ת])"),
    "beis-nissan": ("ב׳ ניסן", "ב" + Q + r"\s*(?:ב)?ניסן"),
    "yud-alef-nissan": ("י״א ניסן", "י" + Q + "א" + Q + r"\s*(?:ב)?ניסן"),
    "lag-baomer": ("ל״ג בעומר", "ל" + Q + "ג" + Q + r"\s*בעומר"),
    "shavuos": ("שבועות", r"(?:חג )?השבועות|(?<![א-ת])שבועות(?![א-ת])"),
    "gimmel-tammuz": ("ג׳ תמוז", "(?:ג" + Q + r"|גימל)\s*(?:ב)?תמוז"),
    "yud-beis-tammuz": ("י״ב תמוז", "י" + Q + "ב" + Q + r"\s*(?:ב)?תמוז"),
    "menachem-av": ("מנחם אב", "מנחם אב|בין המצרים"),
    "tisha-b-av": ("תשעה באב", "תשעה באב|ט" + Q + r"\s*באב"),
    "elul": ("אלול", "אלול"),
    "rosh-hashanah": ("ראש השנה", "ראש השנה"),
    "shabbos-shuva": ("שבת שובה", "שבת שובה"),
    "yom-kippur": ("יום הכיפורים", "יום (?:ה)?כי?פורים?"),
    "sukkos": ("סוכות", "סוכות|חג הסוכות"),
    "simchas-torah": ("שמחת תורה", "שמחת תורה|הקפות"),
    "tishrei": ("תשרי", "תשרי"),
    "mar-cheshvan": ("מרחשון", "מר?חשון"),
    "20-mar-cheshvan": ("כ׳ מרחשון", "כ" + Q + r"\s*(?:ב)?מר?חשון"),
}

BIDI = re.compile("[‎‏‪-‮⁦-⁩]")


def label(s):
    """A department name for display: the import left text-direction controls
    in some ("התוועדות‭ ‬חסידותית"). Labels only; article text is not touched."""
    return re.sub(r"\s+", " ", BIDI.sub("", s)).strip()


def text(s):
    s = re.sub(r"<(script|style)[^>]*>.*?</\1>", " ", s, flags=re.S | re.I)
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", s))).strip()


def norm(s):
    return re.sub(r"[^א-תA-Za-z0-9]", "", BIDI.sub("", s))


def cut(s, n):
    if len(s) <= n:
        return s
    s = s[:n]
    return s[:s.rfind(" ")].rstrip(" ,;:–—-") + "…"


def picture(body):
    """The article's first photograph that exists on disk. Department art
    (storage/category-pics) is left out, as on the English landing."""
    for src in re.findall(r'<img\b[^>]*\bsrc="([^"]+)"', body):
        if not src.startswith("../../") or "category-pics" in src:
            continue
        rel = html.unescape(src[6:])
        p = os.path.join(ROOT, rel)
        if os.path.isfile(p) and os.path.getsize(p) > 15000:
            wh = B.dims(p)
            if wh and min(wh) >= 300:
                return rel, wh
    return None, None


def read_all():
    out = []
    for f in os.listdir(ART):
        if not f.endswith(".html"):
            continue
        s = io.open(os.path.join(ART, f), encoding="utf-8", newline="").read()
        if re.search(r'<meta name="robots" content="[^"]*noindex', s):
            continue
        h1 = re.search(r'<h1 class="he-title">(.*?)</h1>', s, re.S)
        eb = re.search(r'<div class="entry-eyebrow">(.*?)</div>', s, re.S)
        body = re.search(r'<div class="he-content">(.*?)</article>', s, re.S)
        if not (h1 and eb and body):
            continue
        title = text(h1.group(1))
        parts = [p.strip() for p in text(eb.group(1)).split("·")]
        dept = label(parts[0]) if parts else ""
        issue = next((p for p in parts if p.startswith("#")), "")
        date = next((p for p in parts if re.match(r"\d{4}-\d\d-\d\d$", p)), "")
        paras = [text(p) for p in re.findall(r"<p\b[^>]*>(.*?)</p>", body.group(1), re.S)]
        t0 = norm(title)
        opening = []
        for p in paras:
            n = norm(p)
            if not n or len(n) < 25 or n == t0 or t0.startswith(n) or n.startswith(t0[:60]):
                continue
            opening.append(p)
            if sum(len(x) for x in opening) > 260:
                break
        img, wh = picture(body.group(1))
        out.append({"slug": f[:-5], "t": title, "dept": dept, "issue": issue, "date": date,
                    "open": " ".join(opening), "head": title + " " + " ".join(paras[:3])[:700],
                    "img": img, "wh": wh})
    return out


def matcher(tag, wk):
    if tag == wk.get("ptag"):
        names = [PARSHA.get(x.strip()) for x in re.split(r",|-", wk.get("p") or "")]
        names = [SPELL.get(n, n) for n in names if n]
        if not names:
            return None, None
        lab = "פרשת " + " ".join(PARSHA[x.strip()] for x in re.split(r",|-", wk["p"]) if x.strip() in PARSHA)
        rx = r"(?:פרשת|פרשיות|פ" + Q + r")\s*(?:" + "|".join(names) + r")(?![א-ת])"
        return lab, re.compile(rx)
    if tag in OCC:
        lab, rx = OCC[tag]
        return lab, re.compile(rx)
    return None, None


def headline_ok(a):
    return len(a["t"]) <= 80


# A festival's own words, by the week's tag for it. A piece that opens on one
# does not stand for an ordinary parsha: on 17 December 2026, after Chanukah, the
# lead for Vayigash opened "after the days of Chanukah" and a card opened "in these
# days before Purim" (his word that week: no Chanukah on any landing).
MOED = {"chanukah": "חנוכה", "purim": "(?<![א-ת])[בלהומש]{0,2}פורים", "pesach": "חג הפסח|שביעי של פסח|ליל הסדר",
        "shavuos": "חג השבועות|מתן תורה", "sukkos": "סוכות|שמחת תורה|הושענא רבה"}


# An editorial written for a year when 10 Teves fell on Erev Shabbos, and says so.
NOT_THIS_YEAR = {"291340585465"}


def other_moed(a, tags):
    shown = a["t"] + " " + a["open"][:420]
    return any(re.search(rx, shown) for t, rx in MOED.items() if t not in tags)


def soon(today=None):
    """Days of the calendar the week's tags do not carry, from a week before."""
    from pyluach import dates
    g = dates.GregorianDate.from_pydate(today or datetime.date.today())
    days = [(g + n).to_heb() for n in range(8)]
    return ["10-teives"] if any((d.month, d.day) == (10, 10) for d in days) else []


def choose(arts, wk, tags, skip=(), near=()):
    """near: days still ahead (soon()). They fill cards beside the parsha's and
    never lead, and only with a piece that says the day at its opening."""
    # The week's D'var Malchus stays whatever it opens on; only its opening is left off.
    arts = [dict(a, open="") if a["dept"] == "דבר מלכות" and other_moed(a, tags) and not other_moed(dict(a, open=""), tags) else a
            for a in arts if a["slug"] not in skip]
    arts = [a for a in arts if not other_moed(a, tags)] or arts
    seed = wk.get("w", "")

    def jitter(a):  # the same week picks the same pieces; another year, others
        return hashlib.md5((seed + a["slug"]).encode()).hexdigest()

    pools = []
    for t in tags:
        lab, rx = matcher(t, wk)
        if not rx:
            continue
        pool = [a for a in arts if rx.search(a["head"])]
        pool.sort(key=lambda a: (not rx.search(a["t"]), not a["img"], not headline_ok(a), jitter(a)))
        if pool:
            pools.append((lab, pool))
    ahead = []
    for t in near:
        lab, rx = matcher(t, wk)
        pool = [a for a in arts if rx and rx.search(a["t"] + " " + a["open"][:200])]
        pool.sort(key=lambda a: (not rx.search(a["t"]), not a["img"], not headline_ok(a), jitter(a)))
        if pool:
            ahead.append((lab, pool))
    used, lead, why = set(), None, {}
    for lab, pool in pools:                        # the lead: the first tag's best photographed piece
        lead = next((a for a in pool if a["img"] and headline_ok(a)), None)
        if lead:
            why[lead["slug"]] = lab
            used.add(lead["slug"])
            break
    if not lead and pools:
        # No photographed piece for the week (Vayigash, 13 December 2026: the
        # build stopped here and the Chanukah page stayed up three days past
        # the festival). The week's D'var Malchus leads as type instead, or
        # failing that the first piece with a headline that fits.
        lab, pool = pools[0]
        lead = (next((a for a in pool if a["dept"] == "דבר מלכות" and headline_ok(a)), None)
                or next((a for a in pool if headline_ok(a)), pool[0]))
        why[lead["slug"]] = lab
        used.add(lead["slug"])
    if lead:    # the same piece imported twice ("361838808734", "361838808734-2965")
        base = lead["slug"].split("-")[0]
        used.update(a["slug"] for a in arts if base.isdigit() and a["slug"].split("-")[0] == base)
    pools += ahead
    cards, i = [], 0
    while len(cards) < 6 and any(pools):
        lab, pool = pools[i % len(pools)]
        a = next((x for x in pool if x["slug"] not in used), None)
        if a:
            used.add(a["slug"]); why[a["slug"]] = lab; cards.append(a)
        i += 1
        if i > 6 * len(pools) + 50:
            break
    if len(cards) > 3:                  # whole rows of three: no card alone beside an empty space
        cards = cards[:len(cards) // 3 * 3]
    return lead, cards, why


def esc(s):
    return html.escape(s or "", quote=True)


def src(rel):
    return "../" + urllib.parse.quote(rel)


def meta(a):
    bits = [a["dept"], a["issue"], a["date"][:4]]
    return " · ".join(esc(b) for b in bits if b)


def lead_html(a, why):
    if not a["img"]:
        return ('<a class="lead type" href="articles/%s.html"><div class="lead-txt"><span class="why">%s</span>'
                '<h1>%s</h1>%s<p class="meta">%s</p></div></a>'
                % (esc(a["slug"]), esc(why), esc(a["t"]),
                   '<p class="dek">%s</p>' % esc(cut(a["open"], 420)) if a["open"] else "", meta(a)))
    return ('<a class="lead" href="articles/%s.html"><figure class="lead-shot"><img src="%s" alt="" '
            'loading="eager" fetchpriority="high"></figure><div class="lead-txt"><span class="why">%s</span>'
            '<h1>%s</h1><p class="dek">%s</p><p class="meta">%s</p></div></a>'
            % (esc(a["slug"]), src(a["img"]), esc(why), esc(a["t"]), esc(cut(a["open"], 300)), meta(a)))


def card_html(a, why):
    if a["img"]:
        w, h = a["wh"]
        port = ' class="port"' if h > w else ""
        return ('<a class="card" href="articles/%s.html"><figure><img src="%s"%s alt="" loading="lazy"></figure>'
                '<span class="why">%s</span><h3>%s</h3><p class="blurb">%s</p><p class="meta">%s</p></a>'
                % (esc(a["slug"]), src(a["img"]), port, esc(why), esc(a["t"]), esc(cut(a["open"], 260)), meta(a)))
    return ('<a class="card txt" href="articles/%s.html"><span class="why">%s</span><h3>%s</h3>'
            '<p class="blurb">%s</p><p class="meta">%s</p></a>'
            % (esc(a["slug"]), esc(why), esc(a["t"]), esc(cut(a["open"], 420)), meta(a)))


def feature_html():
    """The editor's slots, when the English landing has them and the piece has
    a Hebrew page of its own. Returns (pieces set first, above the week's
    lead; pieces under the lead; the has-first class; the slugs shown).
    Both are pairs, each picture beside its words; one alone takes the width."""
    f = getattr(B, "FEATURE", None)
    fs = f if isinstance(f, list) else ([f] if f else [])
    today = datetime.date.today().isoformat()
    cells = {True: [], False: []}
    shown = set()
    for f in fs:
        if f.get("until") and f["until"] < today:
            continue
        he = f.get("he") or {}      # a Hebrew piece of its own for the slot: slug, kicker
        if f.get("vort"):           # the quotation itself, in the words of the print; no article page
            cells[bool(f.get("first"))].append(
                '<a class="feature first vort" href="%s" target="_blank" rel="noopener"%s>'
                '<figure><img src="../%s" alt="" loading="eager" fetchpriority="high"></figure><div class="feat-txt">'
                '<span class="why">%s</span><h2>%s</h2><p class="dek">%s</p><p class="meta">%s</p></div></a>'
                % (esc(f["href"]), B.dated(f), esc(f["img"]), esc(he["kicker"]), esc(he["title"]),
                   esc(he["dek"]), esc(he["meta"])))
            continue
        slug = he.get("slug") or f["href"].rsplit("/", 1)[-1][:-5]
        p = os.path.join(ART, slug + ".html")
        if not os.path.isfile(p):
            continue
        s = io.open(p, encoding="utf-8", newline="").read()
        t = text(re.search(r'<h1 class="he-title">(.*?)</h1>', s, re.S).group(1))
        if he.get("title"):         # a headline clipped at import: the article's own heading
            assert he["title"] in text(s), "not in the article: " + he["title"]
            t = he["title"]
        pull = text((re.search(r'<p class="entry-pull">(.*?)</p>', s, re.S) or [None, ""])[1])
        when = text((re.search(r'<div class="entry-eyebrow">(.*?)</div>', s, re.S) or [None, ""])[1])
        first = bool(f.get("first"))
        img = ('<figure><img src="../%s" alt="" %s></figure>'
               % (esc(f["img"]), 'loading="eager" fetchpriority="high"' if first else 'loading="lazy"')) if f.get("img") else ""
        by = "הרב ברוך מרקר" if "Merkur" in (f.get("meta") or "") else ""
        if he.get("kicker"):
            when, by = he["kicker"], when
        u = B.dated(f)
        cells[first].append('<a class="feature%s" href="articles/%s.html"%s>%s<div class="feat-txt">'
                            '<span class="why">%s</span><h2>%s</h2><p class="dek">%s</p><p class="meta">%s</p></div></a>'
                            % (" first" if first else "", esc(slug), u, img, esc(when), esc(t), esc(pull), esc(by)))
        shown.add(slug)
    if not (cells[True] or cells[False]):
        return "", "", "", set()

    def pair(c, below):
        if not c:
            return ""
        return '  <div class="firsts%s%s">%s</div>\n' % (" below" if below else "", "" if len(c) > 1 else " one", "".join(c))
    return (pair(cells[True], False), pair(cells[False], True) + B.FIRSTS_JS,
            " has-first" if cells[True] else "", shown)


TT = "https://torah.today"
TOL = "https://thetreeoflifebooks.com/assets/newsletter/"


def _get(url, timeout=20):
    import urllib.request
    req = urllib.request.Request(url, headers={"User-Agent": "beismoshiach-build"})
    return urllib.request.urlopen(req, timeout=timeout)


def _heb_date(iso):
    from pyluach import dates
    try:
        return dates.HebrewDate.from_pydate(datetime.date.fromisoformat(iso)).hebrew_date_string()
    except Exception:
        return iso


def new_writing(skip=()):
    """Current writing in Hebrew (his word, 30 November 2026: the Hebrew edition
    broke off in 2019, so the archive is resurrected by the week and the
    current content is his own): the Tree of Life newsletter's Hebrew issues
    (manifest pdfHe / subtitleHe) and his torah.today pieces that have a
    Hebrew text (titleHe). Read live at build time; nothing is translated
    here. A piece with a Hebrew page on this site links to it."""
    items = []
    try:
        man = json.load(_get(TOL + "manifest.json"))
        for x in man.get("issues", []):
            if not (x.get("pdfHe") and x.get("subtitleHe")):
                continue
            if B.season_over(" ".join(str(x.get(k) or "") for k in ("holiday", "parshaHe", "subtitleHe", "deckHe"))):
                continue               # its festival is over (his word, 17 December 2026)
            img = TOL + re.sub(r"-he\.pdf$", ".jpg", x["pdfHe"])
            try:
                _get(img).close()
            except Exception:
                img = ""
            ps = PARSHA.get(x.get("parsha") or "", "")
            kick = "עץ החיים · גליון %s" % x["number"] + (" · פרשת " + ps if ps else "")
            page = "tree-of-life-%s-%s" % (x["number"], x.get("slug") or "issue")   # tools/build_he_newsletter.py
            local = os.path.isfile(os.path.join(ART, page + ".html"))
            items.append({"t": x["subtitleHe"], "d": x["date"], "h": ("articles/%s.html" % page) if local else TOL + x["pdfHe"],
                          "img": img, "x": "", "k": kick, "out": not local})
    except Exception as e:
        print("new writing: newsletter manifest not read (%s)" % e)
    try:
        arts = json.load(_get(TT + "/pieces/articles/index.json")).get("articles", [])
        today = datetime.date.today().isoformat()
        for a in arts:
            if not a.get("titleHe") or a.get("date", "") > today or B.season_over(a["titleHe"] + " " + (a.get("dekHe") or "")):
                continue
            if any(i["t"] == a["titleHe"] for i in items):
                continue               # the same piece, already here as the newsletter issue
            slug = re.sub(r"^\d{4}-\d\d-\d\d-", "", a["id"])
            if slug in skip:
                continue
            local = os.path.isfile(os.path.join(ART, slug + ".html"))
            items.append({"t": a["titleHe"], "d": a["date"], "x": a.get("dekHe") or "",
                          "h": ("articles/%s.html" % slug) if local else TT + "/article/?a=" + urllib.parse.quote(a["id"]),
                          "img": (TT + a["img"]) if a.get("img") else "", "k": "torah.today", "out": not local})
    except Exception as e:
        print("new writing: torah.today pieces not read (%s)" % e)
    # This week's pieces from the Beis Moshiach issue (tools/build_raynitz_he.py,
    # his word of 30 December 2026), while their day is still ahead.
    try:
        from build_raynitz_he import ARTICLES as RAYNITZ
        for a in RAYNITZ:
            if a["slug"] in skip or B.season_over(a["kicker"] + " " + a["title"] + " " + a["dek"]):
                continue
            if os.path.isfile(os.path.join(ART, a["slug"] + ".html")):
                items.append({"t": a["title"], "d": a["date"], "x": a["dek"], "h": "articles/%s.html" % a["slug"],
                              "img": "", "k": "בית משיח · גיליון %s" % a["issue"], "out": False})
    except Exception as e:
        print("new writing: Beis Moshiach issue pieces not read (%s)" % e)
    items.sort(key=lambda i: i["d"], reverse=True)
    old = (datetime.date.today() - datetime.timedelta(days=B.NOW_DAYS)).isoformat()
    if not items or items[0]["d"] < old:
        print("new writing: nothing current in Hebrew, the band is off until the next issue")
        return ""
    press = any(x in items[0]["img"] for x in B.NO_PRESS_PICS)   # the newest piece leads, as type, when its picture is a press photo
    for i in items:
        if any(x in i["img"] for x in B.NO_PRESS_PICS):
            i["img"] = ""
    lead = items[0] if press else next((i for i in items if i["img"]), items[0])
    rest = [i for i in items if i is not lead][:3]

    def tgt(i):
        return ' target="_blank" rel="noopener"' if i["out"] else ""
    fig = ('<figure><img src="%s" alt="" loading="lazy"></figure>' % esc(lead["img"])) if lead["img"] else ""
    h = ('  <p class="kick">כתיבה חדשה</p>\n  <section class="now reveal%s" aria-label="כתיבה חדשה">'
         % ("" if rest else " solo")
         + '<a class="now-lead" href="%s"%s>%s<div class="now-txt"><h2>%s</h2>%s<p class="now-when">%s · %s</p></div></a>'
         % (esc(lead["h"]), tgt(lead), fig, esc(lead["t"]),
            ('<p class="now-open">%s</p>' % esc(cut(lead["x"], 260))) if lead["x"] else "",
            esc(_heb_date(lead["d"])), esc(lead["k"])))
    h += ('' if not rest else '<div class="now-rest">') + "".join(
        '<a href="%s"%s><span class="nr-t">%s</span><span class="nr-w">%s · %s</span></a>'
        % (esc(i["h"]), tgt(i), esc(i["t"]), esc(_heb_date(i["d"])), esc(i["k"])) for i in rest) + ("</div>" if rest else "") + "</section>\n"
    print("new writing: %d Hebrew pieces · lead %s" % (len(items), lead["t"]))
    return h


def depts():
    """The department chips, from the archive's own department pages."""
    s = io.open(os.path.join(HE, "topics.html"), encoding="utf-8", newline="").read()
    rows = re.findall(r'<a class="deptcard" href="(t/[^"]+)"><span class="dn">(.*?)</span>'
                      r'<span class="dc">(\d+)</span></a>', s)
    if not rows:
        rows = re.findall(r'<a[^>]*href="(t/[^"]+)"[^>]*>(.*?)</a>', s)
        rows = [(h, t, "") for h, t in rows]
    rows = [(h, label(text(t)), n) for h, t, n in rows]
    rows.sort(key=lambda r: -int(r[2] or 0))
    return "".join('<a href="%s">%s%s</a>' % (esc(h), esc(t), (" <b>%s</b>" % n) if n else "")
                   for h, t, n in rows[:16]), len(rows)


def css():
    src_ = io.open(os.path.join(ROOT, "tools", "build_weekly.py"), encoding="utf-8").read()
    m = re.search(r"<style>\s*/\* Landing .*?</style></head>", src_, re.S)
    return m.group(0)[:-len("</head>")]


RTL = """<style>
  /* Hebrew: the English landing's layout, mirrored, set in Frank Ruhl Libre.
     Hebrew headlines run long, so the lead stays at a reading size. */
  .wk{direction:rtl;font-family:'Frank Ruhl Libre',serif}
  .kick,.why,.meta{font-family:'Frank Ruhl Libre',serif;letter-spacing:0;text-transform:none}
  .kick{font-size:.95rem;font-weight:700}
  .why{font-size:.8rem;font-weight:700}
  .lead-txt .why{font-size:.85rem}
  .meta{font-size:.85rem}
  .lead h1,.card h3,.feature h2{font-family:'Frank Ruhl Libre',serif;letter-spacing:0}
  .lead h1{font-size:clamp(1.6rem,2.8vw,2.4rem);line-height:1.2;font-weight:900;
        display:-webkit-box;-webkit-box-orient:vertical;-webkit-line-clamp:4;line-clamp:4;overflow:hidden}
  .wk.has-first .lead h1{font-size:clamp(1.4rem,2.4vw,2rem)}
  .card h3{font-size:1.2rem;line-height:1.3;font-weight:700;
        display:-webkit-box;-webkit-box-orient:vertical;-webkit-line-clamp:3;line-clamp:3;overflow:hidden}
  .card.txt h3{font-size:1.3rem}
  .dek,.card .blurb{font-size:1.02rem;line-height:1.7}
  .card.txt{border-left:1px solid var(--parchment-edge);border-right:3px solid var(--gold-bright)}
  .card.txt:hover{border-right-color:var(--royal)}
  .head{display:flex;flex-wrap:wrap;align-items:baseline;gap:.4rem 1.2rem;padding:1.1rem 0 0}
  .head h1{font-size:1.3rem;font-weight:900;margin:0;color:var(--ink)}
  .head p{margin:0;font-size:.9rem;color:var(--ink-soft)}
  .head a{color:var(--royal)}
  .wk > .kick:first-of-type{margin-top:1.2rem}
  .top .kick{margin-top:1.4rem}
  .now-lead h2,.nr-t{font-family:'Frank Ruhl Libre',serif;letter-spacing:0}
  .now-lead h2{font-weight:900}
  .nr-t{font-size:1.12rem;font-weight:700}
  .now-when,.nr-w{font-family:'Frank Ruhl Libre',serif;letter-spacing:0;text-transform:none;font-size:.85rem}
  .now-open{font-size:1.02rem;line-height:1.7}
  /* one piece so far: picture beside its words, not half a band left empty */
  .now.solo{grid-template-columns:1fr}
  .now.solo .now-lead{display:grid;grid-template-columns:minmax(0,14rem) minmax(0,1fr);
        gap:clamp(1rem,3vw,2rem);align-items:center}
  .now.solo .now-lead figure{margin:0}
  @media(max-width:560px){.now.solo .now-lead{grid-template-columns:1fr}}
  /* his pieces at the head: a pair, each picture beside its words */
  .firsts{display:grid;grid-template-columns:1fr 1fr;gap:clamp(1rem,2.5vw,2rem);
        padding:1rem 0 1.4rem;border-bottom:1px solid var(--rule)}
  .firsts .feature{grid-template-columns:minmax(7rem,10rem) minmax(0,1fr);gap:1.1rem;align-items:start;
        padding:0;border-bottom:0}
  .firsts .feature h2{font-size:clamp(1.35rem,2.1vw,1.8rem);line-height:1.15;margin:0 0 .5rem}
  .firsts .feature .dek{font-size:1rem;line-height:1.65;margin:0 0 .5rem;
        display:-webkit-box;-webkit-box-orient:vertical;-webkit-line-clamp:5;line-clamp:5;overflow:hidden}
  .firsts .feature .why{margin-bottom:.4rem}
  .firsts.one{grid-template-columns:1fr}
  .firsts.below{margin:0 0 .4rem;padding-top:1.2rem}
  .firsts:not(.one):has(.vort){grid-template-columns:1.45fr 1fr}
  .firsts .feature.vort .dek{display:block;-webkit-line-clamp:none;line-clamp:none;overflow:visible;
        color:var(--ink);font-size:1.16rem;line-height:1.6}
  @media(max-width:900px){.firsts:not(.one):has(.vort){grid-template-columns:1fr}}
  .firsts.one .feature{grid-template-columns:minmax(9rem,13rem) minmax(0,40rem)}
  @media(max-width:900px){.firsts{grid-template-columns:1fr}}
  @media(max-width:560px){.firsts .feature{grid-template-columns:6.5rem minmax(0,1fr)}
    .firsts .feature figure{order:0}}
  .wk.has-first .top .kick{margin-top:1.2rem}
  .wk.has-first .lead{grid-template-columns:.8fr 1.2fr}
  .lead.type,.wk.has-first .lead.type{grid-template-columns:1fr}
  .lead.type .dek{max-width:none}
  .lead{align-items:start}      /* the headline at the top beside a tall photograph, not floated mid-way down */
  .subcall{border-left:1px solid var(--rule);border-right:4px solid var(--royal)}
  .subcall .sc-k{font-family:'Frank Ruhl Libre',serif;letter-spacing:0;text-transform:none;font-size:.9rem;font-weight:700}
  .subcall .sc-t{font-size:1.05rem}
  .pchips{display:flex;flex-wrap:wrap;gap:.5rem;padding-bottom:clamp(2rem,5vw,3rem)}
  .pchips a{border:1px solid var(--parchment-edge);border-radius:999px;padding:.45rem .9rem;color:var(--ink);font-size:.95rem}
  .pchips a:hover{border-color:var(--gold-bright);color:var(--royal);background:var(--parchment-deep)}
  .pchips b{font-weight:400;color:var(--ink-soft);font-size:.8rem}
</style>"""


def submit_strip():
    """The invitation to send a story (he/submit.html), under the lead, on the
    English landing's dates (B.SUBMIT_CALL["until"])."""
    call = dict(B.SUBMIT_CALL, kick="חנוכה · סיפורי קוראים",
                text="ראיתם נס? שלחו לנו את הסיפור, ונפרסם את סיפורי הקוראים במשך חנוכה.",
                btn="ספרו לנו על הנס") if B.SUBMIT_CALL else None
    plain = {"kick": "קוראים", "text": "יש לכם סיפור או כתבה לבית משיח? שלחו אותם לעורכים.", "btn": "שלחו לנו"}
    return B.submit_html(call, plain, href="submit.html")


def main():
    data = json.load(io.open(os.path.join(ROOT, "assets", "weekly.json"), encoding="utf-8"))
    wk = B.week_for(data)
    tags = B.week_tags(wk)
    # While the English lead is pinned to a day (LEAD_PIN, e.g. Chanukah from
    # 1 December 2026: "chanuka before 19 kislev now of course"), that day
    # leads the Hebrew page too.
    if B.lead_pin_active(data) and B.LEAD_PIN["tag"] in tags:
        tags = [B.LEAD_PIN["tag"]] + [t for t in tags if t != B.LEAD_PIN["tag"]]
    near = [t for t in soon() if t not in tags]
    # A single day of the week that is still ahead stands beside the parsha and
    # does not lead before its erev (24 Teves 5787, on a page built on the 20th).
    # The festivals in MOED keep their place: choose() reads them from the tags.
    tomorrow = (datetime.date.today() + datetime.timedelta(days=1)).isoformat()
    ahead = [t for t in tags if t not in MOED and wk.get("on", {}).get(t, "") > tomorrow]
    tags = [t for t in tags if t not in ahead]
    near = ahead + near
    arts = read_all()
    first, below, hasfirst, shown = feature_html()
    lead, cards, why = choose(arts, wk, tags, skip=shown | NOT_THIS_YEAR, near=near)
    if not lead:
        raise SystemExit("no piece at all for this week's tags %s" % tags)
    from pyluach import dates
    hd = dates.HebrewDate.from_pydate(datetime.date.fromisoformat(wk["w"])).hebrew_date_string()
    labs = []
    for t in tags + near:
        lab, _ = matcher(t, wk)
        if lab and lab not in labs:
            labs.append(lab)
    kicker = "השבוע · " + " · ".join(labs) + " · שבת קודש " + hd
    now = new_writing(skip=shown)
    chips, ndepts = depts()
    n = len(arts)
    page = TEMPLATE
    for k, v in {"CSS": css(), "RTL": RTL, "N": "{:,}".format(n), "NDEPTS": str(ndepts),
                 "FIRST": first, "HASFIRST": hasfirst, "KICKER": esc(kicker),
                 "LEAD": lead_html(lead, why[lead["slug"]]),
                 "CARDS": "".join(card_html(a, why[a["slug"]]) for a in cards),
                 "CHIPS": chips, "WEEK": wk["w"], "NOW": now, "BELOW": below,
                 "SUBMIT": submit_strip()}.items():
        page = page.replace("{{%s}}" % k, v)
    old = io.open(os.path.join(HE, "index.html"), encoding="utf-8", newline="").read()
    # keep the network block, credit and install code the site-wide tools stamp in
    pwa = re.search(r"<!-- pwa:start -->.*?<!-- pwa:end -->", old, re.S)
    tail = re.search(r"<!-- network-block.*</html>", old, re.S)
    page = page.replace("{{PWA}}", pwa.group(0) if pwa else "")
    page = page.replace("{{TAIL}}", tail.group(0) if tail else "</body></html>")
    io.open(os.path.join(HE, "index.html"), "w", encoding="utf-8", newline="").write(page)
    print("he/index.html: %s · lead %s (%s) · %d cards · %d photographed · %d articles read"
          % (kicker, lead["slug"], why[lead["slug"]], len(cards), sum(1 for a in cards if a["img"]), n))
    for a in [lead] + cards:
        print("  %-26s %-14s %s" % (a["slug"], why[a["slug"]], a["t"][:70]))


TEMPLATE = """<!DOCTYPE html><html lang="he" dir="rtl"><head>
{{PWA}}
<meta charset="UTF-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>בית משיח · שבועון חב״ד: משיח וגאולה, הרבי, חסידות ופרשת השבוע</title>
<meta name="description" content="הארכיון העברי של שבועון בית משיח: דבר מלכות, הפרשה החסידית, התוועדויות, סיפורי חסידים, משיח וגאולה.">
<link rel="canonical" href="https://beismoshiach.org/he/">
<link rel="alternate" hreflang="he" href="https://beismoshiach.org/he/"><link rel="alternate" hreflang="en" href="https://beismoshiach.org/">
<meta property="og:type" content="website"><meta property="og:site_name" content="beismoshiach.org"><meta property="og:locale" content="he_IL">
<meta property="og:title" content="בית משיח · שבועון חב״ד"><meta property="og:url" content="https://beismoshiach.org/he/">
<link rel="preconnect" href="https://fonts.googleapis.com"><link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=Frank+Ruhl+Libre:wght@400;500;700;900&family=JetBrains+Mono:wght@400;500&display=swap" rel="stylesheet">
<link rel="stylesheet" href="../assets/site.css">
{{CSS}}
{{RTL}}
</head><body class="he-body">
<header class="bm-topbar"><div class="bm-inner"><a class="bm-wordmark" href="../he/">בית משיח<span class="bm-tld"> · עברית</span></a><nav><a href="../he/">ראשי</a><a href="../he/topics.html">מדורים</a><a href="../he/search.html">חיפוש</a><a class="langsw" href="../index.html">English</a></nav></div></header>
<main class="wk{{HASFIRST}}" data-week="{{WEEK}}">
  <div class="head"><h1>בית משיח</h1><p>שבועון חב״ד · {{N}} כתבות מגליונות תשע״ב–תשע״ט · <a href="search.html">חיפוש בארכיון</a> · <a href="topics.html">{{NDEPTS}} מדורים</a></p></div>
{{FIRST}}  <div class="top"><div class="top-a">
  <p class="kick" id="kick">{{KICKER}}</p>
  <div id="lead">{{LEAD}}</div>
  </div></div>
{{SUBMIT}}
{{BELOW}}{{NOW}}  <p class="kick">עוד לשבוע הזה</p>
  <div class="row reveal" id="cards">{{CARDS}}</div>
  <p class="kick">מדורים</p>
  <div class="pchips">{{CHIPS}}</div>
</main>{{TAIL}}"""


if __name__ == "__main__":
    main()
