# -*- coding: utf-8 -*-
"""Write submit.html and he/submit.html: readers send a story or an article.

His ask, 4 December 2026: "a submit article thing (maybe feature of miracle
stories in honor of chanuka) where people can submit stuff and we edit (should
warn that we do light edits) and they have to check whether they want to submit
for the print version too". The Hebrew page followed on 5 December.

Both forms post to /api/submit (netlify/functions/submit.js, Netlify Blobs) with
lang=en|he. He reads what comes in at /admin-submissions.html with the
comment-moderation key. CALL is the season's invitation in each language; after
Chanukah set SEASON = False and rebuild (the landing refresh does this).

    python tools/build_submit_page.py
"""
import html, io, os, re

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
E = html.escape
SEASON = False      # the Chanukah call (off from 13 December 2026); False = the general invitation

T = {
    "en": {
        "url": "https://beismoshiach.org/submit.html", "out": "submit.html",
        "shell": "articles/the-final-push.html",
        "call": {"kick": "Chanukah 5787 · Readers’ stories", "title": "Tell Us Your Miracle",
                 "lede": ("A recovery the doctors did not expect, a rescue, a bracha from the Rebbe that came true, "
                          "help that arrived at the last moment. Send us the miracle you saw or lived through, and "
                          "over Chanukah we will publish readers’ stories on beismoshiach.org."),
                 "kind": "chanukah-miracle"},
        "plain": {"kick": "Readers", "title": "Send Us Your Story",
                  "lede": ("A story you lived through, a miracle you saw, an article for Beis Moshiach. Send it to "
                           "the editors here."),
                  "kind": "article"},
        "desc": "Send Beis Moshiach a miracle story or an article.",
        "note": ("<b>Light edits.</b> Our editors make light edits for clarity, length and style before anything is "
                 "published, and we email you before your piece appears."),
        "legend": "What are you sending?", "k1": "A miracle story", "k2": "Another article",
        "name": "Your name", "email": "Email", "opt": "(optional)", "phone": "Phone", "place": "City and country",
        "title": "Title", "body": "Your story",
        "ph": "What happened, where, and when. Names, places and dates help.",
        "photo": "A photo", "photo_opt": "(optional: JPEG, PNG or WebP)",
        "photo_ok": "I took this photo myself or have permission to share it.",
        "print": ("<b>Also send it to the Beis Moshiach print magazine.</b> The magazine’s editors decide what "
                  "appears in print."),
        "anon": "Publish it without my name.",
        "edits": "I understand the editors may make light edits, and I agree to its publication on beismoshiach.org.",
        "send": "Send", "sending": "Sending…",
        "done_h": "Thank you.", "done_p": "Your piece has reached the editors. We will email you before it is published.",
        "e_name": "Please give your name.", "e_email": "Please give an email address we can reach you at.",
        "e_body": "Please tell us the story.", "e_photo": "Please confirm you may share the photo.",
        "e_edits": "Please tick the box about light edits.",
        "e_net": "It did not go through. Please check your connection and try again.",
        "e_srv": None,      # English shows the server's own message
    },
    "he": {
        "url": "https://beismoshiach.org/he/submit.html", "out": "he/submit.html",
        "shell": "he/topics.html",
        "call": {"kick": "חנוכה תשפ״ז · סיפורי קוראים", "title": "ספרו לנו על הנס שלכם",
                 "lede": ("החלמה שהרופאים לא ציפו לה, הצלה, ברכה מהרבי שהתקיימה, עזרה שהגיעה ברגע האחרון. "
                          "שלחו לנו את הנס שראיתם או שעברתם, ובמשך חנוכה נפרסם את סיפורי הקוראים באתר בית משיח."),
                 "kind": "chanukah-miracle"},
        "plain": {"kick": "קוראים", "title": "שלחו לנו את הסיפור שלכם",
                  "lede": "סיפור שעברתם, נס שראיתם, כתבה לבית משיח. שלחו אותם לעורכים כאן.",
                  "kind": "article"},
        "desc": "שלחו לבית משיח סיפור נס או כתבה.",
        "note": ("<b>עריכה קלה.</b> לפני הפרסום העורכים שלנו עורכים עריכה קלה לשם בהירות, אורך וסגנון, "
                 "ונכתוב לכם במייל לפני שהדברים יעלו לאתר."),
        "legend": "מה אתם שולחים?", "k1": "סיפור נס", "k2": "כתבה אחרת",
        "name": "שמכם", "email": "דוא״ל", "opt": "(לא חובה)", "phone": "טלפון", "place": "עיר וארץ",
        "title": "כותרת", "body": "הסיפור שלכם",
        "ph": "מה קרה, איפה ומתי. שמות, מקומות ותאריכים עוזרים.",
        "photo": "תמונה", "photo_opt": "(לא חובה: JPEG,‏ PNG או WebP)",
        "photo_ok": "צילמתי את התמונה בעצמי, או שיש לי רשות לשתף אותה.",
        "print": "<b>שלחו את זה גם למגזין בית משיח המודפס.</b> עורכי המגזין מחליטים מה יופיע בדפוס.",
        "anon": "פרסמו בלי שמי.",
        "edits": "ידוע לי שהעורכים עשויים לערוך עריכה קלה, ואני מסכים/ה לפרסום באתר beismoshiach.org.",
        "send": "שליחה", "sending": "שולח…",
        "done_h": "תודה רבה.", "done_p": "הדברים הגיעו לעורכים. נכתוב לכם במייל לפני הפרסום.",
        "e_name": "נא לכתוב את שמכם.", "e_email": "נא לכתוב כתובת דוא״ל שנוכל לחזור אליה.",
        "e_body": "נא לספר לנו את הסיפור.", "e_photo": "נא לאשר שמותר לשתף את התמונה.",
        "e_edits": "נא לסמן את התיבה על עריכה קלה.",
        "e_net": "השליחה לא הצליחה. נא לבדוק את החיבור ולנסות שוב.",
        "e_srv": "משהו השתבש בשליחה. נא לנסות שוב.",
    },
}

