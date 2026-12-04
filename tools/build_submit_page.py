# -*- coding: utf-8 -*-
"""Write submit.html: readers send a story or an article to the editors.

His ask, 4 December 2026: "a submit article thing (maybe feature of miracle
stories in honor of chanuka) where people can submit stuff and we edit (should
warn that we do light edits) and they have to check whether they want to submit
for the print version too".

The form posts to /api/submit (netlify/functions/submit.js, Netlify Blobs). He
reads what comes in at /admin-submissions.html with the comment-moderation key.
CALL is the season's invitation; set it to the general one after Chanukah.

    python tools/build_submit_page.py
"""
import html, io, os, re

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
URL = "https://beismoshiach.org/submit.html"
E = html.escape

CALL = {
    "kick": "Chanukah 5787 · Readers’ stories",
    "title": "Tell Us Your Miracle",
    "lede": ("A recovery the doctors did not expect, a rescue, a bracha from the Rebbe that came true, help that "
             "arrived at the last moment. Send us the miracle you saw or lived through, and over Chanukah we will "
             "publish readers’ stories on beismoshiach.org."),
    "kind": "chanukah-miracle",
}
DESC = "Send Beis Moshiach a miracle story or an article. Readers’ Chanukah miracle stories appear on beismoshiach.org."

FORM = """
<form id="sub" class="sb" novalidate>
  <p class="sb-note"><b>Light edits.</b> Our editors make light edits for clarity, length and style before
  anything is published, and we email you before your piece appears.</p>

  <fieldset class="sb-kind">
    <legend>What are you sending?</legend>
    <label><input type="radio" name="kind" value="chanukah-miracle"{k1}> A miracle story</label>
    <label><input type="radio" name="kind" value="article"{k2}> Another article</label>
  </fieldset>

  <div class="sb-row">
    <label>Your name<input name="name" required maxlength="80" autocomplete="name"></label>
    <label>Email<input name="email" type="email" required maxlength="120" autocomplete="email"></label>
  </div>
  <div class="sb-row">
    <label>Phone <span>(optional)</span><input name="phone" maxlength="40" autocomplete="tel"></label>
    <label>City and country <span>(optional)</span><input name="place" maxlength="80"></label>
  </div>
  <label>Title <span>(optional)</span><input name="title" maxlength="160"></label>
  <label>Your story<textarea name="body" required rows="14" maxlength="30000"
    placeholder="What happened, where, and when. Names, places and dates help."></textarea></label>

  <label>A photo <span>(optional: JPEG, PNG or WebP)</span>
    <input name="photo" type="file" accept="image/jpeg,image/png,image/webp"></label>
  <label class="sb-check" id="photo-ok" hidden><input type="checkbox" name="photo_ok" value="yes">
    I took this photo myself or have permission to share it.</label>

  <div class="sb-checks">
    <label class="sb-check sb-print"><input type="checkbox" name="print" value="yes">
      <span><b>Also send it to the Beis Moshiach print magazine.</b> The magazine’s editors decide
      what appears in print.</span></label>
    <label class="sb-check"><input type="checkbox" name="anon" value="yes">
      Publish it without my name.</label>
    <label class="sb-check"><input type="checkbox" name="edits" value="yes" required>
      I understand the editors may make light edits, and I agree to its publication on beismoshiach.org.</label>
  </div>

  <label class="sb-hp" aria-hidden="true">Website<input name="website" tabindex="-1" autocomplete="off"></label>
  <div class="sb-go"><button type="submit">Send</button><span id="sb-msg" role="status"></span></div>
</form>
<div id="sb-done" class="sb-done" hidden>
  <h2>Thank you.</h2>
  <p>Your piece has reached the editors. We will email you before it is published.</p>
</div>
"""

