// Reader submissions for beismoshiach.org (stories, articles) — v2 Netlify Function.
// Storage is Netlify Blobs in this site's own account, store "submissions":
//   sub/<id>    JSON: name, email, phone, place, kind, title, body, print, anon, photo?, status, ts
//   photo/<id>  the reader's picture (already scaled down in the browser), with its type in metadata
// Nothing is shown to visitors. The editor reads them at /admin-submissions.html with the
// same admin key as comment moderation (COMMENTS_ADMIN_KEY).
//   POST   /api/submit                  multipart form -> { ok: true }
//   GET    /api/submit?all=1            -> { items: [...] }          (admin)
//   GET    /api/submit?photo=ID         -> { type, b64 }             (admin)
//   GET    /api/submit?count=1          -> { new, editing, print, newest }  (x-count-key = SUBMIT_COUNT_KEY; the-dash)
//   PATCH  /api/submit?id=ID&status=S   -> { ok }                    (admin; new|editing|published|declined)
//   DELETE /api/submit?id=ID            -> { ok }                    (admin)
import { getStore } from "@netlify/blobs";

export const config = { path: "/api/submit" };

const LIMIT = { name: 80, email: 120, phone: 40, place: 80, title: 160, body: 30000 };
const PHOTO_MAX = 4 * 1024 * 1024;
const PHOTO_TYPES = ["image/jpeg", "image/png", "image/webp"];
// Who receives a piece the reader asked to send to the print magazine, by the
// language it was sent in. His ruling, 5 December 2026: Hebrew print pieces go
// to Shraga Crombie. Kept here, not in the public review page's source.
const PRINT_TO = { he: { name: "Shraga Crombie", email: "shragac@gmail.com" } };
const STATUSES =["new", "editing", "published", "declined"];
const KINDS = ["chanukah-miracle", "article"];

const clean = (s) =>
  Array.from(String(s ?? ""))
    .filter((c) => { const n = c.charCodeAt(0); return n >= 32 || n === 9 || n === 10 || n === 13; })
    .join("")
    .trim();
const safeId = (s) => clean(s).replace(/[^a-z0-9-]/gi, "");
const rid = () => Date.now().toString(36) + "-" + Math.random().toString(36).slice(2, 8);
const json = (obj, status = 200) =>
  new Response(JSON.stringify(obj), {
    status,
    headers: { "content-type": "application/json; charset=utf-8", "cache-control": "no-store" },
  });
const isAdmin = (req) =>
  !!process.env.COMMENTS_ADMIN_KEY && req.headers.get("x-admin-key") === process.env.COMMENTS_ADMIN_KEY;

export default async (req) => {
  const store = getStore({ name: "submissions", consistency: "strong" });
  const url = new URL(req.url);

  if (req.method === "POST") {
    let f;
    try {
      f = await req.formData();
    } catch {
      return json({ error: "The form did not arrive. Please try again." }, 400);
    }
    if (clean(f.get("website"))) return json({ ok: true }); // honeypot: bots fill every field
    const v = (k) => clean(f.get(k)).slice(0, LIMIT[k] || 200);
    const sub = {
      name: v("name"), email: v("email"), phone: v("phone"), place: v("place"),
      title: v("title"), body: v("body"),
      kind: KINDS.includes(clean(f.get("kind"))) ? clean(f.get("kind")) : "article",
      lang: f.get("lang") === "he" ? "he" : "en",
      print: f.get("print") === "yes",
      anon: f.get("anon") === "yes",
      edits: f.get("edits") === "yes",
    };
    if (!sub.name || !sub.body) return json({ error: "Please give your name and your story." }, 400);
    if (!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(sub.email)) return json({ error: "Please give an email address we can reach you at." }, 400);
    if (!sub.edits) return json({ error: "Please tick the box about light edits." }, 400);
    if (sub.body.length < 40) return json({ error: "The story is very short. Please tell us a little more." }, 400);

    const id = rid();
    const photo = f.get("photo");
    if (photo && typeof photo === "object" && photo.size) {
      if (f.get("photo_ok") !== "yes") return json({ error: "Please confirm you may share the photo." }, 400);
      if (!PHOTO_TYPES.includes(photo.type)) return json({ error: "The photo must be a JPEG, PNG or WebP." }, 400);
      if (photo.size > PHOTO_MAX) return json({ error: "The photo is too large (4 MB at most)." }, 400);
      await store.set("photo/" + id, await photo.arrayBuffer(), { metadata: { type: photo.type } });
      sub.photo = true;
    }
    // a double click sends the same story twice; keep one
    const recent = await store.list({ prefix: "sub/" });
    for (const b of recent.blobs.slice(-10)) {
      const o = await store.get(b.key, { type: "json" });
      if (o && o.email === sub.email && o.body === sub.body) return json({ ok: true });
    }
    await store.setJSON("sub/" + id, { id, ...sub, status: "new", ts: Date.now() });
    return json({ ok: true }, 201);
  }

  // counts only, no content: for the-dash's Fix page (seo-audit/gsc_fix.py), with its own key
  if (req.method === "GET" && url.searchParams.get("count") === "1") {
    const k = process.env.SUBMIT_COUNT_KEY;
    if (!k || req.headers.get("x-count-key") !== k) return json({ error: "Unauthorized." }, 401);
    const { blobs } = await store.list({ prefix: "sub/" });
    const c = { new: 0, editing: 0, print: 0, newest: null };
    for (const b of blobs) {
      const o = await store.get(b.key, { type: "json" });
      if (!o) continue;
      if (o.status === "new") c.new++;
      if (o.status === "editing") c.editing++;
      if (o.print && (o.status === "new" || o.status === "editing")) c.print++;
      if (o.status === "new" && (!c.newest || o.ts > c.newest)) c.newest = o.ts;
    }
    return json(c);
  }

  if (!isAdmin(req)) return json({ error: "Unauthorized." }, 401);

  if (req.method === "GET") {
    const pid = safeId(url.searchParams.get("photo"));
    if (pid) {
      const r = await store.getWithMetadata("photo/" + pid, { type: "arrayBuffer" });
      if (!r) return json({ error: "No photo." }, 404);
      return json({ type: r.metadata.type || "image/jpeg", b64: Buffer.from(r.data).toString("base64") });
    }
    const { blobs } = await store.list({ prefix: "sub/" });
    const items = [];
    for (const b of blobs) {
      const o = await store.get(b.key, { type: "json" });
      if (o) items.push(o);
    }
    items.sort((a, z) => z.ts - a.ts);
    return json({ items, printTo: PRINT_TO });
  }

  const id = safeId(url.searchParams.get("id"));
  if (!id) return json({ error: "No id." }, 400);

  if (req.method === "PATCH") {
    const status = clean(url.searchParams.get("status"));
    if (!STATUSES.includes(status)) return json({ error: "Unknown status." }, 400);
    const o = await store.get("sub/" + id, { type: "json" });
    if (!o) return json({ ok: false }, 404);
    o.status = status;
    await store.setJSON("sub/" + id, o);
    return json({ ok: true });
  }

  if (req.method === "DELETE") {
    await store.delete("sub/" + id);
    await store.delete("photo/" + id);
    return json({ ok: true });
  }

  return json({ error: "Method not allowed." }, 405);
};
