# Everything recorded, graphed and analysed from CM, OFM and OBLR sticky traps

As of Dec 4 2026. A ranked catalogue of every piece of data that Cornell IPM, NEWA, Cornell
Cooperative Extension (CCE), the NY Tree Fruit Pest Monitoring Network, and the certification and
regulatory programs NY apple growers answer to collect from codling moth (CM), oriental fruit moth
(OFM) and obliquebanded leafroller (OBLR) delta traps. It also covers what they keep alongside the
counts, and how they plot and analyse them.

[cornell-ipm-delta-traps.md](cornell-ipm-delta-traps.md) covers trap setup, the biofix rule, the
NEWA degree-day windows and the thresholds in detail. This page refers to it rather than repeating it.

**How it's ranked.** By how directly each item drives what a grower or extension educator does. From
top to bottom:
- data that times a spray;
- data reported every week;
- records required for audits;
- season and multi-year analysis;
- checks on data quality;
- data only a camera can collect (Cornell doesn't use this yet).

**What each entry gives.**
- **Used by:** the people who use it.
- **Shown as:** its unit and how it's plotted.
- **Source:** where it comes from.
- **Server today:** where the server stands on it.

**How sure this is.** Facts marked *(snippet)* come from search-result text only. Facts marked
*(non-Cornell)* come from another state or a company. Everything else was read in the source.

---

## Tier 1: drives spray decisions

### 1. Biofix date, for each species and each generation
- **What:** the date of the first sustained catch. NEWA's rule is "more than 1 moth two weeks in a
  row", and the first date of that run is the biofix. Each generation has its own biofix:
  - CM: two (generation 1, and optionally generation 2).
  - OFM: three, each restarting its own clock.
  - OBLR: one, "First Trap Catch of the First Summer Generation".
- **Used by:** growers enter it into NEWA. The network publishes it per site. Eco Apple audits require
  "Biofix date documented" for CM.
- **Shown as:** a date.
  - NEWA's [biofix record sheet](https://newa-public-assets.s3.amazonaws.com/apple-biofix-record-sheets-final.pdf)
    has one row per block and trap location, with a column per species (STLM, OFM, CM, OBLR, apple
    maggot) holding **dates, not counts**.
  - The Scaffolds and network tables flag it with a "*".
- **Server today:**
  - One automatic biofix per trap per season (`phenology.sustained_biofix`), which a person can
    override.
  - Not per generation.
  - Records whether it rests on catches nobody has checked.

### 2. Degree days since biofix, with the management message for that window
- **What:**
  - **The degree days.** Baskerville-Emin degree days (base 50°F for CM, 45°F for OFM, 43°F for
    OBLR), counted from Jan 1 and from each biofix, plus forecast days.
  - **The message.** NEWA's Pest Stage / Pest Status / Pest Management text for the window the count
    is in.
- **Used by:** every spray-timing decision. Of everything here, this is the most tightly tied to what
  a grower does.
- **Shown as:**
  - NEWA's **Results Table**, with columns DAILY / FROM JAN 1 / FROM BIOFIX 1 / FROM BIOFIX 2. It
    shows about 8 days around today, with forecast rows marked "Forecast", and has **Download CSV**.
  - A hidden **Results Graph**: accumulated degree days against date, with Download PNG.
  - The Management Guide table.
  - Source: https://newa.cornell.edu/codling-moth.
- **Server today:**
  - Degree days since biofix, the next milestone, and "in about N days" at this week's rate
    (`phenology.outlook`).
  - It projects from this week's rate, not from a weather forecast.
  - No CSV.

### 3. Weekly catch per trap, for each species
- **What:** moths per trap per week. Every threshold, biofix rule and network table is written in
  this unit.
- **Used by:** everyone.
- **Shown as:**
  - Older Cornell tables used per trap per day:
    - Scaffolds: "Number/Trap/Day" weekly, and "Avg/Trap/Day" in the season summaries.
    - The Hudson Valley lab: "# / trap / day", worked out as (trap A + trap B) / 2 traps / 7 days,
      with the raw counts in brackets ("OBLR (29/53)").
  - **Rule (MSU E-2720, non-Cornell):** "Do not total captures from more than one trap". Average
    them, or report each trap.
- **Server today:**
  - A count for each trap for this week (`services.week_counts`), and a daily bar chart on the trap
    page.
  - No history of weekly counts, and no per-day-rate view.

### 4. Weekly catch against the action threshold
- **What:**
  - **CM:** more than 5 per trap per week on a standard lure. In a mating-disruption block, any catch
    on a 1X lure means the disruption is failing.
  - **OFM:** more than 30 per trap per week in the first flight, more than 10 in later flights (LOF
    handout). NEWA marks more than 10 as high pressure.
  - **OBLR:** no trap threshold.
- **Follow-up:** CCE's "Modified PETE" model (Breth, NY Fruit Quarterly 2009) adds a spray **200–250
  DD50 after any week over threshold**, on top of the biofix schedule
  ([PDF](https://db.nyfvi.org/documents/2402.pdf)).
- **Shown as:** weekly moths per trap against date, with a **horizontal threshold line**, and bars for
  the predicted egg hatch and spray-coverage windows (the same PDF, Fig. 2).
- **Trap size:** the thresholds were set on the small Pherocon IIB, and larger deltas catch more. There
  is no published correction.
- **Server today:** no thresholds.

### 5. Sampling counts that the trap timings trigger
- **What:** the trap and degree days only say *when to look*. The spray decision for OBLR, and the
  late-season decision for OFM, come from counting damage on the trees:
  - **OBLR:** the share of clusters (pink to bloom) or terminals (about 600 DD43) with live larvae.
    The threshold is 3%. NEWA's [sequential sampling form](https://file.nysipm.org/newa/OBLR-sampling-form.pdf)
    plots the running count of infested sites against the number sampled, with zones for "continue",
    "stop, don't treat" and "stop and treat", up to 100 samples. Resample about 100 DD later.
  - **OFM:** fruit inspections in July and late August. Under 2% damage means fewer sprays next year;
    5–10% means mating disruption plus 2–3 sprays.
- **Server today:** none.

---

## Tier 2: reported every week, and the context for reading it

### 6. First-capture date, kept apart from sustained-capture date
- **What:** the network publishes both for each site and species. They are usually about a week
  apart (Geneva OBLR 2024: May 20 and May 27).
- **Server today:** not stored separately.

### 7. Expected pest events: normal ± SD, in degree days and as a date
- **What:** Guidelines Table 7.1.4. Each event has a mean ± SD in DD43 and DD50 and a calendar date
  ± days. Examples:
  - CM first catch: 249 ± 55 DD50, about May 18.
  - OFM second flight start: 1180 ± 136 DD45.
  - CM 2026 second flight start: 1251 ± 223 DD50, about July 20.
- **Where it came from:** Scaffolds' "Coming Events: Ranges (Normal ±StDev)", which included ranges
  such as "CM 2nd flight peak 1931–2735 / 1278–1892".
- **Server today:** only the OFM second flight, from Jan 1 DD.

### 8. Degree days this year against last year and normal
- **What:**
  - Scaffolds gave the current DD43 and DD50 next to the same date last year, the Geneva normal, and
    a one-week-ahead prediction.
  - The network says it in prose ("well ahead of 15 and 30 year averages"), using Cornell's Climate
    Smart Farming DD calculator.
- **Server today:** none.

### 9. Bloom-stage dates, by cultivar
- **What:** 50% green tip, first blossom open, bloom and 90% petal fall, with McIntosh as the
  reference (NEWA record sheet, Table 1).
- **Why it matters:**
  - Generation 1 of OFM is timed by petal fall.
  - The plum curculio clock starts at petal fall.
  - OBLR overwintered larvae are sampled from pink.
  - The network's live dashboard has a phenology table: region, week, location, tree stage and % of
    buds.
- **Server today:** none. Plum curculio's petal fall is entered by hand.

### 10. Weather
- **What:** DD43 and DD50 per station, daily highs and lows, and rain.
  - The Hudson Valley lab logs weekly and season rainfall.
  - The network's season summary plots daily highs and lows with rain bars for each of 8 NEWA stations,
    plus a monthly table.
- **Server today:**
  - Temperature and humidity per photo, from the trap's sensor or the nearest NWS station.
  - Daily highs and lows, and NEWA station import (`sentinel-server import-weather`).
  - No rain.

### 11. Season flight curves, for each site
- **What:** one chart per species and region. One line per site. Date on the x-axis (May to
  September). Weekly count on the y-axis, each point labelled. Missed weeks show as gaps.
- **Source:** 2025 network season summary, nine charts
  ([link](https://blogs.cornell.edu/treefruitpests/uncategorized/2025-season-summary-%f0%9f%8d%8e)).
- **What the charts leave out:** degree days, thresholds and earlier years.
- **Summary figures (in prose):**
  - Peak.
  - Flight spread ("very spread out and quite low").
  - A third generation, "becoming more common with longer, warmer falls".
- **Server today:** a daily bar chart per trap. No season curve for each site, and no comparison
  between sites.

### 12. The network's live dashboard
- **What:** the Looker Studio dashboard "New York Apple Pest Monitoring Report", embedded at
  https://blogs.cornell.edu/treefruitpests/.
- **Filters:** year (2024–26), region, species and location.
- **Views:**
  - **A line chart, "Mean Trap Catch Values":** ISO week (11–41) against count. It may be a sum
    rather than a mean *(unverified)*.
  - **A bubble map, "Trap Catch Densities".**
  - **A pivot table:** species → region → location in rows, week-ending dates in columns.
- **"-" and "0" mean different things:** "-" is no report, and "0" is checked and nothing caught.
- **What it lacks:** no degree days, thresholds, biofix markers or overlays of earlier years.
- **Server today:** a map of traps for setup. No way to compare traps across a region.

---

## Tier 3: records required for audits and certification

### 13. Trap and block metadata
How many of the forms we found record each field:

| Field | Sources that record it | Server today |
|---|---|---|
| Date checked | All | Yes, each photo has a time |
| Block, farm or site | About 15 of 17 | `Trap.block` |
| Count per species per trap | 8 of the 10 trap sources | Yes |
| Trap ID or location | NEWA sheet, IPM Institute form, MSU, CAPS | Trap ID, lat/lon |
| Cultivar | NEWA sheet, Hudson Valley lab, Eco Apple block list (block, cultivar, acres, bushels) | No |
| Lure type and load (1X, 10X, CM-DA) | USU only as a field. Eco notes catches "vary depending on … lure type and whether mating disruption is in use" | Species only, per liner |
| Lure change date | USU (replaced every 30 or 60 days) | Recorded when it comes with a new liner |
| Liner change | USU and NC State, as guidance ("when full or dirty") | Yes (`Card`) |
| Mating disruption status and product | Elements IV.B.3. Eco wants it in spray records | No |
| Observer or scout | IPM Institute template only | Who reviewed each detection |
| GPS, edge vs interior, canopy height, tree system | No form records these | lat/lon |

**Forms behind the table:**
- **IPM Institute monitoring form** (non-Cornell, the Eco Apple resource;
  [PDF](https://ipminstitute.org/wp-content/uploads/2022/10/Record-Keeping-and-Monitoring-Insect-Form.pdf)):
  Date | Trap Station ID | STLM | RBLR | CM | OBLR | OFM | PC | AM-Red Sphere | AM-Yellow Card.
- **Hudson Valley lab report:** also logs trap-set dates, "First Flt." flags and crop stage for each
  cultivar.

### 14. What certification and IPM scoring require of trap records
- **Eco Apple / Red Tomato** (IPM Institute, non-Cornell; Core Protocol v3.5, Apple Supplement v3.8,
  2026):
  - **What scouting reports must hold:** weekly "Trap counts, date, block(s), pest and result, e.g.,
    captures per trap".
  - **What auditors want:** "well-organized data sheets with trap counts and dates of monitoring".
  - **CM:** trap counts in the reports, and the biofix date documented.
  - **OFM, LAW and OBLR:** the degree-day timing and sampling results documented.
  - **OFM summer generations:** can be timed at 1150–1200 and 2100–2200 DD45 from the first biofix,
    an alternative to resetting the clock each generation.
  - **Deadlines:** records due July 24 2026; final records in December.
- **Elements of IPM for Apples in NYS** (Cornell): doing 80% of the items that apply makes a crop
  "IPM-grown".
  - IV.3: keep "all monitoring information, sampling dates, pest or damage levels, trap catches,
    thresholds used for each block".
  - Also: the % of clusters infested (OBLR), use of mating disruption, and harvest fruit samples per
    block.

### 15. Spray records, which trap data justify
- **What:** the sprays a trap decides on must be recorded. Fields that recur across Elements IV.5,
  Eco Apple, GLOBALG.A.P. v5.2, NY DEC and federal rules:
  - date and start/end time
  - block and acres
  - product and EPA registration number
  - active ingredient
  - rate, method and target pest
  - re-entry and pre-harvest intervals (REI, PHI)
  - weather and wind
  - applicator
- **Why a trap system cares:** GLOBALG.A.P. wants the target pest ("justification") on every spray
  record. The trap's biofix, degree days and threshold are that justification.
- **How long records are kept:**
  - NY commercial applicators: 3 years, with an annual report due Feb 1.
  - Federal restricted-use pesticides: 2 years.
  - Federal worker-protection records: 2 years after the REI.
  - GLOBALG.A.P.: at least 2 years.
- **Server today:** out of scope. Nothing links a spray to a trap.

### 16. Harvest damage, for each block
- **What:**
  - **Elements:** "Sample fruit at harvest … to assess and record damage levels of direct-feeding
    pests". No sample size is given.
  - **Hudson Valley lab** (untreated Ginger Gold, 2016): damage by category, with "internal lep" at
    34% and CM, OFM and LAW lumped together.
  - **Utah State** (non-Cornell): 4 × 100 fruit after each generation, sorted into stings and entries,
    cut to confirm.
- **Server today:** none. This is the only check on whether trap-based decisions worked.

---

## Tier 4: season and multi-year analysis

### 17. Season total per trap, by orchard and year
- **What:** bar charts with orchard on the x-axis and "Avg. Total per Trap" on the y-axis, two years
  side by side, for OFM, CM and LAW. Also a chart of species by farm, showing which pest dominates
  where (Breth, NY Fruit Quarterly 2005,
  [PDF](https://nyshs.org/wp-content/uploads/2016/10/Using-Pheromone-Trapping-for-Better-Management-of-Worms-in-Fruit-2003-2004.pdf)).
- **Ranges seen:** OFM 16–568 per block, CM under 5 to 167.
- **What it's used for:** deciding which blocks get mating disruption or more sprays next year.

### 18. How well mating disruption works
- **What:**
  - The seasonal total per trap, compared farm × year × lure (CM 10X, L2, DA Combo) against a "No
    MD" average.
  - Year-over-year reduction: **92% in disrupted blocks against 58% in undisrupted ones** (2008 to
    2009; Breth, DeMarree, Agnello, Tee,
    [PDF](https://nyshs.org/wp-content/uploads/2016/10/4.Area-Wide-Mating-Disruption-of-Codling-Moth-in-New-York.pdf)).
  - Weekly counts were posted on a colour-coded kiosk for the neighbourhood. The bands red over 10,
    green 4–10, blue 1–3 and white 0 per trap per week come from the agent's reading and weren't
    rechecked.
  - Harvest damage (deep entries and stings) was reported alongside.
  - OBLR: disruption cut catch by 56–97% (Agnello et al. 1996).

### 19. Catch against fruit damage
- **What:** whether high catches predict damage.
  - The 2005 LOF study compared paired traps against the 8–10 per week threshold, with damage in
    check plots of 22% (2003) and 1% (2004).
  - Utah State (non-Cornell): about 0.1–0.2% injury per moth caught in DA or Combo traps.
  - A 2024 Cornell AgriTech trial reportedly found damage "doesn't always correlate with trap
    captures" *(snippet; source timed out)*.

### 20. Checking the models against what traps saw
- **What:**
  - **Biofix spread:** how far the biofix date varies across a region (WNY 2007: May 15 to June 5).
  - **Spray counts:** how many sprays each model recommended, against truckloads rejected for worms.
  - **Semios** (non-Cornell): cumulative % flight against DD, site by site, against the WSU model.
    The observed 50% flight came about 160 DD late, and up to about 500 DD late at some sites.
  - **NY trend:** more third generations.

### 21. Other species on the same liners
- **What:**
  - **Hudson Valley and Scaffolds tables:** about 13 species per site, including LAW, redbanded
    leafroller, STLM, tufted apple bud moth, variegated leafroller, spotted green fruitworm,
    Sparganothis, apple maggot, dogwood borer and BMSB.
  - **The network dashboard:** 12 species.
  - **OFM lures** catch LAW, and OBLR lures catch other leafrollers.
  - **The 2021 NY orchard CAPS survey** recorded non-target moths at some sites and sent suspect
    specimens to the diagnostic lab.
- **Server today:** classes `other_moth`, `other_insect` and `debris`. LAW isn't a class of its own.

---

## Tier 5: data quality (how far to trust a count)

### 22. No report vs zero
- **What:** the dashboard marks a missed check "-" and a check with nothing caught "0". A count is
  only meaningful if the trap was working.
- **Server today:** tracks trap health and offline events. Whether a zero day is shown differently
  from a no-photo day hasn't been checked.

### 23. A full liner
- **What:** Riedl 1980 found a Pherocon 2 trap caught fewer after **20–30 moths in total**, and a
  larger 1CP trap after 50–70. The cause was glue fouled by scales and dust; stirring the glue brought
  the catch back.
  - NC State (non-Cornell) uses about 10 liners per CM trap per season, and changes them weekly at
    peak flight or after petal-fall debris.
- **Server today:** a "card full" event exists. The 20–30 figure would scale with our liner's glue
  area.

### 24. Lure age
- **What:**
  - Red septa caught less than grey from **14 days** (Knight 2002, Washington).
  - Michigan changes red septa every 3 weeks in generation 1 and every 2 in generation 2.
  - NC State: L2 lures 8–12 weeks, leafroller lures 4–6.
  - Utah State: 10X every 3 weeks, 1X, DA and Combo every 8.
  - Cornell only says "as directed".
- **Server today:** a lure change is recorded with a liner. No warning when a lure gets old.

### 25. Trap density and position
- **What:**
  - Catch per trap rises with the area each trap draws from (Riedl).
  - Top-of-canopy traps catch more (Agnello 1996).
  - Delta traps catch about 2× what wing traps catch, with the same first-catch date (Fadamiro 2004,
    Minnesota).
  - Traps downwind of disrupted blocks read low.
  - Catches from traps set up differently can't be compared directly.

---

## Tier 6: possible only with a camera (Cornell doesn't use these yet)

Cornell has no published evaluation of a camera trap. The closest is Trapview in Italy
([PMC8453955](https://pmc.ncbi.nlm.nih.gov/articles/PMC8453955)), whose automatic CM counts did
poorly because similar-sized moths were mistaken for CM.

### 26. Exact first-catch night
- **What:** a weekly check can only say "sometime this week". Daily images pin the biofix to a night.
- **Evidence:** MSU and OSU found camera traps set the biofix more precisely. Default models were off
  by about −5 to +10 days *(snippet)*.
- **Server today:** each catch is dated to the photo it first appears in.

### 27. Arrival time and dusk temperature
- **What:**
  - CM fly around dusk and barely below about 55–60°F (Cornell and USU). UC sets biofix only on
    nights with a sunset temperature of 62°F or more.
  - OFM flight peaks around sunset, 2–3 hours before it in spring, with a lower limit of about 15°C
    *(snippet)*.
  - No source for OBLR.
- **What a camera adds:**
  - Daytime arrivals point to non-targets.
  - Zero nights can be explained as cold, calm (no pheromone plume) or rainy, rather than "no moths".
- **Server today:** each track has a first-seen time and each photo a temperature. Neither is shown
  this way yet.

### 28. Size, for telling species apart
- **Forewing length:**
  - CM: 6.5–11 mm
  - OFM: 5.0–6.5 mm
  - LAW: 4.0–5.5 mm
  - Cherry fruitworm: 3.5–5.0 mm
  - OBLR: male 7.5–11 mm, female 11.5–14 mm
  - Source: USDA TortAI.
- **What size can do:** help separate OFM from LAW and cherry fruitworm. Fresh LAW has a gold band
  that worn specimens lose.
- **Server today:** `Trap.px_per_mm` makes measuring possible.

### 29. Sex on CM-DA liners
- **What:** pear-ester lures catch females. In Washington they were 40–45% of the catch, and over 80%
  of those were mated (Knight & Light 2005).
- **Telling them apart:** a female's abdomen tip is pointed, with a heart-shaped egg-laying pad. A
  male's is blunt, with a black hair pencil on the hindwing.
- **Who records it:** only Utah State, which stops above about 40 moths per trap.

### 30. Cumulative % flight against degree days, for each trap
- **What:** emergence curves for each generation, fitted with a Weibull or cumulative-% curve
  (Evenden & Judd 1999 for OBLR; Semios for CM). This separates overlapping second and third flights,
  which NY now sees.

### 31. How long an identification stays reliable on the glue
- **What:** glue darkens specimens and hides features (USDA screening aids). The earliest clear image
  of each moth is the best one to classify. Nothing published says how fast this happens.

---

## What the ranking points to for the server

Items 3, 4, 1 and 6 are the core of what every Cornell product, form and audit asks for, and they
are cheap to add:
1. **A history of weekly catches per trap.** What growers, the network and Eco audits all expect.
2. **Threshold lines.** With the trap size noted.
3. **A biofix for each generation, with first capture kept apart from sustained capture.**
4. **A CSV export** in the network's layout: site, species, week ending, count, with "-" kept apart
   from 0.

After that, the most useful gap to fill is the bloom-stage dates (item 9). Items 26–29 are where a
camera beats a weekly check.

## Not verified or couldn't access
- The full current Cornell Pest Management Guidelines (paywalled).
- The Elements Excel worksheet, TracApple's field list, and the CCE LOF handouts doc_1079 and
  doc_1201 (downloads timed out).
- **Dashboard aggregation:** whether the network dashboard's "Mean Trap Catch" is a mean or a sum.
- **Kiosk bands:** the exact colour bands on the disruption kiosk.
- **From search snippets only:**
  - the MSU camera-trap biofix figures
  - the OFM flight-timing study
  - Rutgers' report columns
- **Not found anywhere:**
  - a Cornell key for moths caught in traps
  - an OBLR time of flight
  - any effect of the moon
  - how fast identification degrades on glue
