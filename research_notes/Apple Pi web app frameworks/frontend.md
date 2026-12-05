# Frontend approach for the Orchard Sentinel farmer web app (as of 4 Dec 2026)

Numbers in this file were gathered on 2026-12-04. Stars and push dates come from the GitHub API (`gh api repos/<repo>`). Versions and dates come from the npm registry (`npm view <pkg> dist-tags` / `time`). Gzipped sizes were measured by gzip -9 of the jsDelivr min builds. All of these are primary data, but they are not web pages. The URLs below point to each repo or npm page so the figures can be rechecked.

Context checked in the repo: `server/sentinel_server/templates/` has 11 Jinja templates and one `static/app.css`, with no JS libraries or `<script src>` includes (about 1,066 lines in total). Today's UI is plain server-rendered HTML with no front-end framework.

## Q1. Server-rendered + sprinkles vs SPA/meta-framework: which fits a small Python team, a Pi 5 host, and the interactive features?

### Takeaway
Hypermedia libraries (htmx 2.x, Alpine, Datastar, Unpoly) are mature and tiny, and they keep everything in Python/Jinja on the existing FastAPI server. SvelteKit 3 (stable since Oct 2026) is the strongest SPA-style option for a small team. The hard features (box editor, map, charts) are framework-agnostic JS libraries either way. They can be mounted as "islands" inside Jinja pages, so a hybrid is viable: Jinja + htmx 2 + Alpine for most pages, with vanilla or Svelte islands for the box editor and map.

