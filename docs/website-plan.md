# The Apple Pi website: what exists and what gets built

The plan for turning the team dashboard into a website growers log in to, on a phone or a computer.
Written Dec 4 2026. Each stage below is one pull request that passes `make check` and can be deployed
by itself. Tick a stage off here when it merges.

Sources for the features: `docs/competitor-apps.md` and `docs/commercial-trap-cameras.md` (Trapview,
Semios, iSCOUT, DTN, FarmSense and others), `docs/cornell-ipm-delta-traps.md` and
`docs/delta-trap-data-catalog.md` (what Cornell and NEWA say a delta trap record needs). Those four
files are on their own branches until their pull requests merge. The look comes from the Apple Pi design
system v2 (palette v3, locked Dec 4 2026).

## What exists today

| Part | What it is | Where |
|---|---|---|
| Camera | ESP32-S3 in the trap, wakes on a timer, sends a JPEG and its temperature, battery and signal to the hub | `device/esp32-node/` |
| Hub | Raspberry Pi with no camera (`apple-pi-hub`); takes photos from cameras in Wi-Fi range and forwards them; pairs new cameras by sticker code | `device/sentinel_device/gateway.py` |
| Server | Raspberry Pi 5 (`apple-pi-server`); FastAPI, SQLAlchemy, Alembic, SQLite, Jinja pages; one process with the photo worker inside it | `server/sentinel_server/` |
| Pipeline | detect insects on the liner, follow each one across photos, classify CM / OFM / OBLR / other, queue unsure ones for a person | `server/sentinel_server/pipeline/` |
| Timing | NEWA degree days (Baskerville-Emin), biofix from the first sustained catch, milestones per pest, a sentence per trap | `server/sentinel_server/phenology.py` |
| Access | traps and hubs use hashed API keys; the team uses one shared password (Basic auth); the public sees a view-only copy through Tailscale Funnel | `server/sentinel_server/app.py` |
| Deploy | `server/deploy.sh` copies the package to the Pi, restarts it, and rolls back if it does not come up | `CONTRIBUTING.md` |

Pages today: Orchard (overview), one trap, one hub, all photos of a trap, one photo, Review, Set up traps.

What is missing for a grower: their own login, more than one farm, alerts, a map, a season-long chart,
lure tracking, exports, a history of past liners and seasons, and a page that works when installed on a
phone.

## How it is built

Keep what works and add small pieces, so the Pi 5 can still run all of it.

- **Pages**: FastAPI and Jinja stay. Add htmx for parts of a page that update in place, and Alpine for
  small interactions. No separate front-end build.
- **Charts**: ECharts for the timing chart (two axes, forecast line, shaded windows). The small bar
  charts stay as plain HTML.
- **Map**: MapLibre GL JS with OpenFreeMap tiles; Terra Draw for drawing blocks.
- **Photo boxes**: Annotorious with OpenSeadragon for zooming and editing boxes. Test on a real iPhone
  before relying on it.
- **Login**: built in. Session cookies kept in the database, Argon2id password hashes (pwdlib), CSRF
  tokens on every form, a limit on wrong passwords. Farms, memberships and invites as tables.
- **Jobs**: APScheduler inside the one server process, with an outbox table so an alert is never sent
  twice or lost. Move to Postgres and a job queue only when a pilot needs it.
- **Phone**: an installable web app (PWA). On iPhones, push alerts only work after "Add to Home
  Screen", so email comes first.
- **Hosting**: the Pi 5 behind a Cloudflare Tunnel on our own domain; nightly database copies off the Pi.

### Free things from the GitHub Student Pack worth using

| Offer | Use |
|---|---|
| Name.com (free `.app` or `.dev` domain) or Namecheap (`.me`) | the site's address, in front of the Cloudflare Tunnel |
| BrowserStack or LambdaTest | check pages on real iPhones and Android phones, mainly the box editor and the map |
| Sentry | be told when the server throws an error in the field |
| Testmail | automated tests of invite, password-reset and alert emails |
| Honeybadger or New Relic | a check from outside that the site is up |
| 1Password or Doppler | keep the mail and tunnel keys out of the repo and off laptops |
| Azure ($100) or Heroku ($13 a month for 24 months) | a second copy of the site or off-site backups, if the Pi is not enough for a pilot |

Not used: Clerk (login would depend on a student perk that ends), MongoDB, CARTO, Icons8 (icons are Lucide).

## Rules for every page