FORM = """
<form id="sub" class="sb" novalidate>
  <input type="hidden" name="lang" value="{lang}">
  <p class="sb-note">{note}</p>

  <fieldset class="sb-kind">
    <legend>{legend}</legend>
    <label><input type="radio" name="kind" value="chanukah-miracle"{c1}> {k1}</label>
    <label><input type="radio" name="kind" value="article"{c2}> {k2}</label>
  </fieldset>

  <div class="sb-row">
    <label>{name}<input name="name" required maxlength="80" autocomplete="name"></label>
    <label>{email}<input name="email" type="email" required maxlength="120" autocomplete="email" dir="ltr"></label>
  </div>
  <div class="sb-row">
    <label>{phone} <span>{opt}</span><input name="phone" maxlength="40" autocomplete="tel" dir="ltr"></label>
    <label>{place} <span>{opt}</span><input name="place" maxlength="80"></label>
  </div>
  <label>{title} <span>{opt}</span><input name="title" maxlength="160"></label>
  <label>{body}<textarea name="body" required rows="14" maxlength="30000" dir="auto"
    placeholder="{ph}"></textarea></label>

  <label>{photo} <span>{photo_opt}</span>
    <input name="photo" type="file" accept="image/jpeg,image/png,image/webp"></label>
  <label class="sb-check" id="photo-ok" hidden><input type="checkbox" name="photo_ok" value="yes">
    {photo_ok}</label>

  <div class="sb-checks">
    <label class="sb-check sb-print"><input type="checkbox" name="print" value="yes">
      <span>{print}</span></label>
    <label class="sb-check"><input type="checkbox" name="anon" value="yes">
      {anon}</label>
    <label class="sb-check"><input type="checkbox" name="edits" value="yes" required>
      {edits}</label>
  </div>

  <label class="sb-hp" aria-hidden="true">Website<input name="website" tabindex="-1" autocomplete="off"></label>
  <div class="sb-go"><button type="submit">{send}</button><span id="sb-msg" role="status"></span></div>
</form>
<div id="sb-done" class="sb-done" hidden>
  <h2>{done_h}</h2>
  <p>{done_p}</p>
</div>
"""

