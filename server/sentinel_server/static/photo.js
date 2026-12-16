// The photo viewer (templates/_photo.html): zoom and pan by buttons, pinch, ctrl + wheel or a double tap;
// names on boxes on or off; one species at a time; the photo before beside this one, zoomed together.
(function () {
  "use strict";
  const MAX = 8;

  function setUp(viewer) {
    const group = viewer.querySelector("[data-zoom-group]");
    const level = viewer.querySelector("[data-zoom-level]");
    const z = { s: 1, x: 0, y: 0 };
    const ports = () => [...group.querySelectorAll("[data-zoom]")].filter((p) => p.offsetParent !== null);

    function clamp() {
      const p = ports()[0];
      if (!p) return;
      const w = p.clientWidth, h = p.clientHeight;
      z.s = Math.min(MAX, Math.max(1, z.s));
      z.x = Math.min(0, Math.max(w - w * z.s, z.x));
      z.y = Math.min(0, Math.max(h - h * z.s, z.y));
    }
    function draw() {
      clamp();
      for (const p of group.querySelectorAll("[data-zoom]")) {
        p.querySelector(".ap-stage").style.transform = `translate(${z.x}px, ${z.y}px) scale(${z.s})`;
        p.classList.toggle("zoomed", z.s > 1);
      }
      if (level) level.textContent = `${Math.round(z.s * 100)}%`;
      viewer.style.setProperty("--zoom", z.s);
    }
    // Zoom to scale s keeping the point (px, py) of the viewport where it is.
    function zoomAt(s, px, py) {
      s = Math.min(MAX, Math.max(1, s));
      z.x = px - ((px - z.x) * s) / z.s;
      z.y = py - ((py - z.y) * s) / z.s;
      z.s = s;
      draw();
    }
    function centre() {
      const p = ports()[0];
      return p ? [p.clientWidth / 2, p.clientHeight / 2] : [0, 0];
    }
    viewer.querySelector("[data-zoom-in]").onclick = () => zoomAt(z.s * 1.5, ...centre());
    viewer.querySelector("[data-zoom-out]").onclick = () => zoomAt(z.s / 1.5, ...centre());
    viewer.querySelector("[data-zoom-fit]").onclick = () => { z.s = 1; z.x = z.y = 0; draw(); };

    for (const port of group.querySelectorAll("[data-zoom]")) {
      const local = (e) => {
        const r = port.getBoundingClientRect();
        return [e.clientX - r.left, e.clientY - r.top];
      };
      port.addEventListener("wheel", (e) => {
        if (!e.ctrlKey && !e.metaKey) return; // a plain wheel scrolls the page; a trackpad pinch sends ctrl
        e.preventDefault();
        zoomAt(z.s * Math.exp(-e.deltaY / 200), ...local(e));
      }, { passive: false });
      port.addEventListener("dblclick", (e) => {
        if (viewer.classList.contains("editing")) return;
        zoomAt(z.s > 1.5 ? 1 : 2.5, ...local(e));
      });
      const down = new Map();
      let pinch = null;
      port.addEventListener("pointerdown", (e) => {
        // While fixing boxes a mouse drags boxes, not the photo; a finger still pans and pinches, except on a
        // box or while drawing one.
        const editing = viewer.classList.contains("editing");
        if (editing && (e.pointerType !== "touch" || e.target.closest(".bx, .hd") || viewer.classList.contains("adding"))) return;
        down.set(e.pointerId, local(e));
        port.setPointerCapture(e.pointerId);
        if (down.size === 2) {
          const [a, b] = [...down.values()];
          pinch = { d: Math.hypot(a[0] - b[0], a[1] - b[1]), s: z.s };
        }
      });
      port.addEventListener("pointermove", (e) => {
        if (!down.has(e.pointerId)) return;
        const [px, py] = local(e);
        const [ox, oy] = down.get(e.pointerId);
        down.set(e.pointerId, [px, py]);
        if (down.size === 2 && pinch) {
          const [a, b] = [...down.values()];
          zoomAt(pinch.s * Math.hypot(a[0] - b[0], a[1] - b[1]) / pinch.d, (a[0] + b[0]) / 2, (a[1] + b[1]) / 2);
        } else if (down.size === 1 && z.s > 1) {
          z.x += px - ox;
          z.y += py - oy;
          draw();
        }
      });
      const up = (e) => {
        down.delete(e.pointerId);
        if (down.size < 2) pinch = null;
      };
      port.addEventListener("pointerup", up);
      port.addEventListener("pointercancel", up);
    }

    const labels = viewer.querySelector("[data-labels]");
    if (labels) labels.onclick = () => {
      const on = labels.getAttribute("aria-pressed") !== "true";
      labels.setAttribute("aria-pressed", on);
      viewer.classList.toggle("no-labels", !on);
    };

    const only = [...viewer.querySelectorAll("[data-only]")];
    for (const b of only) b.onclick = () => {
      const on = b.getAttribute("aria-pressed") !== "true";
      for (const o of only) o.setAttribute("aria-pressed", o === b && on);
      viewer.dataset.showing = on ? b.dataset.only : "";
      for (const g of viewer.querySelectorAll(".bx")) g.style.display = on && g.dataset.label !== b.dataset.only ? "none" : "";
    };

    const compare = viewer.querySelector("[data-compare]");
    if (compare) compare.onclick = () => {
      const on = compare.getAttribute("aria-pressed") !== "true";
      compare.setAttribute("aria-pressed", on);
      viewer.querySelector(".ap-before").hidden = !on;
      group.classList.toggle("two", on);
      draw();
    };

    window.addEventListener("resize", draw);
    viewer.classList.add("ready");
    viewer.apZoom = { draw, state: z };
    draw();
  }

  // The box editor: move, resize, add, duplicate, remove and relabel boxes, with undo and redo, then save them
  // all at once (POST /captures/<id>/boxes). Works with a mouse and keyboard or by touch.
  const SPECIES = ["CM", "OFM", "OBLR", "other_moth", "other_insect", "debris"];
  const SHORT = { other_moth: "Other moth", other_insect: "Insect", debris: "Debris", unclassified: "?" };
  const NS = "http://www.w3.org/2000/svg";

  function setUpEditor(viewer) {
    const bar = viewer.querySelector("[data-editbar]");
    const start = viewer.querySelector("[data-edit]");
    const figures = viewer.querySelectorAll("[data-zoom-group] .ap-figure");
    const svg = figures[figures.length - 1].querySelector("svg");
    if (!bar || !start || !svg) return;
    const [W, H] = svg.getAttribute("viewBox").split(" ").slice(2).map(Number);
    const fs = Math.max(W, H) / 48;
    const status = bar.querySelector("[data-status]");
    const speciesSel = bar.querySelector("[data-species]");
    const nInput = bar.querySelector("[data-n]");
    const addBtn = bar.querySelector('[data-tool="add"]');

    let boxes = [], orig = [], undo = [], redo = [], sel = null, next = 1, dirty = false;

    function read() {
      return [...svg.querySelectorAll(".bx")].map((g) => {
        const r = g.querySelector("rect");
        const x1 = +r.getAttribute("x"), y1 = +r.getAttribute("y");
        return {
          key: `k${next++}`, det: g.dataset.det ? +g.dataset.det : null, track: g.dataset.track ? +g.dataset.track : null,
          x1, y1, x2: x1 + +r.getAttribute("width"), y2: y1 + +r.getAttribute("height"),
          label: g.dataset.label, n: +(g.dataset.n || 1), cls: g.getAttribute("class"),
          text: g.querySelector("text").textContent,
        };
      });
    }
    const copy = (list) => list.map((b) => ({ ...b }));
    const say = (msg) => { status.textContent = msg; };

    function tag(b) {
      const o = orig.find((x) => x.key === b.key);
      if (o && o.label === b.label && o.n === b.n) return b.text;
      return `${b.n > 1 ? `${b.n}× ` : ""}${SHORT[b.label] || b.label} ✓`;
    }

    function render() {
      svg.querySelectorAll(".bx, .hd").forEach((el) => el.remove());
      for (const b of boxes) {
        const g = document.createElementNS(NS, "g");
        g.setAttribute("class", `${b.cls || "bx new"}${b.key === sel ? " sel" : ""}`);
        g.dataset.key = b.key;
        g.dataset.label = b.label;
        const r = document.createElementNS(NS, "rect");
        r.setAttribute("x", b.x1); r.setAttribute("y", b.y1);
        r.setAttribute("width", b.x2 - b.x1); r.setAttribute("height", b.y2 - b.y1);
        const t = document.createElementNS(NS, "text");
        t.setAttribute("x", b.x1);
        t.setAttribute("y", b.y1 > fs * 1.2 ? b.y1 - fs * 0.3 : b.y2 + fs);
        t.setAttribute("font-size", fs.toFixed(1)); t.setAttribute("stroke-width", (fs / 4).toFixed(1));
        t.textContent = tag(b);
        g.append(r, t);
        svg.append(g);
      }
      const b = boxes.find((x) => x.key === sel);
      if (b) {
        const s = fs * 0.7;
        for (const [h, x, y] of [["nw", b.x1, b.y1], ["ne", b.x2, b.y1], ["sw", b.x1, b.y2], ["se", b.x2, b.y2]]) {
          const r = document.createElementNS(NS, "rect");
          r.setAttribute("class", "hd"); r.dataset.h = h;
          r.setAttribute("x", x - s / 2); r.setAttribute("y", y - s / 2);
          r.setAttribute("width", s); r.setAttribute("height", s);
          svg.append(r);
        }
        speciesSel.value = SPECIES.includes(b.label) ? b.label : "";
        nInput.value = b.n;
      }
      speciesSel.disabled = nInput.disabled = !b || (!b.track && b.det !== null);
      bar.querySelector('[data-act="del"]').disabled = bar.querySelector('[data-act="dup"]').disabled = !b;
      bar.querySelector('[data-act="undo"]').disabled = !undo.length;
      bar.querySelector('[data-act="redo"]').disabled = !redo.length;
    }

    function change(fn) { // every change can be undone
      undo.push(copy(boxes));
      redo = [];
      fn();
      dirty = true;
      render();
    }

    function point(e) { // the photo's pixel under the pointer (its on-screen box already includes the zoom)
      const r = svg.getBoundingClientRect();
      const x = ((e.clientX - r.left) / r.width) * W, y = ((e.clientY - r.top) / r.height) * H;
      return [Math.min(W, Math.max(0, x)), Math.min(H, Math.max(0, y))];
    }

    function usualSize() {
      const sizes = boxes.map((b) => Math.max(b.x2 - b.x1, b.y2 - b.y1)).sort((a, b) => a - b);
      return sizes.length ? sizes[sizes.length >> 1] : Math.max(W, H) * 0.06;
    }

    function addAt(x1, y1, x2, y2) {
      const b = { key: `k${next++}`, det: null, track: null, x1, y1, x2, y2, n: 1, cls: "bx new",
        label: speciesSel.value || "CM", text: "" };
      boxes.push(b);
      sel = b.key;
    }

    let drag = null;
    svg.addEventListener("pointerdown", (e) => {
      if (!viewer.classList.contains("editing") || e.button > 0) return;
      const [x, y] = point(e);
      const hd = e.target.closest(".hd");
      const g = e.target.closest(".bx");
      if (hd) {
        drag = { kind: "resize", h: hd.dataset.h, b: boxes.find((b) => b.key === sel), x, y, moved: false };
      } else if (g && !viewer.classList.contains("adding")) {
        sel = g.dataset.key;
        render();
        drag = { kind: "move", b: boxes.find((b) => b.key === sel), x, y, moved: false };
      } else if (viewer.classList.contains("adding")) {
        drag = { kind: "draw", x, y, moved: false };
      } else {
        if (e.pointerType === "touch") return; // a finger on the photo pans it
        sel = null;
        render();
        return;
      }
      if (drag.b) drag.start = { ...drag.b };
      svg.setPointerCapture(e.pointerId);
      e.preventDefault();
    });
    svg.addEventListener("pointermove", (e) => {
      if (!drag) return;
      const [x, y] = point(e);
      const dx = x - drag.x, dy = y - drag.y;
      if (!drag.moved && Math.hypot(dx, dy) < fs * 0.2) return;
      if (!drag.moved) {
        drag.moved = true;
        undo.push(copy(boxes));
        redo = [];
        dirty = true;
        if (drag.kind === "draw") { addAt(drag.x, drag.y, drag.x, drag.y); drag.b = boxes[boxes.length - 1]; drag.start = { ...drag.b }; }
      }
      const b = drag.b, s = drag.start;
      if (drag.kind === "move") {
        const mx = Math.min(W - s.x2, Math.max(-s.x1, dx)), my = Math.min(H - s.y2, Math.max(-s.y1, dy));
        Object.assign(b, { x1: s.x1 + mx, x2: s.x2 + mx, y1: s.y1 + my, y2: s.y2 + my });
      } else if (drag.kind === "draw") {
        Object.assign(b, { x1: Math.min(drag.x, x), x2: Math.max(drag.x, x), y1: Math.min(drag.y, y), y2: Math.max(drag.y, y) });
      } else {
        const h = drag.h;
        const nx = h.includes("w") ? "x1" : "x2", ny = h.includes("n") ? "y1" : "y2";
        b[nx] = x; b[ny] = y;
        if (b.x1 > b.x2) [b.x1, b.x2] = [b.x2, b.x1];
        if (b.y1 > b.y2) [b.y1, b.y2] = [b.y2, b.y1];
        drag.h = (b.y1 === y ? "n" : "s") + (b.x1 === x ? "w" : "e");
      }
      render();
    });
    const end = () => {
      if (!drag) return;
      if (drag.kind === "draw" && !drag.moved) { // a tap: a box of the usual size where it landed
        const half = usualSize() / 2;
        change(() => addAt(Math.max(0, drag.x - half), Math.max(0, drag.y - half), Math.min(W, drag.x + half), Math.min(H, drag.y + half)));
      }
      const b = drag.b;
      if (b && (b.x2 - b.x1 < 3 || b.y2 - b.y1 < 3)) { // too small to be a box: undo it
        boxes = undo.pop();
        render();
      }
      if (drag.kind === "draw") setAdding(false);
      drag = null;
    };
    svg.addEventListener("pointerup", end);
    svg.addEventListener("pointercancel", end);

    function setAdding(on) {
      viewer.classList.toggle("adding", on);
      addBtn.setAttribute("aria-pressed", on);
      say(on ? "Drag over the insect, or tap it." : "Tap a box to change it.");
    }

    function act(name) {
      const b = boxes.find((x) => x.key === sel);
      if (name === "undo" && undo.length) { redo.push(copy(boxes)); boxes = undo.pop(); dirty = true; render(); }
      else if (name === "redo" && redo.length) { undo.push(copy(boxes)); boxes = redo.pop(); dirty = true; render(); }
      else if (name === "dup" && b) {
        const w = b.x2 - b.x1, h = b.y2 - b.y1, dx = b.x2 + w * 1.2 <= W ? w * 0.2 + w : -w * 1.2;
        change(() => { addAt(b.x1 + dx, b.y1, b.x2 + dx, b.y2); const c = boxes[boxes.length - 1]; c.label = b.label; c.n = b.n; });
        say("Copy made: drag it onto the other insect.");
      } else if (name === "del" && b) {
        change(() => { boxes = boxes.filter((x) => x !== b); sel = null; });
      } else if (name === "cancel") stop(true);
      else if (name === "save") save();
    }
    bar.querySelectorAll("[data-act]").forEach((btn) => { btn.onclick = () => act(btn.dataset.act); });
    addBtn.onclick = () => setAdding(!viewer.classList.contains("adding"));
    speciesSel.onchange = () => {
      const b = boxes.find((x) => x.key === sel);
      if (b) change(() => { b.label = speciesSel.value; });
    };
    nInput.onchange = () => {
      const b = boxes.find((x) => x.key === sel);
      const n = Math.max(1, Math.min(50, Math.round(+nInput.value || 1)));
      if (b) change(() => { b.n = n; });
    };

    function edits() {
      const out = [], now = new Map(boxes.map((b) => [b.key, b]));
      const same = (a, b) => ["x1", "y1", "x2", "y2"].every((k) => Math.abs(a[k] - b[k]) < 0.05);
      const box = (b) => [b.x1, b.y1, b.x2, b.y2].map((v) => Math.round(v * 10) / 10);
      for (const o of orig) {
        const b = now.get(o.key);
        if (!b) { out.push(o.track ? { op: "delete", track: o.track } : { op: "delete", det: o.det }); continue; }
        if (!same(o, b)) out.push(o.det ? { op: "move", det: o.det, box: box(b) } : { op: "move", track: o.track, box: box(b) });
        if (o.track && (o.label !== b.label || o.n !== b.n)) out.push({ op: "label", track: o.track, label: b.label, n: b.n });
      }
      for (const b of boxes) if (!orig.some((o) => o.key === b.key)) out.push({ op: "add", box: box(b), label: b.label, n: b.n });
      return out;
    }

    async function save() {
      const list = edits();
      if (!list.length) { stop(false); return; }
      const body = new FormData();
      body.set("csrf", viewer.dataset.csrf || "");
      body.set("edits", JSON.stringify(list));
      say("Saving…");
      const r = await fetch(`/captures/${viewer.dataset.capture}/boxes`, { method: "POST", body, credentials: "same-origin" });
      if (r.ok) { dirty = false; location.reload(); return; }
      let msg = "Not saved.";
      try { msg = `Not saved: ${(await r.json()).detail}`; } catch (_) { /* not JSON */ }
      say(msg);
    }

    function begin() {
      boxes = read();
      orig = copy(boxes);
      undo = []; redo = []; sel = null; dirty = false;
      const compare = viewer.querySelector('[data-compare][aria-pressed="true"]');
      if (compare) compare.click();
      viewer.querySelectorAll('[data-only][aria-pressed="true"]').forEach((b) => b.click());
      viewer.classList.add("editing");
      viewer.classList.remove("no-labels");
      bar.hidden = false;
      start.hidden = true;
      render();
    }
    function stop(discard) {
      if (discard && dirty && !confirm("Leave without saving your changes to the boxes?")) return;
      boxes = copy(orig);
      sel = null;
      render();
      setAdding(false);
      viewer.classList.remove("editing");
      bar.hidden = true;
      start.hidden = false;
      dirty = false;
    }
    start.onclick = begin;

    window.addEventListener("beforeunload", (e) => { if (dirty) e.preventDefault(); });
    document.addEventListener("keydown", (e) => {
      if (!viewer.classList.contains("editing") || e.target.closest("input, select, textarea")) return;
      const mod = e.ctrlKey || e.metaKey, k = e.key;
      const b = boxes.find((x) => x.key === sel);
      let done = true;
      if (mod && k.toLowerCase() === "z") act(e.shiftKey ? "redo" : "undo");
      else if (mod && k.toLowerCase() === "y") act("redo");
      else if (mod && k.toLowerCase() === "s") act("save");
      else if (mod && k.toLowerCase() === "d") act("dup");
      else if (mod) done = false;
      else if (k === "a" || k === "n") setAdding(!viewer.classList.contains("adding"));
      else if (k === "d") act("dup");
      else if (k === "Delete" || k === "Backspace") act("del");
      else if (k === "Escape") { if (viewer.classList.contains("adding")) setAdding(false); else if (sel) { sel = null; render(); } else act("cancel"); }
      else if (k === "Tab" && boxes.length) {
        const i = boxes.findIndex((x) => x.key === sel), n = boxes.length;
        sel = boxes[i < 0 ? (e.shiftKey ? n - 1 : 0) : (i + (e.shiftKey ? n - 1 : 1)) % n].key;
        render();
      } else if (/^[1-6]$/.test(k) && b && !speciesSel.disabled) { speciesSel.value = SPECIES[+k - 1]; speciesSel.onchange(); }
      else if (k.startsWith("Arrow") && b) {
        const step = (e.shiftKey ? 0.025 : 0.005) * Math.max(W, H);
        const dx = k === "ArrowLeft" ? -step : k === "ArrowRight" ? step : 0;
        const dy = k === "ArrowUp" ? -step : k === "ArrowDown" ? step : 0;
        const mx = Math.min(W - b.x2, Math.max(-b.x1, dx)), my = Math.min(H - b.y2, Math.max(-b.y1, dy));
        change(() => { b.x1 += mx; b.x2 += mx; b.y1 += my; b.y2 += my; });
      } else done = false;
      if (done) e.preventDefault();
    });
  }

  document.querySelectorAll("[data-viewer]").forEach(setUp);
  document.querySelectorAll("[data-viewer][data-capture]").forEach(setUpEditor);
})();