### Cited findings: hypermedia / server-rendered
- **htmx**: npm `latest` = 2.0.11 (2026-09-22) and `next` = 4.0.2. htmx 2.0.0 shipped 2024-06-17 and 4.0.0 on 2026-08-28 (there is no 3). GitHub: 49,675 stars, pushed 2026-11-20. Measured gzip: 2.0.11 min = 16.9 KB, 4.0.2 min = 13.4 KB. — [npm htmx.org](https://www.npmjs.com/package/htmx.org); [GitHub](https://github.com/bigskysoftware/htmx)
- htmx 4 announcement: "htmx 2 will continue to be supported indefinitely". 2.x stays npm `latest` and 4.0 stays `next` "until some point in early 2027". Breaking changes: attribute inheritance is explicit (`:inherited`), events are renamed (`htmx:before:swap`), history re-fetches instead of using localStorage, XHR is replaced by `fetch()`, morph swaps are added, and there is an upgrade checker (`npx htmx.org@4.0.0 upgrade-check`). — [htmx 4.0.0 announcement](https://four.htmx.org/announcements/2026-08-28-htmx-4.0.0-is-released)
- **Alpine.js** 3.17.6 (2026-12-01): 32,059 stars, 19.9 KB gzip measured. — [npm alpinejs](https://www.npmjs.com/package/alpinejs); [GitHub](https://github.com/alpinejs/alpine)
- **Datastar** v1.0.5 (GitHub release 2026-11-09): 5,283 stars. 1.0 was a full rewrite with a non-profit foundation. Its model is "keep HTML on the server", with SSE patches. — [GitHub releases](https://github.com/starfederation/datastar/releases); [v1.0.0 notes](https://newreleases.io/project/github/starfederation/datastar/release/v1.0.0)
- **Unpoly** 3.15.0 (npm, Oct 2026; 3.0.0 was 2023-04-17): 2,794 stars, 61.0 KB gzip measured (heavier, because it includes layers/modals and form validation). — [npm unpoly](https://www.npmjs.com/package/unpoly); [GitHub](https://github.com/unpoly/unpoly)
- State of JS 2025 (13,002 respondents, Sep–Nov 2025): "no change in usage rankings apart from Alpine.js and HTMX switching places". Framework happiness is "in slight decline, but remarkably stable". React tops the pain-point list. — [State of JS 2025 front-end frameworks](https://2025.stateofjs.com/en-US/libraries/front-end-frameworks/); [InfoQ summary](https://www.infoq.com/news/2026/03/state-of-js-survey-2025)

### Cited findings: SPA / meta-frameworks
- **Svelte** 5.60.2 latest (5.0.0 released 2024-10-19): 90,227 stars. **SvelteKit** 3.5.0 latest (GitHub release 2026-12-04). 3.0.0 was published to npm on 2026-10-01, and 2.x is kept on the `version-2` tag (2.70.4). — [npm @sveltejs/kit](https://www.npmjs.com/package/@sveltejs/kit); [GitHub kit](https://github.com/sveltejs/kit)
- SvelteKit remote functions (type-safe client→server RPC) were experimental from 2.27 (npm 2025-07-31). The 3.0 RC treats them as equal to load functions. A cited benchmark found SvelteKit SSR HTML about 3x smaller than Next.js for an equivalent page. — [DevClass, 2026-08-20](https://devclass.com/devops/2026/08/20/sveltekit-3-puts-heat-on-nextjs-with-radical-approach-to-rpcs/5290688); [svelte.dev remote functions docs](https://svelte.dev/docs/kit/remote-functions)
- **React** 19.3.1 latest (19.3.0 on 2026-09-09): about 252.7k stars. **Next.js** 16.5.0 (2026-12-02; 16.0.0 on 2025-10-22): 143,969 stars. — [npm react](https://www.npmjs.com/package/react); [npm next](https://www.npmjs.com/package/next)
- **Vite** 8.4.1 (GitHub release 2026-12-02; 8.0.0 on 2026-03-12): 84,388 stars. — [GitHub vite](https://github.com/vitejs/vite)
- **Vue** 3.5.47 (3.6 in RC): 55,291 stars. **Nuxt** 4.7.1: 61,198 stars. — [npm vue](https://www.npmjs.com/package/vue); [npm nuxt](https://www.npmjs.com/package/nuxt)
- **SolidStart** 2.2.4: 5,930 stars. — [npm @solidjs/start](https://www.npmjs.com/package/@solidjs/start). A secondary source says Solid has had the top satisfaction for five years at about 10% usage. — [Strapi takeaways](https://strapi.io/blog/state-of-javascript-2025-key-takeaways) (I did not confirm this on the official site.)
- **Astro** 7.4.14 (7.0.0 on 2026-06-22): 64,498 stars. — [npm astro](https://www.npmjs.com/package/astro)

### Cited findings: interactive-feature libraries (work with any of the above)
- **Box editing**: Annotorious `@annotorious/openseadragon` 3.10.0 (Nov 2026; 879 stars) supports rectangle and polygon annotation on images, and needs OpenSeadragon 3+. OpenSeadragon (deep-zoom viewer) has 3,545 stars and was pushed 2026-12-03. — [Annotorious OSD docs](https://annotorious.github.io/getting-started/osd-plugin); [npm](https://www.npmjs.com/package/@annotorious/openseadragon); [OpenSeadragon GitHub](https://github.com/openseadragon/openseadragon)
- **Maps**: Leaflet 1.9.4 stable (2.0.0-beta.6 on the beta tag): 46,036 stars, 42.4 KB gzip measured for the JS. MapLibre GL JS 6.21.0: 12,250 stars (WebGL vector maps, built-in heatmap layer). — [npm leaflet](https://www.npmjs.com/package/leaflet); [npm maplibre-gl](https://www.npmjs.com/package/maplibre-gl)
- **Charts**: uPlot 1.6.32 at 22.0 KB gzip (10,698 stars). Chart.js 4.6.2 at 71.9 KB gzip. ECharts 6.1.0 at 368 KB gzip for the full build (67,871 stars). — [uPlot](https://github.com/leeoniya/uPlot); [npm chart.js](https://www.npmjs.com/package/chart.js); [ECharts](https://github.com/apache/echarts)

### Inferences
- With no existing JS, a Python-strong team, and a demo ~2 weeks away (mid-Dec), htmx 2.0.x (not 4, which is still `next`) + Alpine on the existing Jinja templates has the lowest risk. Nothing new to deploy on the Pi; 17 KB + 20 KB of JS.
- Box editing and maps are imperative canvas/WebGL widgets. In htmx-land they are "islands": a `<div>` plus a ~100–300-line JS module (Annotorious + OSD, Leaflet). Saving goes back to FastAPI as JSON or form posts. The SPA frameworks do not remove that work. They only wrap the same libraries.
- If the project continues as a product with much richer client state (offline edits, multi-trap dashboards), SvelteKit 3 with adapter-static (served by FastAPI) is the best upgrade path: smallest runtime, simplest syntax for Python people, shadcn-svelte for theming. React/Next has the biggest ecosystem but the most complexity, and Next's server features need a Node server.
- Datastar is technically attractive (SSE, real-time), but it has about 10x fewer stars than htmx and much less learning material. Unpoly is batteries-included but heavier and smaller in community.
- Leaflet beats MapLibre for a few dozen trap pins with an OSM raster basemap (simpler, no WebGL, works on old phones). A heatmap needs the `Leaflet.heat` plugin, or move to MapLibre if many traps are added.

### Gaps
- Datastar's gzip size could not be measured: the jsDelivr path guess failed.
- No independent benchmark of FastAPI+Jinja+htmx response times on a Pi 5 was found.
- Whether SvelteKit 3 remote functions are fully stable (rather than experimental) in 3.5.0 was not confirmed from the official changelog.

## Q2. How each pairs with FastAPI

### Takeaway
Hypermedia options need nothing beyond what exists: FastAPI returns `TemplateResponse` fragments. An SPA should be built to static files (SvelteKit adapter-static, or Vite + React/Vue) and served by FastAPI's `StaticFiles`, so the Pi runs no Node server. Types come from FastAPI's OpenAPI schema via Hey API or Orval.

### Cited findings
- FastAPI's official docs recommend generating TypeScript clients from the app's OpenAPI schema with Hey API (`@hey-api/openapi-ts`). Output goes to `./src/client`, and there are client plugins for fetch/axios/Next/Nuxt. — [FastAPI: Generating SDKs](https://fastapi.tiangolo.com/advanced/generate-clients/)
- `@hey-api/openapi-ts` 0.99.0 is latest (npm last modified 2026-09-30) and is still pre-1.0. The maintainers say to pin an exact version. GitHub `hey-api/hey-api`: 5,616 stars. — [npm](https://www.npmjs.com/package/@hey-api/openapi-ts); [GitHub](https://github.com/hey-api/openapi-ts)
- Orval 8.51.0 (npm, 2026-11-30): 6,675 stars. It generates fetch/axios clients plus TanStack Query hooks and Zod schemas. — [npm orval](https://www.npmjs.com/package/orval); [GitHub](https://github.com/orval-labs/orval)
- A PyPI `openapi-ts` wrapper can call the generator from Python (`generate_client(app.openapi(), ...)`). — [PyPI openapi-ts](https://pypi.org/project/openapi-ts)

### Inferences
- Static SPA + FastAPI means one process and one origin, so cookie session auth works without CORS. A Next.js/Nuxt/SvelteKit node-adapter SSR server means a second process on the Pi, plus a proxy and auth sharing.
- With SvelteKit, using remote functions or `+page.server.ts` would duplicate the FastAPI backend in TypeScript. Use client-side fetch to FastAPI instead.
- Pick Hey API if following the FastAPI docs. Pick Orval if using TanStack Query.

### Gaps
- No measured build or serve figures for SvelteKit on a Pi 5 (building on the Mac and rsyncing `build/` sidesteps this).

## Q3. PWA vs native vs Capacitor/Expo wrapper; iOS web push; what competitors ship

### Takeaway
A home-screen PWA can now do web push on iOS (16.4+, installed only; Declarative Web Push from 18.4). iOS 26 opens every home-screen site as a web app by default. Still missing on iOS: an install prompt and background sync. All competitors with evidence ship native store apps. Capacitor 9 (Nov 2026) can wrap the same web build if store presence or reliable push is needed later.

### Cited findings
- iOS/iPadOS 16.4 added Web Push for Home Screen web apps. The permission request must come from a user gesture. — [WebKit blog: Web Push for Web Apps on iOS and iPadOS](https://webkit.org/blog/13878/web-push-for-web-apps-on-ios-and-ipados/)
- Declarative Web Push (no service worker needed to show the notification) was announced at WWDC25. Support is listed from iOS 18.4, installed apps only. — [WebKit: Meet Declarative Web Push](https://webkit.org/?p=16535); [WWDC25 session 235](https://developer.apple.com/videos/play/wwdc2025/235); [Progressier](https://progressier.com/pwa-capabilities/declarative-web-push)
- firt.dev iOS PWA notes (updated 13 Oct 2026):
  - Web Push and App Badging: iOS 16.4, installed only. Push is not available in Safari tabs or other browsers.
  - Declarative Web Push: iOS 18.4.
  - Persistent storage: iOS 15.2. Storage quota API: iOS 17.
  - `beforeinstallprompt` / install banner: not supported.
  - getUserMedia (camera): iOS 13.
  - Background Sync, Periodic Background Sync, Background Fetch: not supported.
  - iOS/iPadOS 26: every site added to the Home Screen opens as a web app by default.

  — [firt.dev PWA iOS notes](https://firt.dev/notes/pwa-ios/); [OneSignal iOS web push docs](https://documentation.onesignal.com/docs/web-push-for-ios)
- Offline tooling: vite-plugin-pwa 2.0.0 (Oct 2026; 4,320 stars), Workbox (13,072 stars, pushed 2026-12-03), Serwist 9.6.0 (Nov 2026). — [npm vite-plugin-pwa](https://www.npmjs.com/package/vite-plugin-pwa); [Workbox](https://github.com/GoogleChrome/workbox); [npm serwist](https://www.npmjs.com/package/serwist)
- Capacitor 9.0.0 was released 2026-11-30 (npm). GitHub: 17,220 stars. — [npm @capacitor/core](https://www.npmjs.com/package/@capacitor/core); [GitHub](https://github.com/ionic-team/capacitor)
- **Competitors**:
  - **Trapview**: native iOS app by EFOS d.o.o. (iOS 13+). It has a map of traps and pest status, weather and pest-stage forecasts, Bluetooth setup of new traps, and push/SMS notifications. — [App Store: Trapview](https://apps.apple.com/app/id963087576)
  - **Semios**: replaced its app with the native "Semios Hub" (same logins). — [App Store: Semios Hub](https://apps.apple.com/us/app/-/id6444663759); [Semios: Welcome to Hub](https://info.semios.com/en/welcome-to-hub)
  - **DTN Smart Trap**: counts and photos are viewed in the "DTN AP" mobile app or on a computer. Traps are added in the AP mobile app. — [DTN Smart Trap](https://www.dtn.com/agriculture/producer/smart-trap/); [DTN Smart Trap FAQ](https://aphelp.dtn.com/?p=978)

### Inferences
- For the December demo: a PWA (manifest + service worker caching the shell and last-viewed data) installed to the home screen gives an app icon, offline viewing, and push on iOS 16.4+/Android. The cost is that farmers must "Add to Home Screen" manually on iOS (no prompt), so show an in-app instruction card.
- Competitors ship native apps, but this is a feature gap, not a blocker. If the product continues, wrap the same static build in Capacitor (works with any framework, including a Jinja/htmx site loaded remotely, though Apple's review may reject thin web wrappers). That gets store presence, APNs/FCM push and Bluetooth (Trapview-style trap setup).
- Expo/React Native only makes sense if the team commits to React. It is a separate codebase from the web app.
- With no background sync on iOS, offline edits (e.g. box corrections made in the orchard) need a "pending changes" queue flushed when the app is reopened online. Hypermedia-only apps handle offline poorly. A cached read-only view is realistic, offline editing is not.

### Gaps
- EU (DMA) status of home-screen web apps: firt.dev does not cover it. My background knowledge is that Apple briefly removed standalone PWAs in the EU in the iOS 17.4 betas (Feb 2024) and reversed this before release. This is NOT verified in this session, so confirm it before citing. It is low relevance for US orchards.
- CropVue: no app listing or info found.
- Whether DTN AP is native or a wrapped web app was not determined. No Android Play Store listings were checked.

## Q4. UI component kits that allow custom theming (to keep the cream/brown serif design system)

### Takeaway
The existing CSS-token design system argues against adopting a heavy look-and-feel kit. A classless or minimal base (Pico, or the team's own CSS) works with Jinja/htmx. If moving to an SPA, use headless or copy-in components (shadcn-svelte/Bits UI, shadcn/ui/Radix) or Web Awesome (framework-agnostic web components). They map onto CSS variables, so the palette is kept.

### Cited findings
- **Tailwind CSS** 4.3.5 (GitHub release 2026-11-06): 99,137 stars. — [GitHub tailwindcss](https://github.com/tailwindlabs/tailwindcss)
- **shadcn/ui**: 129,963 stars. It moved to Tailwind v4 in Feb 2025. — [GitHub](https://github.com/shadcn-ui/ui); [changelog](https://ui.shadcn.com/docs/changelog/2025-02-tailwind-v4)
- **shadcn-svelte**: 9,275 stars, pushed 2026-11-30. Latest expects Svelte 5 + Tailwind v4 (changelog May 2025). Built on Bits UI (2.22.0, 3,693 stars). — [shadcn-svelte migration](https://shadcn-svelte.com/docs/migration); [changelog](https://shadcn-svelte.com/docs/changelog/2025-05-tailwind-v4); [npm bits-ui](https://www.npmjs.com/package/bits-ui)
- **daisyUI** 5.8.3 (Nov 2026): 43,113 stars. A Tailwind plugin with theme variables; works with plain HTML/Jinja. — [npm daisyui](https://www.npmjs.com/package/daisyui); [GitHub](https://github.com/saadeghi/daisyui)
- **Pico CSS** 2.1.1. The last npm publish was 2025-03-15, but the repo was pushed 2026-10-04 (16,794 stars). The release cadence is slow, so flag it as aging. — [npm @picocss/pico](https://www.npmjs.com/package/@picocss/pico); [GitHub](https://github.com/picocss/pico)
- **Web Awesome** (Shoelace successor) 3.15.0 (GitHub release 2026-11-17): 1,421 stars in the new repo. Web components, so it works in Jinja, htmx and any framework. — [GitHub webawesome](https://github.com/shoelace-style/webawesome); [npm](https://www.npmjs.com/package/@awesome.me/webawesome)

### Inferences
- For Jinja/htmx: keep `app.css` tokens. Optionally add Web Awesome for dialogs, drawers, tabs and date pickers (styled via CSS custom properties), or daisyUI if the team wants Tailwind. Pico is aging.
- For SvelteKit: shadcn-svelte copies component source into the repo, so the cream/espresso tokens and serif type go into its CSS variables directly.

### Gaps
- Web Awesome's split between free and Pro components (some are paid) was not verified in this session. Check that the needed components are in the free tier.

## Q5. Accessibility and sunlight/outdoor readability

### Takeaway
Bright sun washes out low-contrast UI. Use high-contrast text (meet or exceed WCAG minimums), avoid light-grey and pastel text and low-opacity overlays, use large touch targets, and test outdoors. No farm-app-specific sunlight study was found.

### Cited findings
- Google's Android accessibility help says sufficient colour contrast "helps all users" in "extreme lighting conditions" such as direct sunlight, and recommends W3C contrast ratios and a high-contrast option. — [Google Android accessibility: Color contrast](https://support.google.com/accessibility/android/answer/7158390)
- ServiceNow Horizon mobile guidance on contrast for native mobile. — [Horizon: contrast](https://horizon.servicenow.com/native-mobile/foundations/accessibility/contrast)
- Microsoft light-aware UI examples show indoor-styled content becoming unusable outdoors, while an outdoor variant stays legible (old MSDN, pre-2015, flagged as dated). — [MSDN light-aware UI](https://msdn.microsoft.com/zh-cn/library/windows/desktop/dd318924(v=vs.85).aspx)
- GSMA AgriTech UX Design Guidebook (Oct 2025) covers UX for digital agriculture tools (low-income-market focus). — [GSMA guidebook PDF](https://www.gsma.com/solutions-and-impact/connectivity-for-good/mobile-for-development/wp-content/uploads/2025/10/AgriTech-UX-Design-Guidebook.pdf)
- A 2024 AgriEngineering usability study of a farm machinery app (9 participants) aimed at HMI guidelines for agriculture. — [AgriEngineering 2024](https://mdpi.com/2624-7402/6/2/95)

### Inferences
- The cream/brown palette is fine if body text is dark espresso on cream at high contrast (aim at or above 7:1, WCAG AAA). Avoid muted brown-on-tan for data labels, chart lines and detection-box strokes. Consider an "outdoor/high-contrast" toggle, and thick, saturated box outlines with labels in the liner viewer.
- Use large tap targets for gloved or wet hands, show offline state and last-sync time clearly, and keep pages light for weak signal. Server-rendered HTML plus a ~40 KB JS baseline suits this.

### Gaps
- There is no empirical study of outdoor readability for agricultural web apps specifically. The guidance above is general mobile accessibility.
