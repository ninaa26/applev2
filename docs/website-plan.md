# The Apple Pi website: what exists and what gets built

The plan for turning the team dashboard into a website growers log in to, on a phone or a computer.
Written Dec 4 2026. Each stage below is one pull request that passes `make check` and can be deployed
by itself. Tick a stage off here when it merges.

Sources for the features:

- `docs/competitor-apps/README.md`: what 12 commercial trap-camera apps show, page by page, with the
  features worth copying and the mistakes to avoid (its `features/` folder lists about 1,100 features
  with sources). `docs/commercial-trap-cameras.md` has the vendors and prices.
- `docs/cornell-ipm-delta-traps.md` and `docs/delta-trap-data-catalog.md`: what Cornell and NEWA say a
  delta trap record needs.

Those files are on their own branches until their pull requests merge. The look comes from the Apple Pi
design system v2 (palette v3, locked Dec 4 2026).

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
- **Photo boxes**: a small viewer and editor of our own (`static/photo.js`, no library) for zooming and
  editing boxes; Annotorious with OpenSeadragon was the plan, but boxes that stand for insects followed
  across photos needed their own rules. Test on a real iPhone before relying on it.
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
- Never show 0 when the answer is unknown: "–" for no photo, "?" and the last date for a silent trap.
  Old data never looks live.
- One way of writing dates and times, in words ("Jun 3 at 6:15 am"), with how long ago beside it
  ("3 h ago"). US units. A column header names its window ("Past 7 days").
- Common name with the Latin name ("Codling moth · *Cydia pomonella*").
- An empty page says what to do next ("No traps yet. Add a trap").
- The trap's name stays visible on every dialog opened from it.
- The species and how sure the model is are on every box. In one field study up to 67% of a commercial
  trap's automatic codling moth count was other moths, mostly oriental fruit moth.
- No product names in advice, no advertising, and nothing a grower needs is behind a payment.
- Changes save where they are made. No "Refresh or lose your changes", no settings that must be deleted
  and made again to edit.

## Stages