CSS = """
<style>
.sb-head{max-width:760px;margin:0 auto;padding:1.4rem 1.2rem 0}
.sb-head .kick{font-family:var(--mono);font-size:.74rem;letter-spacing:.06em;text-transform:uppercase;color:var(--royal);margin:0 0 .4rem}
.sb-head h1{font-family:var(--display),Georgia,serif;font-size:clamp(1.75rem,3vw,2.5rem);line-height:1.12;margin:0 0 .6rem}
.sb-head .lede{font-size:1.06rem;line-height:1.6;margin:0}
.sb{max-width:760px;margin:0 auto;padding:1rem 1.2rem 3rem;display:grid;gap:.9rem}
.sb-note{margin:0;padding:.7rem .9rem;border-inline-start:3px solid var(--royal);background:var(--surface,#fff);font-size:.95rem;line-height:1.5}
.sb label{display:grid;gap:.3rem;font-weight:600;font-size:.95rem}
.sb label span{font-weight:400;opacity:.75}
.sb input:not([type=checkbox]):not([type=radio]),.sb textarea{font:inherit;font-weight:400;font-size:1rem;padding:.6rem .7rem;border:1px solid var(--parchment-edge,#ccc);border-radius:4px;background:var(--surface,#fff);color:var(--ink,#1a1a1a);width:100%;box-sizing:border-box}
[dir=rtl] .sb input[dir=ltr]{text-align:right}
.sb textarea{line-height:1.55;resize:vertical}
.sb-row{display:grid;grid-template-columns:1fr 1fr;gap:.9rem}
@media(max-width:620px){.sb-row{grid-template-columns:1fr}}
.sb-kind{border:0;padding:0;margin:0;display:flex;gap:1.4rem;flex-wrap:wrap}
.sb-kind legend{font-weight:600;font-size:.95rem;padding:0;margin-bottom:.35rem}
.sb-kind label{display:flex;gap:.45rem;align-items:center;font-weight:400}
.sb-checks{display:grid;gap:.6rem}
.sb .sb-check{display:flex;gap:.6rem;align-items:flex-start;font-weight:400;line-height:1.45}
.sb .sb-check input{margin-top:.25rem;flex:none;width:1.05rem;height:1.05rem}
.sb .sb-print{padding:.7rem .9rem;border:1px solid var(--parchment-edge,#ccc);border-radius:4px;background:var(--surface,#fff)}
.sb .sb-print span{opacity:1}
.sb-hp{position:absolute;left:-9999px;width:1px;height:1px;overflow:hidden}
.sb-go{display:flex;gap:1rem;align-items:center;flex-wrap:wrap}
.sb-go button{font:inherit;font-size:1rem;font-weight:600;color:#fff;background:var(--royal);border:0;border-radius:4px;padding:.7rem 2rem;cursor:pointer}
.sb-go button[disabled]{opacity:.6;cursor:wait}
#sb-msg{font-size:.92rem;color:#a12}
.sb-done{max-width:760px;margin:0 auto;padding:1rem 1.2rem 3rem}
.sb-done h2{font-family:var(--display),Georgia,serif;font-size:1.6rem;margin:0 0 .4rem}
</style>
"""

JS = r"""
<script>
(function(){
  var M = __MSG__;
  var f = document.getElementById('sub'), F = f.elements, msg = document.getElementById('sb-msg'),
      file = F['photo'], ok = document.getElementById('photo-ok');
  file.addEventListener('change', function(){ ok.hidden = !file.files.length; });
  /* a phone photo is 3-8 MB; send it at 2000px, which is all a page needs */
  function shrink(fl){
    return new Promise(function(res){
      if(!fl || !/^image\/(jpeg|png|webp)$/.test(fl.type)) return res(fl);
      var img = new Image(), u = URL.createObjectURL(fl);
      img.onload = function(){
        var s = Math.min(1, 2000 / Math.max(img.width, img.height));
        if(s === 1 && fl.size < 3e6){ URL.revokeObjectURL(u); return res(fl); }
        var c = document.createElement('canvas');
        c.width = Math.round(img.width * s); c.height = Math.round(img.height * s);
        c.getContext('2d').drawImage(img, 0, 0, c.width, c.height);
        URL.revokeObjectURL(u);
        c.toBlob(function(b){ res(b ? new File([b], 'photo.jpg', {type:'image/jpeg'}) : fl); }, 'image/jpeg', .86);
      };
      img.onerror = function(){ URL.revokeObjectURL(u); res(fl); };
      img.src = u;
    });
  }
  f.addEventListener('submit', function(e){
    e.preventDefault(); msg.textContent = '';
    if(!F['name'].value.trim()) return say(M.e_name, F['name']);
    if(!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(F['email'].value.trim())) return say(M.e_email, F['email']);
    if(F['body'].value.trim().length < 40) return say(M.e_body, F['body']);
    if(file.files.length && !F['photo_ok'].checked) return say(M.e_photo, F['photo_ok']);
    if(!F['edits'].checked) return say(M.e_edits, F['edits']);
    var btn = f.querySelector('button'); btn.disabled = true; btn.textContent = M.sending;
    shrink(file.files[0]).then(function(p){
      var d = new FormData(f);
      d.delete('photo'); if(p) d.append('photo', p);
      return fetch('/api/submit', {method:'POST', body:d});
    }).then(function(r){ return r.json().then(function(j){ return {ok:r.ok, j:j}; }); })
      .then(function(r){
        if(!r.ok) throw new Error(M.e_srv || r.j.error || 'Something went wrong.');
        f.hidden = true; var d = document.getElementById('sb-done'); d.hidden = false;
        d.scrollIntoView({block:'center'});
      }).catch(function(err){
        btn.disabled = false; btn.textContent = M.send;
        say((err && err.message && err.message !== 'Failed to fetch') ? err.message : M.e_net);
      });
  });
  function say(t, el){ msg.textContent = t; if(el && el.focus) el.focus(); }
})();
</script>
"""

