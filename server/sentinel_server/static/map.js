// The trap map (templates/map.html). Pins are built with textContent only: trap names come from people.
(function () {
  "use strict";
  var el = document.getElementById("ap-map");
  var list = document.getElementById("ap-map-list");
  var pins = JSON.parse(document.getElementById("ap-pins").textContent);
  var show = el ? el.dataset.show : "d7";
  var markers = {};
  var map = null;

  function fail() {
    if (el) el.hidden = true;
    var note = document.getElementById("ap-map-fail");
    if (note) note.hidden = false;
  }

  function label(n) { return n === null || n === undefined ? "–" : String(n); }

  function node(tag, cls, text) {
    var e = document.createElement(tag);
    if (cls) e.className = cls;
    if (text !== undefined) e.textContent = text;
    return e;
  }

  function popup(p) {
    var box = node("div", "ap-map-pop");
    var a = node("a", "", p.name);
    a.href = "/traps/" + encodeURIComponent(p.id);
    box.appendChild(a);
    box.appendChild(node("p", "ap-caption", p.pest_label + (p.block ? " · " + p.block : "")));
    var n = p.counts[show];
    box.appendChild(node("p", "", p.state_text + ": " + (n === null ? "no usable photo" : n + " moth" + (n === 1 ? "" : "s"))));
    if (p.outlook) box.appendChild(node("p", "ap-caption", p.outlook + "."));
    if (p.last) {
      var hours = Math.round((Date.now() - Date.parse(p.last)) / 3600000);
      box.appendChild(node("p", "ap-caption", "Last photo " + (hours < 1 ? "within the hour" : hours < 48 ? hours + " h ago" : Math.round(hours / 24) + " days ago")));
    }
    return box;
  }

  if (el && window.maplibregl) {
    try {
      map = new maplibregl.Map({
        container: el, style: "https://tiles.openfreemap.org/styles/liberty",
        center: [parseFloat(el.dataset.lon), parseFloat(el.dataset.lat)], zoom: 16, attributionControl: { compact: true },
        cooperativeGestures: true,  // on a phone, one finger scrolls the page; two move the map
      });
      map.addControl(new maplibregl.NavigationControl({ showCompass: false }));
      map.addControl(new maplibregl.GeolocateControl({ positionOptions: { enableHighAccuracy: true }, trackUserLocation: true }));
      var bounds = new maplibregl.LngLatBounds();
      pins.forEach(function (p) {
        var n = p.counts[show];
        var pin = node("button", "ap-pin st-" + p.state, label(n));
        pin.type = "button";
        pin.setAttribute("aria-label", p.name + ", " + p.state_text + ", " + label(n));
        var size = 30 + Math.min(n || 0, 30);  // bigger with the catch, up to double
        pin.style.width = pin.style.height = size + "px";
        markers[p.id] = new maplibregl.Marker({ element: pin })
          .setLngLat([p.lon, p.lat]).setPopup(new maplibregl.Popup({ offset: size / 2 + 4 }).setDOMContent(popup(p))).addTo(map);
        markers[p.id].on("dragend", function () { save(p.id, p.name, markers[p.id].getLngLat()); });
        bounds.extend([p.lon, p.lat]);
      });
      if (pins.length > 1) map.fitBounds(bounds, { padding: 60, maxZoom: 18, duration: 0 });
      map.on("error", function (e) { if (!map.isStyleLoaded() && e && e.error) fail(); });
      satellite(map);
      blocks(map);
      cover(map);
      clusters(map);
    } catch (err) {
      fail();
    }
  } else {
    fail();
  }

  // Satellite: Esri's World Imagery (sharp to zoom 19, where USGS's public-domain imagery stops at 16) under
  // the map's own roads and labels. The choice is remembered on this device.
  function satellite(m) {
    var group = document.getElementById("ap-view");
    if (!group) return;
    var buttons = Array.prototype.slice.call(group.querySelectorAll("button"));
    var want = "map";
    try { want = localStorage.getItem("ap-map-view") || "map"; } catch (e) { /* private mode */ }

    function set(view) {
      if (!m.getLayer("ap-sat")) return;
      var sat = view === "satellite";
      m.setLayoutProperty("ap-sat", "visibility", sat ? "visible" : "none");
      buttons.forEach(function (b) { b.setAttribute("aria-pressed", b.dataset.view === view ? "true" : "false"); });
      try { localStorage.setItem("ap-map-view", view); } catch (e) { /* private mode */ }
    }

    m.on("load", function () {
      m.addSource("ap-sat", {
        type: "raster", tileSize: 256, maxzoom: 19,
        tiles: ["https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}"],
        attribution: "Satellite: Esri, Maxar, Earthstar Geographics, and the GIS User Community",
      });
      // Under the first layer of labels, so road and place names stay on top of the photo.
      var firstLabel = (m.getStyle().layers || []).filter(function (l) { return l.type === "symbol"; })[0];
      m.addLayer({ id: "ap-sat", type: "raster", source: "ap-sat", layout: { visibility: "none" } },
                 firstLabel ? firstLabel.id : undefined);
      group.hidden = false;
      set(want);
    });
    buttons.forEach(function (b) { b.addEventListener("click", function () { set(b.dataset.view); }); });
  }

  // Cover circles: each trap's share of the orchard at Cornell's one trap per 5 acres, tinted by its state.
  var TINT = { act: "#c0392b", disrupted: "#c0392b", watch: "#d68910", ok: "#4f7a28", none: "#6d6a5f", silent: "#9a9a9a" };

  function circle(p, r) {
    var ring = [], k = 48;
    for (var i = 0; i <= k; i++) {
      var a = 2 * Math.PI * i / k;
      ring.push([p.lon + (r * Math.cos(a)) / (111320 * Math.cos(p.lat * Math.PI / 180)), p.lat + (r * Math.sin(a)) / 111320]);
    }
    return { type: "Feature", properties: { tint: TINT[p.state] || "#6d6a5f" }, geometry: { type: "Polygon", coordinates: [ring] } };
  }

  function cover(m) {
    var tog = document.getElementById("ap-cover"), key = document.getElementById("ap-cover-key");
    if (!tog) return;
    var r = parseFloat(el.dataset.cover);
    var on = false;
    try { on = localStorage.getItem("ap-map-cover") === "1"; } catch (e) { /* private mode */ }
    function set(v) {
      on = v;
      if (m.getLayer("ap-cover-fill")) {
        ["ap-cover-fill", "ap-cover-line"].forEach(function (id) { m.setLayoutProperty(id, "visibility", on ? "visible" : "none"); });
      }
      tog.setAttribute("aria-pressed", on ? "true" : "false");
      key.hidden = !on;
      try { localStorage.setItem("ap-map-cover", on ? "1" : "0"); } catch (e) { /* private mode */ }
    }
    m.on("load", function () {
      m.addSource("ap-cover", { type: "geojson", data: { type: "FeatureCollection", features: pins.map(function (p) { return circle(p, r); }) } });
      m.addLayer({ id: "ap-cover-fill", type: "fill", source: "ap-cover", layout: { visibility: "none" },
                   paint: { "fill-color": ["get", "tint"], "fill-opacity": 0.16 } });
      m.addLayer({ id: "ap-cover-line", type: "line", source: "ap-cover", layout: { visibility: "none" },
                   paint: { "line-color": ["get", "tint"], "line-width": 1, "line-opacity": 0.6 } });
      document.getElementById("ap-cover-tog").hidden = false;
      set(on);
    });
    tog.addEventListener("click", function () { set(!on); });
  }

  // Pins that would sit on top of each other at this zoom become one, showing how many; tapping it zooms in.
  var GAP = 34;  // px
  function clusters(m) {
    var groups = [];
    function redo() {
      groups.forEach(function (g) { g.marker.remove(); });
      groups = [];
      var ids = Object.keys(markers);
      var used = {};
      ids.forEach(function (id) {
        if (used[id]) return;
        var here = m.project(markers[id].getLngLat());
        var near = ids.filter(function (o) {
          if (used[o]) return false;
          var there = m.project(markers[o].getLngLat());
          return Math.hypot(here.x - there.x, here.y - there.y) < GAP;
        });
        near.forEach(function (o) { used[o] = true; });
        near.forEach(function (o) { markers[o].getElement().style.visibility = near.length > 1 && !moving ? "hidden" : ""; });
        if (near.length > 1 && !moving) {
          var b = node("button", "ap-pin ap-cluster", String(near.length));
          b.type = "button";
          b.setAttribute("aria-label", near.length + " traps here; zoom in");
          var bounds = new maplibregl.LngLatBounds();
          near.forEach(function (o) { bounds.extend(markers[o].getLngLat()); });
          b.addEventListener("click", function () { m.fitBounds(bounds, { padding: 80, maxZoom: 20 }); });
          groups.push({ marker: new maplibregl.Marker({ element: b }).setLngLat(bounds.getCenter()).addTo(m) });
        }
      });
    }
    m.on("load", redo);
    m.on("zoomend", redo);
    clusterRedo = redo;
  }
  var clusterRedo = function () {};

  // Blocks: each drawn outline with its name. People who manage the farm can draw one: pick the block, tap its
  // corners, save. (A block's traps stay where they are; the outline is for the eye.)
  var shapes = JSON.parse(document.getElementById("ap-shapes").textContent);
  var drawing = null;  // corners while drawing: [[lon, lat], ...]

  function drawnData() {
    var pts = drawing || [];
    var feats = [];
    if (pts.length > 1) feats.push({ type: "Feature", properties: {}, geometry: { type: "LineString", coordinates: pts.concat(pts.length > 2 ? [pts[0]] : []) } });
    pts.forEach(function (p) { feats.push({ type: "Feature", properties: {}, geometry: { type: "Point", coordinates: p } }); });
    return { type: "FeatureCollection", features: feats };
  }

  function blocks(m) {
    m.on("load", function () {
      m.addSource("ap-blocks", { type: "geojson", data: shapes });
      m.addLayer({ id: "ap-blocks-fill", type: "fill", source: "ap-blocks", paint: { "fill-color": "#b5d36b", "fill-opacity": 0.12 } });
      m.addLayer({ id: "ap-blocks-line", type: "line", source: "ap-blocks", paint: { "line-color": "#b5d36b", "line-width": 2 } });
      m.addLayer({ id: "ap-blocks-name", type: "symbol", source: "ap-blocks",
                   layout: { "text-field": ["get", "name"], "text-size": 13, "text-font": ["Noto Sans Bold"] },
                   paint: { "text-color": "#ffffff", "text-halo-color": "#2a2420", "text-halo-width": 1.5 } });
      m.addSource("ap-drawing", { type: "geojson", data: drawnData() });
      m.addLayer({ id: "ap-drawing-line", type: "line", source: "ap-drawing", paint: { "line-color": "#f5c542", "line-width": 2, "line-dasharray": [2, 1] } });
      m.addLayer({ id: "ap-drawing-pts", type: "circle", source: "ap-drawing", filter: ["==", "$type", "Point"],
                   paint: { "circle-radius": 5, "circle-color": "#f5c542", "circle-stroke-color": "#2a2420", "circle-stroke-width": 1.5 } });
      drawTools(m);
    });
  }

  function drawTools(m) {
    var box = document.getElementById("ap-draw");
    if (!box || !csrf) return;
    var pick = document.getElementById("ap-draw-block");
    var start = document.getElementById("ap-draw-start"), undo = document.getElementById("ap-draw-undo");
    var done = document.getElementById("ap-draw-done"), cancel = document.getElementById("ap-draw-cancel");
    var note = document.getElementById("ap-move-note");
    box.hidden = false;

    function mode(on) {
      drawing = on ? [] : null;
      start.hidden = pick.disabled = on;
      undo.hidden = done.hidden = cancel.hidden = !on;
      m.getCanvas().style.cursor = on ? "crosshair" : "";
      m.getSource("ap-drawing").setData(drawnData());
      note.textContent = on ? "Tap each corner of " + pick.options[pick.selectedIndex].text.replace(" (drawn)", "") + " in turn, then Save outline." : "";
    }
    start.addEventListener("click", function () { mode(true); });
    cancel.addEventListener("click", function () { mode(false); });
    undo.addEventListener("click", function () { if (drawing) { drawing.pop(); m.getSource("ap-drawing").setData(drawnData()); } });
    m.on("click", function (e) {
      if (!drawing) return;
      drawing.push([+e.lngLat.lng.toFixed(6), +e.lngLat.lat.toFixed(6)]);
      m.getSource("ap-drawing").setData(drawnData());
    });
    done.addEventListener("click", function () {
      if (!drawing || drawing.length < 3) { note.textContent = "A block needs at least 3 corners."; return; }
      var id = pick.value, name = pick.options[pick.selectedIndex].text.replace(" (drawn)", ""), ring = drawing;
      note.textContent = "Saving " + name + "…";
      fetch("/blocks/" + encodeURIComponent(id) + "/shape", {
        method: "POST", credentials: "same-origin", headers: { Accept: "application/json" },
        body: new URLSearchParams({ csrf: csrf, shape: JSON.stringify(ring) }),
      }).then(function (r) {
        return r.json().then(function (j) { return { ok: r.ok, j: j }; });
      }).then(function (x) {
        if (!x.ok) { note.textContent = "Couldn't save: " + (x.j.error || "try again."); return; }
        shapes.features = shapes.features.filter(function (f) { return String(f.properties.id) !== String(id); });
        shapes.features.push({ type: "Feature", properties: { id: +id, name: name, acres: x.j.acres },
                               geometry: { type: "Polygon", coordinates: [ring.concat([ring[0]])] } });
        m.getSource("ap-blocks").setData(shapes);
        pick.options[pick.selectedIndex].text = name + " (drawn)";
        mode(false);
        note.textContent = "Saved " + name + ": about " + x.j.acres + " acres.";
      }).catch(function () { note.textContent = "Couldn't save: no connection."; });
    });
  }

  // Moving traps (people who manage the farm): pins can be dragged, and a trap with no place yet can be put
  // in the middle of the map and dragged from there. Each drop is saved at once.
  var csrf = el ? el.dataset.csrf : "";
  var moveBtn = document.getElementById("ap-move");
  var moveNote = document.getElementById("ap-move-note");
  var moving = false;

  function save(id, name, ll) {
    var li = list.querySelector('li[data-id="' + CSS.escape(id) + '"]');
    moveNote.textContent = "Saving " + name + "…";
    var body = new URLSearchParams({ csrf: csrf, lat: ll.lat.toFixed(5), lon: ll.lng.toFixed(5) });
    fetch("/traps/" + encodeURIComponent(id) + "/location", {
      method: "POST", body: body, credentials: "same-origin", headers: { Accept: "application/json" },
    }).then(function (r) {
      return r.json().then(function (j) { return { ok: r.ok, j: j }; });
    }).then(function (x) {
      if (!x.ok) { moveNote.textContent = "Couldn't save " + name + ": " + (x.j.error || "try again."); return; }
      moveNote.textContent = "Saved " + name + " at " + x.j.lat.toFixed(5) + ", " + x.j.lon.toFixed(5) + ".";
      if (li) { li.dataset.lat = x.j.lat; li.dataset.lon = x.j.lon; }
    }).catch(function () {
      moveNote.textContent = "Couldn't save " + name + ": no connection.";
    });
  }

  if (moveBtn && map && csrf) {
    moveBtn.hidden = false;
    var places = Array.prototype.slice.call(document.querySelectorAll(".ap-place"));
    moveBtn.addEventListener("click", function () {
      moving = !moving;
      moveBtn.setAttribute("aria-pressed", moving ? "true" : "false");
      moveBtn.lastChild.textContent = moving ? "Done moving" : "Move traps";
      Object.keys(markers).forEach(function (id) { markers[id].setDraggable(moving); });
      places.forEach(function (b) { b.hidden = !moving; });
      el.classList.toggle("moving", moving);
      clusterRedo();  // while moving, every pin shows on its own
      moveNote.textContent = moving ? "Drag a pin to where the trap hangs; it's saved when you let go." : "";
    });
    places.forEach(function (b) {
      b.addEventListener("click", function () {
        var li = b.closest("li");
        var id = li.dataset.id, name = li.dataset.name;
        var pin = node("button", "ap-pin st-none", "?");
        pin.type = "button";
        pin.setAttribute("aria-label", name);
        markers[id] = new maplibregl.Marker({ element: pin, draggable: true }).setLngLat(map.getCenter()).addTo(map);
        markers[id].on("dragend", function () { save(id, name, markers[id].getLngLat()); });
        save(id, name, map.getCenter());
        b.remove();
        el.scrollIntoView({ behavior: "smooth", block: "center" });
      });
    });
  }

  // Walking the orchard: the list sorted by the nearest trap, with how far each is.
  var btn = document.getElementById("ap-nearest");
  if (btn && navigator.geolocation) {
    btn.hidden = false;
    btn.addEventListener("click", function () {
      var note = document.getElementById("ap-nearest-note");
      note.hidden = false;
      note.textContent = "Finding where you are…";
      navigator.geolocation.getCurrentPosition(function (pos) {
        var lat = pos.coords.latitude, lon = pos.coords.longitude;
        var items = Array.prototype.slice.call(list.children);
        items.forEach(function (li) {
          if (!li.dataset.lat) { li.dataset.d = "Infinity"; return; }
          var dy = (parseFloat(li.dataset.lat) - lat) * 111320;
          var dx = (parseFloat(li.dataset.lon) - lon) * 111320 * Math.cos(lat * Math.PI / 180);
          var d = Math.sqrt(dx * dx + dy * dy);
          li.dataset.d = String(d);
          li.querySelector(".ap-dist").textContent = d < 1000 ? Math.round(d) + " m away." : (d / 1000).toFixed(1) + " km away.";
        });
        items.sort(function (a, b) { return parseFloat(a.dataset.d) - parseFloat(b.dataset.d); });
        items.forEach(function (li) { list.appendChild(li); });
        note.textContent = "Nearest first, from where you are now (±" + Math.round(pos.coords.accuracy) + " m).";
      }, function () {
        note.textContent = "Couldn't get your location. Your phone may need to allow it for this site.";
      }, { enableHighAccuracy: true, timeout: 15000 });
    });
  }
})();