- Simple first. A page answers one question in its title, in words ("3 traps have something coming up
  this week."). Details sit lower down or one tap away.
- Works at 390 px wide and on a desktop. Tables become one card per row on a phone.
- Uses the design system's `ap-` classes and tokens. No new colours. Green is fine, pink is soon, red is
  act now.
- Plain button names ("Record a new liner").
- A person who is not logged in to a farm never sees its data, and a view-only person never sees a
  button they cannot use.

## Stages

| # | Stage | Copied from | Status |
|---|---|---|---|
| 1 | Shell and every existing page on the design system | Apple Pi design system | this pull request |
| 2 | Accounts, farms and roles | Trapview, Semios, iSCOUT | next |
| 3 | Lure and liner on every trap | Trapview, DTN, Cornell | |
| 4 | Catch tiles and export | Trapview, iSCOUT, Cornell | |
| 5 | Timing chart with thresholds | Semios, NEWA, Cornell | |
| 6 | New and already-counted boxes, box correction | Trapview, iSCOUT | |
| 7 | Alerts and the weekly report | Trapview, Semios, FarmSense | |
| 8 | Map | Semios, Trapview | |
| 9 | Fleet health | Trapview, DTN | |
| 10 | Season and liner history, time-lapse | Trapview, iSCOUT | |
| 11 | Timing rules matched to NEWA | Cornell IPM, NEWA | needs the other person's look |
| 12 | Phone app: install, offline, push | all of them have an app | |
| 13 | Set-up walkthrough | Trapview, FarmSense | |
| 14 | Own address, backups, error reports | | |

### 1. Shell and every existing page on the design system

Sidebar on a desktop, a strip that stays at the top on a phone. Orchard, trap, hub, photos, photo,
Review and Set up traps rebuilt on the four page templates. Light and dark. A made-up orchard for
looking at pages without hardware (`server/tools/demo_data.py`).

Done when: every page reads well at 390 px and 1360 px in light and dark, and the tests pass.

### 2. Accounts, farms and roles

- Tables: `users`, `sessions`, `farms`, `memberships` (role), `invites`. Every trap and hub belongs to a
  farm.
- Roles: **owner** (everything, invites people), **scout** (reviews insects, records liners and lures,
  cannot remove traps or people), **consultant** (sees everything, changes nothing), **admin** (us).
- Pages: Log in, Forgot password, Accept an invite, People (owner only), a farm switcher for someone in
  more than one farm.
- Email for invites and password resets.
- The shared team password goes away once the two of us have accounts. The public Funnel view becomes a
  per-farm "share a view-only link" switch, off by default.
- Safety: Argon2id, 10 wrong passwords in 10 minutes locks that account and address for a while, CSRF on
  every form, cookies marked Secure and HttpOnly, sessions end after 30 days unused.

Done when: two farms in one database cannot see each other's traps, photos or counts (tested for every
route), and a consultant gets a 403 on every route that changes something.

### 3. Lure and liner on every trap

- Record a new lure the same way as a new liner: date, type (1X, 10X, CM-DA Combo and so on).
- Days left on the lure from its type (Utah: 10X every 3 weeks; 1X, DA and Combo every 8 weeks). Pink at
  7 days left, red when overdue.
- Liner fullness as a share of the sticky area covered, from the detections. "Liner is full" becomes a
  to-do, not just an event.
- Both shown on the trap card on the Orchard page and on the trap page.

Done when: a trap with a 9-week-old 1X lure shows red on the Orchard page with a "Record a new lure" link.

### 4. Catch tiles and export

- Trap page: Today, 7 days, 14 days, Season, each split by species.
- Weekly catch per trap, weeks Monday to Sunday, since that is how thresholds and NEWA biofix are written.
- Download as CSV and Excel: one row per trap per day, and one per trap per week, with biofix dates and
  sustained-catch dates.

Done when: the weekly numbers in the download match the page for the demo orchard.

### 5. Timing chart with thresholds

One chart per trap, and one per pest for the orchard:

- degree days since biofix as a line, dotted past a Today marker using the forecast;
- catches as bars on a second axis;
- a marker at biofix, and shaded bands for each spray or scouting window;
- weekly catch with the threshold line (CM 5 a trap a week; OFM 30 in the first flight, then 10; OBLR has
  no trap threshold, so none is drawn). A note that these thresholds were set on small traps.

Done when: the chart reads at 390 px, and every number on it can also be read as text below it.

### 6. New and already-counted boxes, box correction

- On a photo, insects first seen in that photo get a thicker box than ones counted before.
- A person with the scout role can relabel, add, remove and resize a box. Each change is saved as a
  review, so it also becomes training data.

Done when: a corrected box changes the count on the Orchard page and shows who changed it.

### 7. Alerts and the weekly report

- Each person picks what they hear about: catch over threshold, biofix set, a spray window opening in
  N days, a camera silent, liner full, lure due.
- Email first. Phone push after stage 12. Text messages only if someone asks and pays for them.
- A weekly email on Monday morning: the sentence for each trap, catches by week, what needs doing.
- Quiet by default: one message per thing, never repeated daily.

Done when: an alert is sent once when the demo trap crosses its threshold and not again the next day.

### 8. Map

- Traps as pins coloured by this week's catch, grey when silent. Tap a pin for the trap's sentence.
- Blocks drawn as shapes and named; the Orchard page can group by block.
- Placing a trap: "Use my location" on a phone, or drag the pin.

Done when: the map works on a phone with the list of traps still one tap away for anyone who cannot use it.

### 9. Fleet health

One page for the person who looks after the hardware: battery and its trend, signal, firmware, photos
that arrived in the last 24, 48 and 96 hours against how many were due, blurry or dark photos, hub
status.

Done when: a camera that has missed two photos stands out before it goes fully silent.

### 10. Season and liner history, time-lapse

- Past liners of a trap, each with its dates, count and last photo.
- Past seasons: catches by week, biofix dates, when each milestone was reached.
- A time-lapse of one liner filling up.

### 11. Timing rules matched to NEWA

This changes what a trap tells a grower to do, so the other person looks at it before it merges.

- A biofix for each generation: OFM has three, each with its own clock; CM a second one (or 1260 DD);
  OBLR second flight at 1335 DD.
- OFM milestones from NEWA instead of UC IPM.
- CM past 250 DD and OBLR past 850 DD, which the code does not cover yet.
- A warning where lesser appleworm can be mistaken for OFM.

### 12. Phone app: install, offline, push

A manifest and icons so it installs from the browser, the last-seen Orchard page when there is no signal
in the orchard, and push alerts.

### 13. Set-up walkthrough

Add a hub, then a camera, one step per screen: type or scan the code on the sticker, name it, pick its
lure, place it on the map, see its first photo arrive.

### 14. Own address, backups, error reports

A domain, a Cloudflare Tunnel in place of Funnel, nightly database copies off the Pi with a restore that
has been tried, Sentry, and an outside check that the site is up.

## Not planned

Spray records, weather-station dashboards, a native app from the app stores, and automatic spray
recommendations naming products. The site says when a window opens; the grower and their adviser pick
the material.