CSS = """
<style>
.sb-head{max-width:760px;margin:0 auto;padding:1.4rem 1.2rem 0}
.sb-head .kick{font-family:var(--mono);font-size:.74rem;letter-spacing:.06em;text-transform:uppercase;color:var(--royal);margin:0 0 .4rem}
.sb-head h1{font-family:var(--display),Georgia,serif;font-size:clamp(1.75rem,3vw,2.5rem);line-height:1.12;margin:0 0 .6rem}
.sb-head .lede{font-size:1.06rem;line-height:1.6;margin:0}
.sb{max-width:760px;margin:0 auto;padding:1rem 1.2rem 3rem;display:grid;gap:.9rem}
.sb-note{margin:0;padding:.7rem .9rem;border-left:3px solid var(--royal);background:var(--surface,#fff);font-size:.95rem;line-height:1.5}
.sb label{display:grid;gap:.3rem;font-weight:600;font-size:.95rem}
.sb label span{font-weight:400;opacity:.75}
.sb input:not([type=checkbox]):not([type=radio]),.sb textarea{font:inherit;font-weight:400;font-size:1rem;padding:.6rem .7rem;border:1px solid var(--parchment-edge,#ccc);border-radius:4px;background:var(--surface,#fff);color:var(--ink,#1a1a1a);width:100%;box-sizing:border-box}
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
    if(!F['name'].value.trim()) return say('Please give your name.', F['name']);
    if(!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(F['email'].value.trim())) return say('Please give an email address we can reach you at.', F['email']);
    if(F['body'].value.trim().length < 40) return say('Please tell us the story.', F['body']);
    if(file.files.length && !F['photo_ok'].checked) return say('Please confirm you may share the photo.', F['photo_ok']);
    if(!F['edits'].checked) return say('Please tick the box about light edits.', F['edits']);
    var btn = f.querySelector('button'); btn.disabled = true; btn.textContent = 'Sending…';
    shrink(file.files[0]).then(function(p){
      var d = new FormData(f);
      d.delete('photo'); if(p) d.append('photo', p);
      return fetch('/api/submit', {method:'POST', body:d});
    }).then(function(r){ return r.json().then(function(j){ return {ok:r.ok, j:j}; }); })
      .then(function(r){
        if(!r.ok) throw new Error(r.j.error || 'Something went wrong.');
        f.hidden = true; var d = document.getElementById('sb-done'); d.hidden = false;
        d.scrollIntoView({block:'center'});
      }).catch(function(err){
        btn.disabled = false; btn.textContent = 'Send';
        say((err && err.message && err.message !== 'Failed to fetch') ? err.message :
            'It did not go through. Please check your connection and try again.');
      });
  });
  function say(t, el){ msg.textContent = t; if(el && el.focus) el.focus(); }
})();
</script>
"""

shell = io.open(os.path.join(ROOT, "articles", "the-final-push.html"), encoding="utf-8").read()
head = shell[:shell.index("<body")]
title = "%s · Beis Moshiach" % CALL["title"]
head = re.sub(r"<title>.*?</title>", "<title>%s</title>" % E(title), head, flags=re.S)
head = re.sub(r'<link rel="canonical"[^>]*>\s*', "", head)
head = re.sub(r'<meta name="robots"[^>]*>\s*', "", head)
head = re.sub(r'<meta (?:name|property)="(?:description|og:[a-z_:]+|twitter:[a-z:]+)"[^>]*>\s*', "", head)
head = re.sub(r'<script type="application/ld\+json">.*?</script>\s*', "", head, flags=re.S)
head = head.replace("</head>", (
    '<link rel="canonical" href="{u}">\n'
    '<meta name="description" content="{d}">\n'
    '<meta property="og:type" content="website">\n'
    '<meta property="og:title" content="{t}">\n'
    '<meta property="og:description" content="{d}">\n'
    '<meta property="og:url" content="{u}">\n'
    '<meta property="og:site_name" content="beismoshiach.org">\n'
    '<meta name="twitter:card" content="summary">\n').format(
        u=URL, d=E(DESC), t=E(CALL["title"])) + CSS + '</head>')

form = FORM.replace("{k1}", " checked" if CALL["kind"] == "chanukah-miracle" else "") \
           .replace("{k2}", " checked" if CALL["kind"] == "article" else "")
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
""" % (E(CALL["kick"]), E(CALL["title"]), E(CALL["lede"]), form, JS)

io.open(os.path.join(ROOT, "submit.html"), "w", encoding="utf-8", newline="\n").write(page)
print("submit.html: %d bytes" % len(page))