TOPBAR_EN = """<header class="bm-topbar">
  <div class="bm-inner">
    <a class="bm-wordmark" href="/">beismoshiach<span class="bm-tld">.org</span></a>
    <nav>
      <a href="/topics">Topics</a>
      <a href="/parsha">Parsha</a>
      <a href="/collections">Collections</a><a href="/science/">Convergence</a>
      <a href="/archives">Archives</a>
      <a href="/search">Search</a>
      <a class="langsw" href="/he/submit.html">עברית</a>
    </nav>
  </div>
</header>"""


def build(lang):
    t = T[lang]
    call = t["call"] if SEASON else t["plain"]
    shell = io.open(os.path.join(ROOT, t["shell"]), encoding="utf-8").read()
    head = shell[:shell.index("<body")]
    head = re.sub(r"<title>.*?</title>", "<title>%s · %s</title>" % (E(call["title"]),
                  "בית משיח" if lang == "he" else "Beis Moshiach"), head, flags=re.S)
    head = re.sub(r'<link rel="canonical"[^>]*>\s*', "", head)
    head = re.sub(r'<link rel="alternate"[^>]*>\s*', "", head)
    head = re.sub(r'<meta name="robots"[^>]*>\s*', "", head)
    head = re.sub(r'<meta (?:name|property)="(?:description|og:[a-z_:]+|twitter:[a-z:]+)"[^>]*>\s*', "", head)
    head = re.sub(r'<script type="application/ld\+json">.*?</script>\s*', "", head, flags=re.S)
    other = T["he" if lang == "en" else "en"]["url"]
    head = head.replace("</head>", (
        '<link rel="canonical" href="{u}">\n'
        '<link rel="alternate" hreflang="{l}" href="{u}">\n'
        '<link rel="alternate" hreflang="{ol}" href="{o}">\n'
        '<meta name="description" content="{d}">\n'
        '<meta property="og:type" content="website">\n'
        '<meta property="og:title" content="{t}">\n'
        '<meta property="og:description" content="{d}">\n'
        '<meta property="og:url" content="{u}">\n'
        '<meta property="og:site_name" content="beismoshiach.org">\n'
        '<meta name="twitter:card" content="summary">\n').format(
            u=t["url"], l=lang, ol="he" if lang == "en" else "en", o=other,
            d=E(t["desc"]), t=E(call["title"])) + CSS + '</head>')
    if lang == "he":
        b = shell.index("<body")
        topbar = shell[b:shell.index("</header>", b) + len("</header>")]
        topbar = topbar.replace('href="../index.html"', 'href="/submit.html"')
        body_open = ""
    else:
        topbar, body_open = TOPBAR_EN, "<body>\n"
    fields = {k: v for k, v in t.items() if isinstance(v, str)}
    form = FORM
    for k, v in fields.items():
        if k in ("note", "print"):
            form = form.replace("{%s}" % k, v)          # carry their own <b>
        else:
            form = form.replace("{%s}" % k, E(v))
    form = form.replace("{lang}", lang) \
               .replace("{c1}", " checked" if call["kind"] == "chanukah-miracle" else "") \
               .replace("{c2}", " checked" if call["kind"] == "article" else "")
    if re.search(r"\{[a-z_0-9]+\}", form):
        raise SystemExit("unfilled field in the %s form: %s" % (lang, re.findall(r"\{[a-z_0-9]+\}", form)))
    import json
    msgs = {k: t[k] for k in ("e_name", "e_email", "e_body", "e_photo", "e_edits", "e_net", "e_srv", "send", "sending")}
    page = head + body_open + topbar + """
<main>
<div class="sb-head">
  <p class="kick">%s</p>
  <h1>%s</h1>
  <p class="lede">%s</p>
</div>
%s
</main>
%s
</body></html>
""" % (E(call["kick"]), E(call["title"]), E(call["lede"]), form,
       JS.replace("__MSG__", json.dumps(msgs, ensure_ascii=False)))
    io.open(os.path.join(ROOT, t["out"]), "w", encoding="utf-8", newline="\n").write(page)
    print("%s: %d bytes" % (t["out"], len(page)))


for lang in ("en", "he"):
    build(lang)
