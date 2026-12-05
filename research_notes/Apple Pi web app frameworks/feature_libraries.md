# Free/open-source libraries for Orchard Sentinel dashboard features (researched 2026-12-04)

Scope: one or two libraries per dashboard feature (map, liner-photo box editor, charts, tables and export, weather and degree-day data) for a farmer-facing web app served by FastAPI on a Pi 5 that must work on phones. Budget: about 17 search/fetch calls. Items marked "(prior knowledge, unverified)" were not checked against a source in this session. Treat them as leads, not facts.

## Maps: engine, basemap/satellite tiles, heatmaps, polygon drawing

### Takeaway
MapLibre GL JS (v6.x, actively released) with Terra Draw (official MapLibre adapter) for drawing block polygons is the strongest free stack. Use OpenFreeMap for the free no-key vector basemap. Leaflet 2.0 is still in beta (beta 4, Nov 2026), so Leaflet 1.9 plus Leaflet-Geoman Free (MIT) is the low-risk alternative. Free *satellite* imagery is the weak link: Esri World Imagery is free only under conditions, and MapTiler/Stadia free tiers are non-commercial only.

### Cited Findings
- **Leaflet 2.0 is not stable yet.** The leafletjs.com homepage announces "Leaflet 2.0 beta 4" on Nov 12, 2026. The first alpha shipped 2025-05-18, and a plugin maintainer notice had targeted stable for November 2025, which slipped — [leafletjs.com](https://leafletjs.com/); [Leaflet 2.0 alpha blog](https://leafletjs.com/2025/05/18/leaflet-2.0.0-alpha.html); [Leaflet.VectorTileLayer issue](https://gitlab.com/jkuebart/Leaflet.VectorTileLayer/-/issues/26)
- **Leaflet 2.0 breaks plugins.** It targets Baseline 2022 browsers (Safari 15.4+) and drops IE. Mouse events become pointer events, and the factory functions (`L.map()`) are replaced by class constructors. Existing 1.x plugins (Geoman, heatmap) therefore need ports — [Leaflet 2.0 MIGRATION.md (beta.5)](https://unpkg.com/leaflet@2.0.0-beta.5/MIGRATION.md)
- **Leaflet 2.0 betas add features.** Beta 2 added a built-in fullscreen control. Beta 3 made adding and removing event listeners much faster on busy maps — [newreleases.io beta.2](https://newreleases.io/project/npm/leaflet/release/2.0.0-beta.2); [beta.3](https://newreleases.io/project/npm/leaflet/release/2.0.0-beta.3)
- **MapLibre GL JS is actively released.** The latest release is v6.21.0, dated 04 Dec, which is today. The releases page lists v6.13–v6.21 and v5.24.1. The 5.0 release was announced in Dec 2024 — [GitHub releases](https://github.com/maplibre/maplibre-gl-js/releases); [MapLibre newsletter Dec 2024](https://maplibre.org/news/2025-01-05-maplibre-newsletter-december-2024/)
- **Terra Draw supports MapLibre.** MapLibre's own docs include a "draw geometries with Terra Draw" example. `terra-draw-maplibre-gl-adapter` lists support for MapLibre v4/5 — [MapLibre example](https://maplibre.org/maplibre-gl-js/docs/examples/draw-geometries-with-terra-draw/); [adapter README](https://unpkg.com/terra-draw-maplibre-gl-adapter@1.1.2/README.md)
- **maplibre-gl-terradraw is a ready-made control.** This community plugin wraps Terra Draw as a MapLibre control. Its FOSS4G 2025 talk calls it an alternative to mapbox-gl-draw, which is "no longer actively maintained" — [FOSS4G Europe 2025 talk](https://talks.osgeo.org/foss4g-europe-2025/talk/UTUW8Z/); [@watergis/maplibre-gl-terradraw README](https://unpkg.com/@watergis/maplibre-gl-terradraw@1.13.2/README.md)
- **Leaflet-Geoman Free is MIT-licensed.** It draws Polygon, Rectangle, Line, Marker, Circle and Cut, and supports `snappable`. Features marked ⭐ in the docs are Pro-only. The MapLibre sibling `@geoman-io/maplibre-geoman-free` is also MIT, but its Pro edition is closed source and commercial — [npm leaflet-geoman-free](https://npmjs.com/package/@geoman-io/leaflet-geoman-free); [README 2.20.4](https://unpkg.com/@geoman-io/leaflet-geoman-free@2.20.4/README.md); [licenses.dev](https://licenses.dev/npm/%40geoman-io%2Fleaflet-geoman-free/2.18.3); [npm maplibre-geoman-free](https://www.npmjs.com/package/@geoman-io/maplibre-geoman-free)
- **OpenFreeMap: free vector basemap, no satellite.**
  - The public instance is free with "no limits on the number of map views or requests", no API key, no registration and no cookies. The project is MIT; the data is OpenStreetMap with the OpenMapTiles schema.
  - Attribution is required; MapLibre adds it automatically.
  - Styles: Positron, Bright, Liberty, Dark, Fiord, 3D.
  - Weekly planet downloads come as Btrfs, MBTiles and PMTiles, so it can be self-hosted.
  - There is no satellite imagery.
  — [openfreemap.org](https://openfreemap.org/)
- **Esri World Imagery is free only under conditions.**
  - Esri's basemap terms summary requires attribution to Esri and its data providers, and bans systematic tile harvesting and tile redistribution.
  - Use without Esri software requires an ArcGIS Online subscription.
  - Esri decides whether a use counts as free "Noncommercial" or as commercial.
  — [Esri TOU summary PDF](https://www.esri.com/content/dam/arcgisonline/docs/tou_summary.pdf); [Esri web site and service terms](https://esri.com/en-us/legal/terms/web-site-service); [OSM wiki: Esri](https://wiki.openstreetmap.org/wiki/Esri)
- **Stadia Maps free tier: non-commercial only.** It gives 200,000 credits/month and returns HTTP 429 when the credits run out. The Starter plan is $20/month for 1M credits. I could not confirm whether satellite tiles are on the free tier — [Stadia: what does a free map API cost](https://stadiamaps.com/learn/what-does-a-free-map-api-cost/); [geoapify comparison](https://www.geoapify.com/free-maps-api/)
- **MapTiler Cloud free plan: personal or non-commercial only, and it pauses at its limit.** Third-party sources disagree on the allowance (100k map loads vs 5,000 sessions plus 100k requests). Flex is $30/month — [geoapify comparison](https://www.geoapify.com/free-maps-api/); [startupperks](https://startupperks.co/best/free-maps-apis)

### Inferences
- **Recommended map engine: MapLibre GL JS + Terra Draw.**
  - MapLibre is WebGL with native touch gestures, and it has a built-in `heatmap` layer type for interpolated pressure maps, so no plugin is needed (prior knowledge, unverified).
  - Terra Draw is framework-agnostic, works across map engines, and is the drawing tool MapLibre documents.
  - Colour trap pins by pressure with a circle layer and data-driven styling.
- **Leaflet alternative: stay on Leaflet 1.9.4 until 2.0 is stable.** Use Leaflet-Geoman Free for polygons and `Leaflet.heat` for heatmaps (prior knowledge, unverified: Leaflet.heat is small, BSD-2, but long unmaintained). Leaflet 1.x is about 42 KB gzipped, versus MapLibre's roughly 200+ KB gzipped (prior knowledge, unverified).
- **OpenLayers and deck.gl are overkill here.** OpenLayers (BSD-2) is powerful but heavier and more GIS-oriented. deck.gl (MIT) is for very large data overlays; tens of traps don't need it. Both are prior knowledge, unverified this session.
- **Satellite imagery for a capstone.** Use Esri World Imagery with attribution, and classify the project as non-commercial academic use. Note the licence risk if it ever becomes commercial.
- **USDA NAIP as the public-domain fallback.** NAIP aerial imagery (public domain, 0.6–1 m, re-flown on a multi-year cycle per state) can be self-hosted as Cloud-Optimised GeoTIFF or PMTiles tiles for NY orchards only. That makes it fully free and redistributable (prior knowledge, unverified).
- **Protomaps PMTiles.** Lets you self-host a NY-only vector extract as one static file served by FastAPI with HTTP range requests. This fits a Pi well and removes the third-party dependency (prior knowledge, unverified: Protomaps basemap tooling is BSD-3 and the data ODbL).

### Gaps
- No primary-source check this session of: Esri's current World Imagery page (Esri moved developer access to "ArcGIS Location Platform" with API keys, so key-less use may be restricted), Protomaps licensing, NAIP tile services, deck.gl or OpenLayers versions, or bundle sizes.
- I could not confirm whether the Stadia or MapTiler free tiers include satellite imagery, or MapTiler's exact current quotas (sources conflict).
- I did not confirm whether Terra Draw's adapter officially lists MapLibre v6 (the README checked says v4/5).

## Image box annotation on the liner photo (zoom/pan, add/move/delete/relabel boxes on touch)

### Takeaway
Annotorious v3 (`@annotorious/openseadragon`) on OpenSeadragon is the closest off-the-shelf fit. It is framework-agnostic with a React wrapper, supports rectangle and polygon tools, has explicit touch handling (drag to create, larger corner-handle hit areas), and OpenSeadragon gives deep zoom and pinch. Konva (react-konva) is the fallback if full control is wanted, but pinch zoom and touch gestures must be wired up by hand.

### Cited Findings
- **Annotorious releases.** The latest is 3.4.0 (27 May; new tool style, polygon point add/remove). 3.1.0 added React 19 support. 3.0.21 switched OSD rendering to `pixi.js-legacy` "for compatibility with non-WebGL devices" — [Annotorious releases](https://github.com/annotorious/annotorious/releases)
- **Touch behaviour.** On touch devices an annotation starts with a drag gesture; on desktop a single click starts one — [Annotorious getting started](https://annotorious.dev/getting-started); [OSD plugin guide](https://annotorious.github.io/getting-started/osd-plugin)
- **Larger touch targets.** Release notes list "Corner handles now have (invisible) buffer space around them, making them easier to grab on touch devices (#355)" and more robust touch selection — [Annotorious releases](https://www.github.com/annotorious/annotorious/releases)
- **Package and requirements.** Install with `npm install @annotorious/openseadragon`; it requires OpenSeadragon 3+ — [OSD plugin API docs](https://annotorious.github.io/api-docs/osd-plugin)
- **OpenSeadragon touch fix.** OSD fixed MouseTracker touch contact points going out of sync on fast repeated swipes — [OpenSeadragon releases](https://www.github.com/openseadragon/openseadragon/releases)
- **Annotorious mobile claim.** A university software registry says Annotorious works on desktop and mobile and supports touch — [CCEH Köln research software](https://research-software.cceh.uni-koeln.de/software/annotorious)
- **Konva touch support is manual.**
  - The official "Multi-touch scale Stage" demo pinch-zooms the whole stage.
  - Konva supports only basic touchstart/touchmove/touchend events; gestures must be built manually.
  - `Konva.Transformer` gives resize/rotate handles.
  - To keep handles a constant size while zoomed, use `tr.anchorSize(10 / stage.scaleX())`.
  - Snapping and multi-select bounding boxes are yours to build.
  — [Konva multi-touch stage](https://konvajs.org/docs/sandbox/Multi-touch_Scale_Stage.html); [Konva mobile events](https://konvajs.org/docs/events/Mobile_Events.html); [Konva gestures](https://konvajs.org/docs/sandbox/Gestures.html); [constant-size handles](https://konvajs.org/docs/sandbox/Constant_Screen_Size.html); [react-konva Transformer](https://konvajs.org/docs/react/Transformer.html)
- **Konva is current.** Version 10.9.1 is on unpkg — [konva README 10.9.1](https://unpkg.com/konva@10.9.1/README.md)

### Inferences
- **Primary recommendation: Annotorious v3 + OpenSeadragon.**
  - It covers the competitor UX (zoom into the liner, tap a moth box, change its class, drag corners, delete) with the least custom code.
  - Annotations use the W3C Web Annotation model, so they convert easily to and from the server's box JSON.
  - Relabelling needs a small custom popup (an `ImageAnnotationPopup` exists in the React package, per the releases page).
  - For a single liner photo (not gigapixel), OSD's "simple image" tile source avoids building DZI tiles.
- **Fallback: Konva or react-konva.** Use it if the team wants pixel-level control or React-only code. It costs roughly 1–2 days of custom gesture code (pinch zoom, pan versus draw mode, handle hit size).
- **Not recommended.**
  - Fabric.js: canvas editor, heavier, weak multi-touch (prior knowledge).
  - Label Studio frontend and CVAT: full labelling apps that are heavy to embed and not designed for a farmer's phone. Better suited to the team's own `ml/label_site` labelling than to the farmer dashboard (prior knowledge, unverified).
  - Excalidraw: a whiteboard, not image annotation.
- **Licences.** Annotorious is BSD-3 and OpenSeadragon BSD-3; Konva is MIT (prior knowledge, unverified this session; the releases page did not state a licence).

### Gaps
- The Annotorious release year shown on GitHub was missing (day/month only); 3.4.0 is presumed 2026.
- I found no independent report of Annotorious pinch zoom combined with box editing on iOS Safari. It needs a hands-on test on a real phone.
- Fabric.js, Label Studio and CVAT were not checked this session.

## Charts: catch bars + temperature bands + degree-day curves + spray windows, mobile

### Takeaway
Apache ECharts (Apache-2.0, v6.x) is the best single choice. It has native dual y-axes, `markArea` bands for spray windows and biofix ranges, `markLine` for biofix/DD thresholds, `dataZoom` with touch pinch, and date-range presets are easy to build. uPlot (MIT, ~45 KB) is the lightweight option for dense sensor time series but needs plugins for bands and annotations. Chart.js 4 plus the annotation plugin is the middle ground.

### Cited Findings
- **ECharts versions.** 6.0 shipped with a new default theme and adds `z`/`z2` options on markPoint, markLine and markArea; a 6.1.0 release exists on Apache mirrors — [ECharts 6 features](https://echarts.apache.org/handbook/en/basics/release-note/v6-feature); [6.0.0 RELEASE_NOTE](https://mirrors.huaweicloud.com/repository/apache/echarts/6.0.0/RELEASE_NOTE.txt); [6.1.0 RELEASE_NOTE](https://apache.cs.utah.edu/echarts/6.1.0/RELEASE_NOTE.txt)
- **markArea test page.** An ECharts test page shows markArea with both xAxis and yAxis ranges — [ECharts markArea test](https://appsheet-third-party.googlesource.com/echarts/+/refs/heads/main/test/bar-markArea.html)
- **ECharts docs PR.** It documents an option for whether markers count toward the axis extent — [echarts-doc PR #481](https://github.com/apache/echarts-doc/pull/481/files)
- **Size comparison (TanStack 2026).** TanStack's controlled 2026 comparison measured ECharts at 153–173 KiB versus Chart.js at 45–58 KiB for its test charts, and notes that this is not a runtime-speed ranking — [TanStack charts comparison](https://tanstack.com/charts/latest/docs/comparison)
- **uPlot.** It describes itself as "a small (~45 KB min), fast chart for time series, lines, areas, ohlc & bars (MIT Licensed)". Its self-reported benchmark shows much lower CPU and memory than Chart.js and ECharts on 166k points (older versions) — [npm uplot](https://npmjs.com/package/uplot); [uPlot repo/benchmarks](https://leeoniya.github.io/uPlot)
- **uPlot in practice.** A practitioner write-up covers the tradeoff: very fast, but a low-level API — [cprimozic notes on uPlot](https://cprimozic.net/notes/posts/my-thoughts-on-the-uplot-charting-library/)

### Inferences
- **Recommended: ECharts**, used through its own API (framework-agnostic; `echarts-for-react` or `vue-echarts` wrappers exist).
  - One `option` can draw daily catch bars on the left axis and the degree-day accumulation line on the right axis.
  - The same option can draw a % flight / egg-hatch curve, temperature as a min/max band (stacked area), and spray windows as `markArea` with labels.
  - `dataZoom` (inside type) handles pinch and drag on phones, and the chart can render with the SVG renderer for crisp mobile output.
  - Tree-shake with `echarts/core` to cut the bundle.
- **Alternative: Chart.js 4 + chartjs-plugin-annotation** (both MIT), if bundle size matters more (prior knowledge, unverified).
- **Others.**
  - Observable Plot (ISC): concise and good for static report charts, but weaker built-in interaction.
  - Plotly.js (MIT): heavy (~1 MB+).
  - Recharts: React-only.
  - Vega-Lite (BSD-3): declarative, larger runtime.
  - Unovis (Apache-2.0) and LayerChart (Svelte): niche.
  All prior knowledge, unverified this session.

### Gaps
- No exact current ECharts or Chart.js version numbers or gzip sizes from npm were confirmed this session. There is also no independent 2026 benchmark that includes uPlot.

## Tables and export (Excel/CSV/PDF reports)

### Takeaway
On the client, Tabulator (MIT) gives free xlsx export (via SheetJS) and PDF export (via jsPDF + AutoTable). AG Grid Community restricts Excel export to Enterprise, and TanStack Table is headless (you write the UI). Better still, generate Excel and PDF server-side in Python, so the Pi produces identical files for phone users: XlsxWriter or openpyxl for .xlsx, and WeasyPrint (HTML/CSS → PDF) or Typst for reports.

### Cited Findings
- **AG Grid export limits.** Excel (xlsx) export is Enterprise-only in AG Grid. Community supports CSV export through the API, but not the context-menu option — [AG Grid Excel export docs](https://www.ag-grid.com/react-data-grid/excel-export.md); [AG Grid CSV export docs](https://www.ag-grid.com/javascript-data-grid/csv-export.md); [ag-grid repo](https://github.com/ag-grid/ag-grid)
- **Tabulator's download module.** It supports csv/json/html, xlsx (needs the SheetJS library) and pdf (needs jsPDF + the jsPDF-AutoTable plugin). Tabulator 6.x passes these through a `dependencies` table option (`XLSX`, `jspdf` keys). It also supports `sheetName` and multiple tables in one workbook via `sheets` — [Tabulator 6.4 dependencies](https://tabulator.info/docs/6.4/dependencies); [Tabulator download docs](https://www.tabulator.info/docs/5.3/download)

### Inferences
- **Client table: Tabulator** (framework-agnostic, built-in responsive collapse mode for phones, which is prior knowledge, unverified).
- **Alternative: TanStack Table** (MIT, headless) if the UI is React/Svelte/Vue and the team wants full styling control. Pair it with server-side export.
- **Server Excel.** XlsxWriter (BSD-2) is the fastest for writing new files and makes native Excel charts. openpyxl (MIT) reads and writes. Python's stdlib `csv` covers CSV. All prior knowledge, unverified.
- **Server PDF.**
  - WeasyPrint (BSD-3) renders the same Jinja/HTML/CSS as the dashboard into PDF. It needs the Pango system libraries on the Pi.
  - Typst (Apache-2.0; Python binding `typst`) compiles quickly from a template and has small dependencies.
  - Embed charts as SVG: ECharts has a server-side SVG render, or use matplotlib.
  All prior knowledge, unverified.
- **SheetJS licensing.** Check it: the npm registry copy is stale, and current builds are distributed from the SheetJS CDN under Apache-2.0 (prior knowledge, unverified).

### Gaps
- Not verified this session: current versions and licences of Tabulator, TanStack Table, XlsxWriter, openpyxl, WeasyPrint and Typst, and AG Grid Community's MIT licence.

## Weather and degree-day data for New York (NEWA, Open-Meteo, NWS)

### Takeaway
NWS api.weather.gov (public domain, no key, a User-Agent is required) suits forecasts. ACIS web services (free, JSON, run by the Regional Climate Centers, including Cornell's NRCC) suit observed station temperatures and degree-day inputs. Open-Meteo is excellent but free only for non-commercial use (<10k calls/day, CC BY 4.0), which fits a capstone. I found no documented public NEWA API; NEWA's DD formulas (simple average or Baskerville-Emin) should be replicated server-side.

### Cited Findings
- **Open-Meteo free tier.** Limits are under 10,000 calls/day, 5,000/hour and 600/minute (300k/month), counted per IP and application. Data is CC BY 4.0.
  - Non-commercial examples include "Public research at public institutions" and "Educational content".
  - Sites or apps with subscriptions or ads count as commercial and need a paid plan (Standard 1M/month and up).
  - It also offers a Historical Weather API.
  — [Open-Meteo terms](https://open-meteo.com/en/terms)
- **NWS API.** The rate limit "is not public information, but allows a generous amount for typical use". Requests over it error and can be retried (usually within 5 s). A User-Agent with app and contact is requested — [NWS API docs](https://www.weather.gov/documentation/services-web-API)
- **NWS data licence.** NWS web information is public domain and "may be used without charge for any lawful purpose" (do not claim it as your own) — [NWS disclaimer](https://www.weather.gov/disclaimer)
- **ACIS web services.** They are free of charge, with StnMeta/StnData/MultiStnData/GridData calls returning JSON or CSV. Networks include COOP, WBAN, GHCN and CoCoRaHS, updated hourly. Docs are at rcc-acis.org, and there is a query builder at builder.rcc-acis.org — [Siphon ACIS docs](https://unidata.github.io/siphon/dev/examples/acis/index.html); [NRCC ACIS training](https://www.nrcc.cornell.edu/workshops/acis_training/acis_training.html); [pvlib get_acis_station_data](https://pvlib-python.readthedocs.io/en/latest/reference/generated/pvlib.iotools.get_acis_station_data.html)
- **NEWA.** NEWA (Cornell IPM + NRCC + Cornell) offers simple-average or Baskerville-Emin (BE) degree days on its Degree Day Calculator and All Weather Data Query pages. It directs tool and station questions to its Help Desk — [NEWA about degree days](https://newa.cornell.edu/about-degree-days)

### Inferences
- **Suggested data stack.**
  - Observed daily max/min from the nearest ACIS station (or NEWA station data, if NEWA grants access).
  - Forecast from NWS gridpoints (public domain, 7-day).
  - Open-Meteo as a gridded gap-filler and forecast backup under its non-commercial terms. If the app ever sells subscriptions it must pay, or drop Open-Meteo.
- **Degree days.** Compute them in Python with both the simple and BE methods, so numbers match NEWA's CM/OFM/OBLR models. The trap's own temperature sensor (see the trap air sensors memory) could also feed DD.
- **Contact NEWA.** Email the NEWA Help Desk for programmatic access. Cornell affiliation may help.

### Gaps
- I found no documented public NEWA API or terms. Whether NEWA station data (many stations are grower-owned Onset/Rainwise units) appears in ACIS is unconfirmed.
- I did not fetch rcc-acis.org's own terms page.