| # | Stage | Copied from | Status |
|---|---|---|---|
| 1 | Shell and every existing page on the design system | Apple Pi design system | done |
| 2 | Accounts, farms and roles | Trapview, Semios, iSCOUT | done |
| 3 | Blocks, and lure and liner on every trap | Trapview, DTN, Cornell, Utah State | done (generation reminders wait for stage 5) |
| 4 | Weekly catch history, tiles and export | Cornell network tables, Trapview, iSCOUT | done: week table and downloads (4a); Orchard count table, trap-page counts, find, sort and chips (4b). Grouping by pest and the over-threshold chip wait for stage 5's thresholds |
| 5 | Timing chart with thresholds | Semios, NEWA, CCE | 5a done: thresholds per block, colours, chip, pest bars, disruption rule, Modified PETE. 5b done: the trap's timing chart (bars, DD line projected past today, markers, spray windows, threshold lines, 7/30/season/dates, per day/running total/7-day average, legend toggles, bars open photos, numbers and table below, CSV and picture downloads). 5c done: daily weather from Open-Meteo (history and forecast per place), the DD line following the forecast, NEWA-style DD table with forecast rows and CSV, coming events (reached, forecast or rough date), ahead or behind last year and the 10-year normal; % of flight and egg hatch left out because Cornell and NEWA publish points, not curves. 5d: farm biofix page done (/biofix: a column per pest the farm traps for, a block without one marked, several set or cleared at once), and a trap hung after its block's biofix takes the block's date, so its DD start where the block's are (our weather runs from Jan 1, so a typed starting DD isn't needed); numbers are worked out on each page load, so no "still being worked out" note is needed. Temperature band (each day's low to high in its own strip under the plot, forecast lighter, in the table too) and stage strip (1st flight, egg laying, egg hatch, next generation, from the model's cited DD points) done. Orchard chart per pest done, on Weekly catches (each week's average per trap over the traps with a photo, Cornell's thresholds, DD, stage and temperatures from the farm's earliest biofix; public too). NEWA station line done: the nearest active NEWA station within 40 km (from the list NEWA's own site reads; no documented API, so it is asked rarely and the line is left out if NEWA doesn't answer) drawn as dots from the same biofix, with a caption comparing the two and a table column. Stage 5 done, apart from the % of flight and egg hatch, which Cornell and NEWA don't publish |
| 6 | Timing rules matched to NEWA | Cornell IPM, NEWA | needs the other person's look |
| 7 | New and already-counted boxes, box correction | Trapview, iSCOUT | done: new and already-counted boxes with a legend and species filter, caption, zoom, the photo before beside it (7a); box editor, each change recorded with who made it and counted everywhere, "Fixed by" on the Orchard table (7b); typed-in count, Fixed and Leave out with the left-out list, Waiting for review, all photos with counts and grouping (7c). Not yet: Review showing the earliest clear close-up, a check on a real iPhone |
| 8 | Alerts and the weekly report | Trapview, Semios, FarmSense | 8a done: alerts made by the server every 15 minutes (over a threshold, a catch in a disrupted block, first catch, biofix, DD milestones reached and coming in 3 days, a camera late or missing, a battery low, a full liner, a lure due), each made once only; things already old when first noticed kept quiet; /alerts page by day with a kind on a day as one group, seen per person, and a count in the nav. 8b done: email, with each person's choices on their Account page (which kinds; each as it comes, one digest a day at an hour they pick, or none), nothing sent until the address is confirmed by a link, each alert emailed once and not if already seen, one or two traps of a kind told in full and more in one line. 8c done: the weekly report at /report for any week (each pest's total and how many traps are over, what happened that week, what to do, each trap against its threshold with last week's count and its timing sentence; prints as the PDF), emailed Mondays at 7 am to everyone who has confirmed their address and kept it on, and to a contact the owner adds (an extension educator). Stage 8 done |
| 9 | Map, and comparing traps | Semios, Trapview, Cornell network dashboard | 9a done: /map with a pin per placed trap (MapLibre 5 from jsDelivr, pinned by an integrity hash, over OpenFreeMap), coloured by threshold state, grey when quiet, sized and numbered by catch, switchable between 7 days, today and season; a popup with the trap's sentence and last photo; the list of every trap under it (the page still works without the map), sorted nearest first from the phone's location. 9b done: placing a trap: "Move traps" on the map makes pins draggable (saved on drop), a trap with no place can be put on the map and dragged, and each camera's page has Place with "Use my location"; places kept to 5 decimals (about a metre). Map or satellite view (Esri World Imagery under the map's labels, remembered per device). 9c done: /compare (public, like Weekly catches), one chart per pest with a line per trap or per block (the average per trap over its traps with a photo), weekly through May to September or the whole year, gaps for missed weeks, Cornell's act line, filters for year and block, the numbers in a table. 9d done: blocks drawn on the map (pick a block, tap its corners, save; shown filled and named, with its area in acres; recorded in History). 9e done: pins that overlap at the current zoom become one showing how many (tap to zoom in); cover circles, each trap's share at Cornell's one trap per 5 acres (about 80 m across the radius) tinted by its catch, to show ground no trap stands for; a note naming traps for one pest closer than Cornell's 160 ft; the Orchard list sorted by block gets a heading per block. Stage 9 done. Later: other farms' pressure as a layer |
| 10 | Scouting checks: sampling, fruit damage, bloom stages | NEWA forms, Elements of IPM | Done: bloom stages, OFM fruit checks, harvest damage on the block page (10a); leafroller sequential sampling on a phone with Cornell's stop lines (10b) |
| 11 | Fleet health and how far to trust a count | Trapview, DTN, Cornell | done: fleet page (/fleet) with battery, signal and photo tiles that open their cameras; health in words ("Low" only when falling, with days left); photos due read off each camera's own times, so two missed in a row show before it goes silent; "heard from" apart from "last photo" (hubs pass on check-ins) with what to check; 30-day battery, signal and photos-received charts per camera; marks on Orchard and weekly counts from a camera that stopped or missed days. Not yet: blurry or dark photos, the liner, lure and unreviewed marks on each week, rain and wind per day, battery on the ESP32s (the firmware doesn't read it) |
| 12 | Season history and year-on-year analysis | Trapview, iSCOUT, CCE studies | 12a done: /seasons, a year against the one before (each block's moths a trap with the change, disrupted blocks against the rest, OFM fruit checks and harvest damage beside the catch, each trap's first, sustained and peak catch and the flight's spread in words). 12b done: each trap's liners (/traps/{id}/liners: dates, its pest and all moths against the lure that was in with it, last photo) and a time-lapse of one filling (the last good photo of each day, with the count as of it, play or scrub). 12c done: the model check on /seasons (biofix dates across the traps and how far apart, flights read off the weekly catch, the second flight's week and degree days, the model's next flight against it where the model has one, a third flight called out). Stage 12 done |
| 13 | Records for audits, and spray notes | Eco Apple, Elements of IPM, GLOBALG.A.P. | 13a done: spray notes on the block page (date, product, target pest, days it lasts, a note), each keeping every trap's catch that week, threshold reading, biofix and DD as the reason; a mark and a bar for the days it lasts on the timing chart of the block's traps for that pest; taking one off is kept in History. 13b done: /records, printable: the weekly scouting report (each trap's catch, threshold used, biofix, DD, last photo, and who checked: the camera and anyone who confirmed or fixed its counts that week) with a CSV, a block's season record (every week's counts, biofix, sampling, sprays, harvest damage) and NEWA's biofix record sheet; removed traps stay for the weeks they took photos. 13c done: on the trap page, this season's sprays for its pest laid over its stages (which stages each covered, and how many of their days), and a what if: a spray day and how long it lasts, in words against the stages. 13d done: on each block page, the next 48 hours rated hour by hour for spraying (fine, possible or not advised, with the reasons) against Oregon State Extension's drift limits (EM 8934: wind 2 to 9 mph, under 70 °F, humidity over 40%), plus rain, from Open-Meteo's hourly forecast |
| 14 | What only a camera can tell | MSU, UC, Utah State, Semios | |
| 15 | Phone app: install, offline, push | all of them have an app | Done: installs from the browser, pages kept for no signal, sampling counts saved on the phone, push alerts (15a-c); 15d, phone photos of ordinary cards, dropped |
| 16 | Set-up walkthrough | Trapview, FarmSense | Done: /setup, hub then camera, one step per screen, each waiting until the device reports in |
| 17 | Own address, backups, error reports | | 17a: applepie.tech through a Cloudflare Tunnel, view-only like Funnel (tunnel traffic recognised by Cloudflare's headers). 17b: nightly backups on the server Pi, pulled to the Mac and tried by starting the server on them; an uptime check every 15 minutes from GitHub; Sentry error reports once a DSN is set. 17c: logging in on applepie.tech (not admins; the device API and /docs stay on the tailnet), usernames and short passwords for shared demo logins (command line only), and a sample season farm made from the Geneva 2026 weekly and Drive cards (`server/tools/sample_season.py`: six traps, blocks on real orchard rows, people, sprays, scouting, the season's alerts; `--until` and `server/tools/as_of.py` show a day mid-season, as in the 2-minute demo video). Not yet: a Sentry project |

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
- Every change a person makes (a review, a biofix date, a new liner, a threshold) records who made it
  and when. Audit forms ask for the observer.
- The shared team password goes away once the two of us have accounts. The public Funnel view becomes a
  per-farm "share a view-only link" switch, off by default.
- Safety: Argon2id, 10 wrong passwords in 10 minutes locks that account and address for a while, CSRF on
  every form, cookies marked Secure and HttpOnly, sessions end after 30 days unused.

Done when: two farms in one database cannot see each other's traps, photos or counts (tested for every
route), and a consultant gets a 403 on every route that changes something.

In four pull requests:

1. **Logging in and roles** (done): people, sessions in the database, Argon2id, the form secret, the
   lock after 10 wrong passwords, the Log in and Account pages, roles on every form and button,
   `add-user` / `set-password` / `users`. The shared password works until the first account exists.
2. **Farms kept apart** (done): every trap and hub belongs to a farm, every page, photo and route shows
   only the viewer's farm (another farm's trap is "not found"), the farm switcher (sidebar and Account
   page), admins see every farm or pick one, only we upload camera firmware, the public sees only farms
   marked public (the first farm is, as the whole dashboard was), and the two-farm test for every route.
3. **People and invites** (done): the People page (invite, change role, take off the farm, a reset link
   for someone on that farm alone, never leaving a farm without an owner), invite links that make an
   account or add the farm to an existing one, Forgot password by email (the same answer whether or not
   the email has an account, at most 10 a 10 minutes), and links shown on screen while no mail server is
   set up.
4. **Who did what, and sharing** (done): every change records the person and the farm, the History
   page (filter by person or "Apple Pi" for what the server did), and an owner's switch on People
   that shows or hides the farm on the public address. The public never sees names or people events.

### 3. Blocks, and lure and liner on every trap

Blocks become a thing of their own, since every Cornell and audit record is kept per block.

- **Block**: name, cultivar, acres, and whether it is under mating disruption (with the product and the
  date the dispensers went up). A trap belongs to a block.
- **Trap set-up, recorded once**: trap type (large delta), height in the canopy, edge or interior, and
  the date it was hung. Catches from traps set up differently cannot be compared directly, so the
  comparison pages say so when they differ.
- **Placement help** on the set-up page, from Cornell: CM on the upwind edge in the top third of the
  canopy; OFM at 5 to 6 ft; OBLR about 60 ft into the block; about 160 ft between traps of one species
  and 60 ft between species; in a disrupted block at least 1 trap per 5 acres. The page counts traps per
  block and says when a disrupted block has too few.
- **When to hang traps**: a reminder per species (CM by bloom, OFM at pink, OBLR by June 1 or about
  700 DD43 from Jan 1).
- **Lure**: record a new lure the same way as a new liner: date, species, and type (1X, 10X, L2, CM-DA
  Combo). Days left from its type, with the interval editable per farm since Cornell only says "as
  directed". Starting values: 10X every 3 weeks; 1X, DA and Combo every 8 weeks; leafroller lures 4 to
  6 weeks. Pink at 7 days left, red when overdue. A reminder to put in a new lure between generations.
- **Liner**: fullness as a share of the sticky area covered, and the moth count against the point where
  glue stops catching (20 to 30 moths on a small trap, scaled to our liner's area). "Liner is full"
  becomes a to-do. A nudge to change weekly at peak flight and after petal-fall debris.
- Lure and liner shown on the trap card on the Orchard page and on the trap page.
- **One change for many traps**: "Record a new lure for all 4 codling moth traps in Block A", with the
  count and pest spelled out (DTN). A small chart of lures: overdue, under a week left, fine, not entered.
- **Liner**: each one has a start and end date and its lure species; "Record a new liner" closes one and
  opens the next, so a chart can cover one liner or the season (iSCOUT).
- **Events on a trap**, with an "Add" button: new lure, new liner, spray, note. A note has a category,
  an author, and can cover several traps at once (Trapview, RapidAIM).
- **Swap a camera, keep the trap**: a dead camera is replaced and the trap keeps its name, catches and
  biofix (DTN).
- A name beside the serial everywhere; a star to keep favourite traps at the top (iSCOUT).
- **Pre-season list** to print: which cameras need charging, which traps need a lure or a liner (Trapview).

Done when: a trap with a 9-week-old 1X lure shows red on the Orchard page with a "Record a new lure"
link, and a block's page lists its cultivar, acres, disruption status and traps.

In pull requests:

1. **Blocks** (done): a block is a record of its own (name, cultivar, acres, mating disruption with its
   product and date), made from the name typed when adding a trap or on Set up traps. Each block has a
   page with its traps, the count per pest, Cornell's placement advice, and a warning when a disrupted
   block has fewer than one trap per 5 acres. Owners move a trap between blocks from its page. Migration
   0006 turns the block names already typed on traps into blocks.
2. **Lures** (done): a lure record like a liner record (pest, type, the day it went in), days left from
   its type with each farm's own figures on Set up traps, pink with a week left and red once overdue on
   the Orchard and trap pages, an overdue lure in "Needs a look", the count of overdue / due / fine /
   not entered, and one new lure for every trap of a pest in a block. Still to do: the reminder to put
   in a new lure between generations (with the timing stages).
3. **Liners and trap notes** (done): how full the liner is from its newest photo (things stuck on it
   against the 60 the photo worker already flags, and the share of the photo they cover), a full liner
   in "Needs a look", and an "On this trap" list with an Add button for a note, spray or fix, which can
   go on several traps at once (every trap in the block in one click). Notes never show on the public
   address. Still to do: the nudge to change liners weekly at peak flight and after petal fall (with the
   timing stages), and turning the share covered into the glue's real limit once we have liners to
   measure it on.
4. **The rest** (done): when each pest's traps go up (on Set up traps and the pre-season list), a camera
   waiting at a hub swapped in for a dead one (the trap keeps its name, catches and biofix), a star per
   person that keeps traps at the top of the Orchard page, and a printable pre-season list of what each
   trap needs (charging below 3.6 V, a lure, a liner, a camera that has gone quiet).

### 4. Weekly catch history, tiles and export

Moths per trap per week is the number every threshold, biofix rule and network table is written in.

- Trap page: Today, 7 days, 14 days, Season, each split by species.
- **Week table**: traps (grouped by block) down the side, weeks across (Monday to Sunday, labelled by
  week-ending date), one species at a time. This is the layout the NY network publishes.
- **"–" is not "0"**: a week with no usable photo shows a dash; a week that was watched and caught
  nothing shows 0. The same on every chart.
- **Never add traps together.** A block or orchard figure is the average per trap, with the number of
  traps beside it.
- A switch to moths per trap per day, which older Cornell tables use.
- **Two dates per trap and species**: first capture (the first moth) and sustained capture (the biofix),
  kept apart, as the network does.
- Download as CSV and Excel: per trap per day; per trap per week in the network's layout (site, species,
  week ending, count, with "–" kept apart from 0); and the biofix sheet (block, trap, first capture,
  sustained capture per species).
- **Count table on the Orchard page** (Semios): block in bold, its traps under it, columns Today, Past 7
  days, Past 14 days, Season, the Today column tinted and each header naming its window. A silent trap
  shows "?" and the date it was last heard, never 0.
- **Top of the trap page**: "18 new" large, "56 on this liner" small, and "last photo 15 minutes ago"
  beside the count it gave (Trapview, Scoutlabs).
- **Finding a trap**: sort by name, block, last photo or catch; search by name or id; chips with counts
  for "needs review", "needs a lure or liner", "silent", "over threshold" (Trapview, Scoutlabs).
- **Grouping**: by block with an average chip ("avg 7 in 7 days"), or by pest with a bar of how many traps
  are fine, soon, act now and silent (Scoutlabs, FMC Arc).
- A line saying what is included ("6 of 8 traps sent a photo in the last 24 hours · show all") and when
  the page's numbers were last updated. No Refresh button to remember.
- Downloads can be limited to a date range or one liner. A chart can be switched to its table.

Done when: the weekly numbers in the download match the page for the demo orchard, and a trap that was
offline for a week shows a dash for it.

### 5. Timing chart with thresholds

One chart per trap, and one per pest for the orchard:

- degree days since biofix as a line, dotted past a Today marker using the weather forecast (today the
  projection uses this week's rate);
- catches as weekly bars on a second axis;
- a marker at first capture and at biofix, and shaded bands for each spray or scouting window;
- the threshold as a horizontal line: CM 5 a trap a week; OFM 30 in the first flight, then 10; OBLR has
  no trap threshold, so none is drawn and the card says the decision comes from sampling.
- A note under every threshold that it was set on a small trap and ours is a large delta, with no
  published correction.
- **Thresholds are settings of the block**, starting at Cornell's numbers, and the value in use is saved
  with each week's record ("thresholds used for each block" is an audit item).
- **Mating-disruption blocks**: any catch on a 1X lure reads "disruption may be failing" instead of
  being compared with 5.
- **Week over threshold**: adds a spray window 200 to 250 DD50 later (CCE's Modified PETE), on top of
  the biofix schedule.
- **OFM**: a high week does not mean spray today; the card says 3 to 4 days after the peak or 7 days
  after the flight starts.
- **Degree-day table** under the chart, like NEWA's: each day's DD, DD from Jan 1, DD from each biofix,
  about 8 days around today with forecast rows marked, and a download.
- **Coming events**: Cornell's expected dates for each flight and peak (mean plus or minus spread, in DD
  and as a date) next to where this orchard is now.
- **Ahead or behind**: this year's DD against the same date last year and against normal.
- **Two numbers per pest colour everything** (xFarm, Trapview): a "watch" and an "act" threshold. Every
  pin, count, table cell, badge and chart bar takes its colour from them (green, pink, red). The form
  checks watch is below act. Set on one page, not buried in set-up.
- **On the same chart** (Trapview's is the model):
  - a band for each day's low and high temperature on the second axis;
  - dashed vertical lines for a new liner, a new lure and a spray;
  - a strip above naming the stage ("1st generation, flight", "egg hatch");
  - today's bar greyed, since the day is not over; bars from unreviewed counts drawn lighter;
  - a count on each bar, coloured by threshold.
- **Controls**: 7 days, 30 days, season or chosen dates; daily, running total or 7-day average; tap a
  legend entry to hide that series; tap a bar to open that day's photo.
- **Numbers with the chart**: "165 new in this period" above; total, average, least and most below; the
  exact dates as a subtitle; download as CSV or picture.
- **DD table** also gives % of flight and % of egg hatch as whole percentages.
- **Biofix for the whole farm on one page**: one row per block and pest across the year, so a block with
  no biofix stands out; set several blocks at once (Semios).
- **A trap hung after biofix** can be given a starting DD value (Trapview).
- **Compared with a real place**: the nearest NEWA station's DD as a second line (Semios).
- After a biofix or threshold change the page says if numbers are still being worked out.

Done when: the chart reads at 390 px, and every number on it can also be read as text below it.

### 6. Timing rules matched to NEWA

This changes what a trap tells a grower to do, so the other person looks at it before it merges.

- **A biofix for each generation.** OFM: three, each restarting its own clock, with NEWA's windows
  (generation 1: 0–150, 151–375, 376–801, 802+; generation 2: 0–179, 180–235, 236–680, 681–1030, 1031+;
  generation 3: 0–235, 236–1129, 1130+). CM: a second biofix, or 1260 DD50 from the first. OBLR: second
  flight at 1335 DD43, its peak at 1742, season over at 2576.
- **OFM milestones from NEWA**, replacing the UC IPM ones (50, 200, 965), with the first generation tied
  to petal fall.
- **CM past 250 DD**: the second spray 10 to 14 days later, the one-spray option at 360 for light
  pressure (under 5 a week), and the second generation.
- **OBLR past 600 DD**: 700–850 fruit damage starting, 851–1334 too late to spray.
- The trap suggests the next generation's biofix from the catches; a person confirms it, as now.
- **Hand-off to NEWA**: a "copy for NEWA" line with each biofix date, since NEWA takes only a typed date.
- **Which rule is in use** is shown and can be changed per farm (more than 1 moth two weeks running, or
  first catch), because Cornell's own pages differ.
- **Lesser appleworm**: a warning on an OFM trap when early catches could be lesser appleworm, which
  would set the OFM biofix early. Its own class in the model is ML work, tracked there.
- Fix the out-of-date comment in `phenology.py` about NEWA's OBLR biofix.

### 7. New and already-counted boxes, box correction

- On a photo, insects first seen in that photo get a thicker box than ones counted before.
- A person with the scout role can relabel, add, remove and resize a box. Each change is saved as a
  review, so it also becomes training data.
- The close-up shown for review is the earliest clear photo of that insect, since glue darkens a moth.
- **Colours with a legend**: one colour for new since the last photo, another for already counted; the
  species named on every box with how sure the model is. Tap a species in the legend to show only its
  boxes (DTN, iSCOUT). A liner with both CM and OFM on it counts for both.
- **Caption on the photo**: trap, date, count, how full, photo quality, "3 days since the last photo",
  and "56 of 56" with Previous and Next (CropVue, FMC Arc).
- **Looking closer**: zoom with the level shown; this photo beside the one before it (Trapview).
- **Editor**: move, resize, delete, new, duplicate, undo and redo, with keyboard shortcuts on a computer
  and previous and next day buttons. A fix made once stays on later photos of the same liner.
- **Quick fix**: type the right count for a photo when boxes are too slow. Per-box review stays the main
  way, since a bare number loses which insect was wrong.
- **Photos with a problem**: "Fixed" or "Ignore", with an Ignored list to bring one back; a junk photo can
  be removed from the counts.
- **"Waiting for review"** is a visible state. Reports and alerts use reviewed counts where they exist.
- **All photos page**: the count on every thumbnail; group by week, month or liner.
- Honest wording on the page: the model can miss insects, so look at the whole photo.

Done when: a corrected box changes the count on the Orchard page and shows who changed it.

### 8. Alerts and the weekly report

- Each person picks what they hear about: catch over threshold, a catch in a disrupted block, first
  capture, biofix set (and which generation), a spray or sampling window opening in N days, a camera
  silent, liner full, lure due, time to hang traps.
- Email first. Phone push after stage 15. Text messages only if someone asks and pays for them.
- A weekly email on Monday morning: the sentence for each trap, catches by week against threshold, DD
  and coming events, what needs doing.
- Quiet by default: one message per thing, never repeated daily.
- **More things to hear about**: degree days passing a milestone (egg hatch), no photo today, battery
  low and still falling (not one cloudy day).
- **One digest a day at an hour the person picks**, instead of a message per event (Trapview).
- **Wording that fits the size**: details when one or two traps trip, one summary when many do.
- The email address is confirmed before anything is sent to it.
- **Alerts page**: each alert can be marked "seen"; repeats of the same thing are grouped. Vendor demos
  with 1,421 open alerts show what happens otherwise.
- **Weekly report**: highlights first, then each trap with a link back to its page; says when it is sent
  ("Mondays at 7 am"); can also go to the grower's extension contact; available as a PDF. It doubles as
  the record of why a spray was made.

Done when: an alert is sent once when the demo trap crosses its threshold and not again the next day.

### 9. Map, and comparing traps

- Traps as pins coloured by this week's catch, grey when silent, sized by catch (the network's bubble
  map). Tap a pin for the trap's sentence.
- Blocks drawn as shapes and named; the Orchard page can group by block.
- Placing a trap: "Use my location" on a phone, or drag the pin.
- **Compare**: one chart per species with a line per trap or per block, weekly counts May to September,
  gaps where a week was missed, with filters for year, block and species.
- **Pins shaped like a trap with the number inside** (Semios, DTN). Pins that overlap are clustered.
- **Popup card**: name, pest, latest boxed photo and its time, new and total, "last heard 3 h ago", links
  to the trap and the photo.
- **What the map shows** can be switched: catches today, catches in 7 days, degree days, days since the
  lure was changed (iSCOUT, Semios).
- **Reach of each trap** as a circle tinted by pressure, to show gaps in cover (xFarm).
- **Walking the orchard**: a "where am I" button and the list sorted by nearest trap.
- Later: a layer for the region, starting with NEWA stations' degree days (Trapview and CropVue show
  other farms' pressure; ours would need other farms to agree).

Done when: the map works on a phone with the list of traps still one tap away for anyone who cannot use it.

### 10. Scouting checks: sampling, fruit damage, bloom stages

The trap says when to look. For OBLR and late-season OFM the spray decision comes from counting on the
trees, so the site holds those counts next to the trap.

- **OBLR sampling**, opened by the trap's timing (pink to bloom, and at about 600 DD43): tap "infested"
  or "clean" per cluster or terminal on a phone; the running count is drawn against NEWA's sequential
  chart and stops at "treat", "don't treat" or 100 samples. Threshold 3%. A reminder to sample again
  about 100 DD later.
- **OFM fruit checks** in July and late August: fruit looked at, fruit damaged. Under 2% and over 5 to
  10% get Cornell's sentence about next year.
- **Harvest damage per block**: fruit sampled, stings, entries. The only check on whether the season's
  decisions worked.
- **Bloom stages per block**: dates of green tip, first blossom, bloom and petal fall. Petal fall times
  OFM generation 1 and starts the plum curculio clock; pink starts OBLR sampling.

Done when: a scout can finish an OBLR sample one-handed on a phone and the result shows on the block.

### 11. Fleet health and how far to trust a count

One page for the person who looks after the hardware, and honest marks on the counts.

- Battery and its trend, signal, firmware, hub status.
- Photos that arrived in the last 24, 48 and 96 hours against how many were due; blurry or dark photos.
- Each week's count carries what could make it wrong: days with no photo, a full liner, an old lure, a
  failed photo, catches not yet reviewed.
- Rain and wind per day from the weather station, so a zero night can read "cold" or "rain" rather than
  "no moths".
- **Summary tiles, each opening the traps it counts** (CropVue): battery good, low, dead; signal strong,
  weak, none; last photo within 24 h, 48 h, 96 h or never; photos blurry, dark or unusable.
- **Said in words**: "Battery full", "Weak signal". "Low" only when it is also falling (Trapview).
- **History behind each icon**: battery and signal charts; share of due photos received over 30 days.
- **"Heard from" and "last photo" are two different times**, so "awake but no photo" is visible, with a
  hint for fixing each case (xFarm).
- Short explanations where people ask: why photos are taken at night, what dew on the lens looks like.

Done when: a camera that has missed two photos stands out before it goes fully silent.

### 12. Season history and year-on-year analysis

- Past liners of a trap, each with its dates, count and last photo; a time-lapse of one liner filling.
- Past seasons: catches by week, first and sustained capture dates, when each milestone was reached.
- **Season total per trap**, by block and year, two years side by side: which blocks carry the pressure
  and need disruption or more sprays next year.
- **Mating disruption**: disrupted against undisrupted blocks, and the change from last year.
- **Catch against damage**: each block's season catch next to its harvest damage.
- **Model check**: how far apart the biofix dates of the farm's traps were, and predicted flight dates
  against what the traps saw; whether a third generation showed.
- Peak week and how spread out each flight was, in words.

### 13. Records for audits, and spray notes

- **Scouting report**, weekly, as a printable page and PDF: date, block, trap, pest, catch per trap,
  threshold used, DD and biofix, who checked. This is what Eco Apple auditors and the Elements of IPM
  list ask for.
- **Season record** per block for the July and December deadlines: every week's counts, biofix dates
  documented, sampling results, harvest damage.
- **NEWA biofix record sheet** filled in: one row per block and trap, a date per species.
- **Spray notes**: date, block, product, target pest, with the trap's biofix, DD and catch that week
  attached as the reason. Sprays show as marks on the timing chart. This is a note for reading the
  chart and justifying the spray, not the legal pesticide record (rates, re-entry and pre-harvest
  intervals, applicator stay in the grower's own system).
- Records are kept, not deleted, when a trap is removed.
- A spray note also holds how many days the product lasts, drawn as a bar on the timing chart (Semios,
  Trapview).
- **What if**: pick a spray date and how long it lasts, and see which stage of the pest it covers; the
  same view at season's end shows what each spray covered (Trapview).
- **Spray weather by hour**: fine, possible or not advised, from wind, rain and temperature (xFarm, FMC).

### 14. What only a camera can tell

Things a weekly hand check cannot give. Each is shown as extra context and never changes a count by itself.

- **The night of the first catch** (14a done: trap page, "When they arrived", with arrival hours, daytime flags and the temperature at each sunset), so the biofix is a date, not "sometime that week".
- **When moths arrive**, by hour: CM and OFM fly around dusk, so daytime arrivals are flagged as likely
  other insects. The temperature at dusk on each night (CM barely flies below about 55 to 60°F).
- **Size** (14b done): length in millimetres from the photo, shown to the reviewer. Moths on a liner measure
  far longer than their forewing (OFM 5.0–6.5 mm, lesser appleworm 4.0–5.5, CM 6.5–11, TortAI), so the page
  compares with moths measured the same way on the Cornell field liners (OFM 8.1–11.8 mm, CM 12.5–17.8,
  OBLR 13.4–22.6, Dec 10 2026).
- **Share of the flight so far**, against degree days, per trap, which separates overlapping second and
  third flights.
- **Male or female** on CM-DA liners: noted as possible later; needs sharper photos than we have.
- **Other moths on the liner**: counted and shown as "other moths", with lesser appleworm and the other
  leafrollers named once the model can.

### 15. Phone app: install, offline, push

A manifest and icons so it installs from the browser, the last-seen Orchard page when there is no signal
in the orchard, sampling counts saved on the phone until there is signal, and push alerts.

15a done: the manifest and home-screen icons (`server/tools/make_icons.sh`), and a service worker that keeps
every page opened and shows it when the server can't be reached, with a banner giving when it was from
(a page never opened lists the ones kept). Logging out clears them. Service workers need HTTPS, so this works
on applepie.tech and localhost, not on the tailnet's plain http address. Next: sampling counts saved on the
phone (15b), push alerts (15c), counting an ordinary card from a phone photo (15d).

15b done: bloom stages, fruit checks, harvest counts and leafroller samples entered with no signal are kept on
the phone with the date entered, and sent by themselves on the next page or when the signal comes back
(`static/outbox.js`); a bar says what is waiting, and asks to log in again if the login ran out.

15c done: push alerts on the Account page ("Alerts on your phone"): each phone turned on gets the same alerts as
email, each as it comes, through Web Push (`push.py`, pywebpush; the server's VAPID key is made once in
`data_dir/vapid.pem`). New alerts only, the kinds picked for email, none already marked seen, more than 3 at once as
one message; a phone its push service says is gone is dropped. Tapping one opens the trap. iPhones need the site on
the home screen first (iOS 16.4+).

15d dropped (Dec 10 2026): counting an ordinary card from a phone photo isn't needed, since Apple Pi counts from
its own cameras. Tried first: a hand-held photo flattened to the card (8 of 8 Cornell field-card photos came out
flat with an even grid) and counted. On a camera trap it can't share the liner's count, because the tracker
matches each photo against the camera's earlier ones, which are framed differently (a card with 13 moths came
out as 19). The work is kept, unmerged, on the `claude/phone-photo` branch; the flattening may help the ML side
with the field-card photos.

### 16. Set-up walkthrough

Add a hub, then a camera, one step per screen: type or scan the code on the sticker, name it, pick its
block and lure, place it on the map (with the placement help from stage 3), see its first photo arrive.

- The walkthrough finishes only when the camera reports in ("heard from 1 minute ago") (DTN).
- A picture of where the code is on the box; scan it or type it.
- The Add button stays off until the form is complete; removing something asks in words and says it
  cannot be undone.

Done (Dec 10 2026): /setup ("Set up step by step" on Set up traps). Hub: the pairing code with a drawing of where
the sticker is, then a page that waits until the hub is heard from. Camera: switch it on near the hub, pick it
from the cameras asking to be added (checked every 5 s) or type its sticker code, name, block, lure; then
"Place it" with Cornell's advice for its lure and the location fields; then a page that waits for its first
photo. Each Add button stays off until the form is complete (a camera's code must match one asking). The
stickers carry hand-written codes, so there is nothing to scan; a printed QR sticker would come with the
hardware. Removing a trap already asks in words, and says it can be put back (it can).

### 17. Own address, backups, error reports

A domain, a Cloudflare Tunnel in place of Funnel, nightly database copies off the Pi with a restore that
has been tried, Sentry, and an outside check that the site is up.

17b done (Dec 10 2026): the server Pi makes a backup every night at 03:30 (`sentinel-backup.timer`, installed
and run once); `server/tools/pull-backup.sh` copies it to the Mac and runs `sentinel-server try-restore`, which
starts the server on the newest snapshot in a scratch folder and reads back what it holds (first run: 1,513
photos, 477 insects, all recent photo files there). `/healthz` now checks the database too, and
`.github/workflows/uptime.yml` checks it and the Orchard page on applepie.tech every 15 minutes. `errors.py` sends
failed requests and logged errors to Sentry when `SENTINEL_SENTRY_DSN` is set, with no personal data. The Mac's
pull runs every morning at 7 from launchd (installed Dec 10 2026). Left for a person: making the Sentry project.

## Competitor apps checklist

Every group in "Everything worth copying, page by page" of `docs/competitor-apps/README.md`, and the
stage that covers it. The bullets are in the stages above.

| Their page | What we copy | Stage |
|---|---|---|
| Overview | count table (Today, 7, 14 days, Season), "–" and "?" for unknown, group by block or pest, filter chips, sort and search, scope and freshness lines, favourites | 4 |
| Overview | watch and act thresholds colouring everything | 5 |
| Map | trap-shaped pins with the count, popup card, metric switch, clusters, reach circles, block outlines, locate me, regional layer later | 9 |
| Trap page | header with block, pest, lure and last photo; "18 new, 56 on this liner"; last-check stamp | 4 |
| Trap page | lure and liner bars, events list, camera swap that keeps history | 3 |
| Trap page | health in words, separate "heard from" and "last photo" | 11 |
| Trap page | forecast in one plain sentence | exists; dates from the forecast in 5 |
| Catch chart | one combined chart: bars, temperature band, DD with dashed forecast, Biofix and Today lines, event lines, threshold lines, stage strip, range chips, totals, toggles, greyed today, tap a bar, export | 5 |
| Catch chart | evening temperature against codling moth catches | 14 |
| Degree days and biofix | DD table with forecast rows and %, biofix for all blocks on one page, starting DD value, comparison with a NEWA station | 5 |
| Degree days and biofix | generation reset | 6 |
| Degree days and biofix | spray what-if, spray weather by hour | 13 |
| Photo viewer and review | caption, new and counted colours, species legend that filters, zoom, compare with previous, editor with shortcuts, fixes carry forward, typed count, resolve or ignore, waiting-for-review state, counts on thumbnails, gallery groups | 7 |
| Photo viewer and review | time-lapse of a liner | 12 |
| Lures, liners and sprays | lure change for many traps, countdown, liner dates, fullness, notes | 3 |
| Lures, liners and sprays | spray log drawn on the chart | 13 |
| Alerts and reports | alert types, daily digest hour, grouped wording, confirmed address, seen and grouped alerts, weekly report with links | 8 |
| Alerts and reports | CSV and Excel by date range or liner | 4 |
| Set up traps and health | health tiles, 30-day delivery share, battery and signal history, "low" only when falling, plain explanations | 11 |
| Set up traps and health | walkthrough ending when the camera reports in, scan or type the code, safe buttons | 16 |
| Set up traps and health | pre-season printable list, name beside serial | 3 |
| Set up traps and health | version in the footer | exists |
| Settings and small touches | one date format, relative and absolute time, named windows, no developer screens | rules for every page |
| Settings and small touches | named view-only people | 2 |
| Honourable mentions | weekly email to grower and consultant | 8 |
| Honourable mentions | count an ordinary card with the phone | 15 |
| Honourable mentions | pressure on neighbouring farms | 9, later |
| Mistakes to avoid | look-alike over-counting, unlabeled boxes, one model per trap, selling in advice, stale data looking live, alert fatigue, fixed thresholds, uneditable settings, refresh-or-lose, paywalls | rules for every page, 5, 7, 8 |

## Cornell IPM checklist

Every item in `docs/delta-trap-data-catalog.md` (numbered as there) and `docs/cornell-ipm-delta-traps.md`,
and the stage that covers it.

| Cornell item | On the site | Stage |
|---|---|---|
| 1. Biofix per species and generation | per-generation biofix, suggested by the trap, confirmed by a person | 6 |
| 2. DD since biofix with the management message | timing card (exists), DD table with forecast rows and download | 5, 6 |
| 3. Weekly catch per trap | week table, per-day switch, averages never sums | 4 |
| 4. Catch against threshold | threshold line, per-block setting, disruption rule, Modified PETE window | 5 |
| 5. Sampling the timings trigger | OBLR sequential sampling, OFM fruit checks | 10 |
| 6. First capture apart from sustained capture | both dates per trap and species | 4 |
| 7. Expected pest events, normal ± SD | Coming events | 5 |
| 8. DD against last year and normal | Ahead or behind | 5 |
| 9. Bloom-stage dates by cultivar | bloom stages per block | 10 |
| 10. Weather | highs and lows (exists), rain and wind added | 11 |
| 11. Season flight curves per site | Compare chart | 9 |
| 12. Network dashboard (line chart, bubble map, pivot, "–" vs 0) | Compare, map, week table | 4, 9 |
| 13. Trap and block metadata (cultivar, lure type, disruption, observer, position) | blocks, trap set-up, who did what | 2, 3 |
| 14. Certification records | scouting report, season record | 13 |
| 15. Spray records | spray notes with the trap's reason; legal record stays outside | 13 |
| 16. Harvest damage per block | harvest damage | 10 |
| 17. Season total per trap by year | season totals | 12 |
| 18. Mating disruption results | disrupted against undisrupted | 12 |
| 19. Catch against fruit damage | catch next to harvest damage | 12 |
| 20. Checking the models | biofix spread, predicted against seen | 12 |
| 21. Other species on the liner | "other moths" now; named species once the model can | 14 |
| 22. No report vs zero | dash against 0 everywhere | 4 |
| 23. A full liner | fullness and catch limit | 3 |
| 24. Lure age | days left by lure type | 3 |
| 25. Trap density and position | trap set-up, placement help, per-block trap count | 3 |
| 26. Exact first-catch night | first catch as a date | 14 |
| 27. Arrival time and dusk temperature | arrivals by hour, dusk temperature | 14 |
| 28. Size for telling species apart | forewing length for the reviewer | 14 |
| 29. Sex on CM-DA liners | noted, not built until photos allow | 14 |
| 30. Cumulative flight against DD | share of flight so far | 14 |
| 31. How long an ID stays reliable | review shows the earliest clear photo | 7 |
| When to hang traps, where, how far apart | reminders and placement help | 3 |
| Check 2–3 times a week before OFM biofix | the camera does it daily; nothing to build | — |
| OFM milestones follow NEWA; CM and OBLR later windows | timing rules | 6 |
| Thresholds set on a small trap | note under every threshold | 5 |
| Lesser appleworm on OFM liners | warning on OFM biofix | 6 |
| NEWA takes only a typed biofix | "copy for NEWA" and the biofix sheet | 6, 13 |
| Network tables are typed by hand each week | export in the network's layout | 4 |
| Sources disagree on the biofix rule | rule shown, changeable per farm | 6 |

## Not planned

Weather-station dashboards, a native app from the app stores, the legal pesticide application record,
and spray recommendations naming products. The site says when a window opens; the grower and their
adviser pick the material.
