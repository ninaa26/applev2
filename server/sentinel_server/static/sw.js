// Apple Pi's service worker (stage 15a): the pages last seen, for an orchard with no signal.
// Pages come from the network whenever there is one; each page loaded is kept, and shown when the network
// fails, with a banner saying when it was from (base.html). Stylesheets, icons and close-ups are kept too.
// Nothing is kept that a person didn't open, nothing that changes anything (only GETs), and logging out
// clears it all (Clear-Site-Data on /logout).
const CACHE = "apple-pi-v1";
const SKIP = ["/api/", "/media/", "/login", "/logout", "/healthz", "/sw.js"];

self.addEventListener("install", () => self.skipWaiting());
self.addEventListener("activate", (e) => {
  e.waitUntil(caches.keys()
    .then((keys) => Promise.all(keys.filter((k) => k !== CACHE).map((k) => caches.delete(k))))
    .then(() => self.clients.claim()));
});

function keep(request, response) {
  if (response.ok && response.type === "basic" && !response.redirected) {
    const copy = response.clone();
    caches.open(CACHE).then((c) => c.put(request, copy));
  }
  return response;
}

// A kept page says it is one, so the banner shows even with a bar of signal that can't reach the server.
async function marked(hit) {
  const html = (await hit.text()).replace('<body class="ap"', '<body class="ap" data-kept="1"');
  return new Response(html, { headers: { "Content-Type": "text/html; charset=utf-8" } });
}

async function offlinePage(url) {
  const cache = await caches.open(CACHE);
  const keys = (await cache.keys()).filter((r) => {
    const p = new URL(r.url).pathname;
    return !p.startsWith("/static/") && !p.startsWith("/crops/");
  });
  const esc = (t) => t.replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" })[c]);
  const items = (await Promise.all(keys.map(async (r) => {
    const u = new URL(r.url);
    // the title as our own page wrote it, already escaped
    const title = ((await (await cache.match(r)).text()).match(/<title>([^<]*)<\/title>/) || [])[1] || u.pathname;
    return `<li><a href="${esc(u.pathname + u.search)}">${title.replace(/ · Apple Pi$/, "")}</a></li>`;
  }))).join("");
  const html = `<!doctype html><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Offline · Apple Pi</title><link rel="stylesheet" href="/static/app.css"><body class="ap"><main class="ap-main"><div class="ap-page">
<h1 class="ap-title">No signal</h1><p class="ap-lead">${esc(url.pathname)} wasn't opened on this phone while there was signal, so it isn't kept.</p>
${items ? `<p class="ap-body">Pages kept from your last visits:</p><ul class="ap-list">${items}</ul>` : ""}
</div></main></body>`;
  return new Response(html, { status: 503, headers: { "Content-Type": "text/html; charset=utf-8" } });
}

self.addEventListener("fetch", (e) => {
  const request = e.request;
  const url = new URL(request.url);
  if (request.method !== "GET" || url.origin !== self.location.origin) return;
  if (SKIP.some((p) => url.pathname.startsWith(p)) || /\.(csv|xlsx|zip)$/.test(url.pathname)) return;
  if (request.mode === "navigate") {
    e.respondWith(fetch(request).then((r) => keep(request, r))
      .catch(() => caches.match(request).then((hit) => (hit ? marked(hit) : offlinePage(url)))));
    return;
  }
  if (url.pathname.startsWith("/static/") || url.pathname.startsWith("/crops/")) {
    // the kept copy at once, refreshed behind it
    e.respondWith(caches.match(request).then((hit) => {
      const fresh = fetch(request).then((r) => keep(request, r)).catch(() => hit);
      return hit || fresh;
    }));
  }
});

// Push alerts (stage 15c, push.py): show them, and open the trap or Alerts page when tapped.
self.addEventListener("push", (e) => {
  let m = {};
  try { m = e.data ? e.data.json() : {}; } catch (err) { m = { body: e.data && e.data.text() }; }
  e.waitUntil(self.registration.showNotification(m.title || "Apple Pi", {
    body: m.body || "", icon: "/static/icon-192.png", badge: "/static/icon-192.png", data: { url: m.url || "/alerts" },
  }));
});
self.addEventListener("notificationclick", (e) => {
  e.notification.close();
  const url = new URL((e.notification.data && e.notification.data.url) || "/alerts", self.location.origin).href;
  e.waitUntil(self.clients.matchAll({ type: "window", includeUncontrolled: true }).then((wins) => {
    const open = wins.find((w) => w.url === url);
    return open ? open.focus() : self.clients.openWindow(url);
  }));
});
