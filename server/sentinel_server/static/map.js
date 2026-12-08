// The trap map (templates/map.html). Pins are built with textContent only: trap names come from people.
(function () {
  "use strict";
  var el = document.getElementById("ap-map");
  var list = document.getElementById("ap-map-list");
  var pins = JSON.parse(document.getElementById("ap-pins").textContent);
  var show = el ? el.dataset.show : "d7";
  var markers = {};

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
      var map = new maplibregl.Map({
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
        bounds.extend([p.lon, p.lat]);
      });
      if (pins.length > 1) map.fitBounds(bounds, { padding: 60, maxZoom: 18, duration: 0 });
      map.on("error", function (e) { if (!map.isStyleLoaded() && e && e.error) fail(); });
    } catch (err) {
      fail();
    }
  } else {
    fail();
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
