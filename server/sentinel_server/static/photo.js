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
        if (viewer.classList.contains("editing") && down.size === 0 && e.pointerType !== "touch") return;
        if (viewer.classList.contains("editing") && e.target.closest(".bx, .hd")) return;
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

  document.querySelectorAll("[data-viewer]").forEach(setUp);
})();
