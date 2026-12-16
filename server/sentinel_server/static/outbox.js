// Sampling counts saved on the phone until there is signal (stage 15b).
// A form marked data-outbox="what it is" is sent in the background; when the server can't be reached it is
// kept on this phone (localStorage) with the date the person entered, and sent again on the next page load
// or when the signal comes back. It carries its session's form secret, so it goes only while that login lasts.
(function () {
  const KEY = "ap-outbox";
  const load = () => { try { return JSON.parse(localStorage.getItem(KEY) || "[]"); } catch (e) { return []; } };
  const save = (items) => localStorage.setItem(KEY, JSON.stringify(items));
  const clock = (ms) => new Date(ms).toLocaleString([], { weekday: "short", hour: "numeric", minute: "2-digit" });

  function pill(sent) {
    const items = load();
    let el = document.getElementById("outbox");
    if (!items.length && !(sent && sent.length)) { if (el) el.remove(); return; }
    if (!el) {
      el = document.createElement("div");
      el.id = "outbox"; el.className = "ap-outbox"; el.setAttribute("role", "status");
      document.body.appendChild(el);
    }
    if (!items.length) {  // all sent: say so, then reload so the page shows them
      el.textContent = `Sent what was saved on this phone: ${sent.join(", ")}.`;
      setTimeout(() => location.reload(), 2500);
      return;
    }
    const one = items.length === 1;
    const login = items.some((i) => i.login);
    el.textContent = `${items.length} saved on this phone, waiting to send: ${items.map((i) => i.what).join(", ")}.`
      + (login ? ` Log in again to send ${one ? "it" : "them"}.`
               : ` ${one ? "It sends by itself" : "They send by themselves"} when there's signal.`);
  }

  async function send(item) {
    const r = await fetch(item.action, { method: "POST", body: item.body, credentials: "same-origin",
      headers: { "Content-Type": "application/x-www-form-urlencoded" } });
    if (r.status === 403 || new URL(r.url).pathname === "/login") return "login";
    return r;
  }

  let flushing = false;
  async function flush() {
    if (flushing) return;
    flushing = true;
    const sent = [];
    try {
      for (const item of load()) {
        let got;
        try { got = await send(item); } catch (e) { break; }  // still no signal: try again later
        const rest = load().filter((i) => i.id !== item.id);
        if (got === "login") { item.login = true; save([...rest, item]); continue; }
        save(rest);
        sent.push(item.what);
      }
    } finally { flushing = false; pill(sent); }
  }

  document.addEventListener("submit", async (e) => {
    const form = e.target;
    if (!(form instanceof HTMLFormElement) || !form.dataset.outbox || (e.submitter && e.submitter.formAction !== form.action)) return;
    e.preventDefault();
    const data = new FormData(form);
    if (e.submitter && e.submitter.name) data.append(e.submitter.name, e.submitter.value);
    const item = { id: Date.now() + Math.random(), action: form.action, body: new URLSearchParams(data).toString(),
                   what: form.dataset.outbox, at: Date.now() };
    try {
      const r = await send(item);
      if (r === "login") { location.href = "/login?next=" + encodeURIComponent(location.pathname); return; }
      // the server's answer: its page (an error to fix) or where it sends us next
      if (r.redirected) { location.href = r.url; return; }
      document.open(); document.write(await r.text()); document.close();
    } catch (err) {
      save([...load(), item]);
      let note = form.querySelector(".ap-saved");
      if (!note) { note = document.createElement("p"); note.className = "ap-saved ap-small"; form.appendChild(note); }
      note.textContent = `No signal: saved on this phone at ${clock(item.at)}. It sends by itself when there's signal.`;
      form.reset();
      pill();
    }
  });

  addEventListener("online", flush);
  addEventListener("load", () => { pill(); if (load().length) flush(); });
})();
