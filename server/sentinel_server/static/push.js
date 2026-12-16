// Turning push alerts on for this phone (stage 15c): ask the browser, subscribe with the server's key, and
// send the subscription to /account/push. The list on the page marks this phone if it is already on.
(function () {
  const box = document.getElementById("push");
  const btn = document.getElementById("push-on");
  const note = document.getElementById("push-note");
  if (!box || !btn) return;
  const csrf = (document.querySelector('input[name="csrf"]') || {}).value || "";
  const say = (t) => { note.textContent = t; };
  const key = (b64) => {
    const s = atob((b64 + "=".repeat((4 - (b64.length % 4)) % 4)).replace(/-/g, "+").replace(/_/g, "/"));
    return Uint8Array.from(s, (c) => c.charCodeAt(0));
  };
  if (!("serviceWorker" in navigator) || !("PushManager" in window) || !("Notification" in window)) {
    say(/iPhone|iPad/.test(navigator.userAgent)
      ? "Add Apple Pi to the home screen and open it from there to turn on alerts."
      : "This browser can't take push alerts.");
    return;
  }
  navigator.serviceWorker.ready.then(async (reg) => {
    const mine = await reg.pushManager.getSubscription();
    const listed = mine && box.querySelector(`li[data-endpoint="${CSS.escape(mine.endpoint)}"]`);
    if (listed) { listed.querySelector(".sub").append(" · this phone"); return; }
    btn.hidden = false;
    if (Notification.permission === "denied") say("Notifications are blocked for this site in the browser's settings.");
  });
  btn.addEventListener("click", async () => {
    btn.disabled = true;
    try {
      if ((await Notification.requestPermission()) !== "granted") { say("Notifications weren't allowed."); return; }
      const reg = await navigator.serviceWorker.ready;
      const sub = (await reg.pushManager.getSubscription())
        || (await reg.pushManager.subscribe({ userVisibleOnly: true, applicationServerKey: key(box.dataset.key) }));
      const j = sub.toJSON();
      const body = new URLSearchParams({ csrf, endpoint: j.endpoint, p256dh: j.keys.p256dh, auth: j.keys.auth });
      const r = await fetch("/account/push", { method: "POST", body, credentials: "same-origin" });
      if (!r.ok) { say((await r.json().catch(() => ({}))).error || "The server didn't take it. Try again."); return; }
      location.reload();
    } catch (e) {
      say("Couldn't turn it on: " + e.message);
    } finally { btn.disabled = false; }
  });
})();
