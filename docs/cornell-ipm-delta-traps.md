# How Cornell IPM runs delta traps for CM, OFM and OBLR

As of Dec 4 2026. A record of what Cornell IPM, NEWA and Cornell Cooperative Extension say about
pheromone delta traps for codling moth (CM), oriental fruit moth (OFM) and obliquebanded leafroller
(OBLR): how they set the traps up, check them, record the catches and turn them into spray timing.
The end of each section checks it against what the server does. The list of gaps is at the bottom.

How sure this is:
- **Read in full.**
  - NEWA's Quick Guide for Apple Insect Pests, May 2024 (the "Quick Guide" below).
  - The models built into NEWA's OFM and OBLR tools, pulled from the site's JavaScript.
  - The Cornell IPM fact sheets for CM and OBLR.
  - *Elements of IPM for Apples in NYS* ("Elements").
  - *Managing CM and OFM in Apples* (Breth, Agnello and Tee, CCE Lake Ontario Fruit, 2013; "LOF handout").
  - The NY Tree Fruit Pest Monitoring Network's weekly reports for 2024–25.
  - The 2023 and 2024 previews of the Cornell Pest Management Guidelines.
- **Not read.** The full current *Cornell Pest Management Guidelines for Commercial Tree Fruit
  Production*: it's paywalled, and the free preview leaves out the per-pest sections. Its numbers may
  differ from those here.
- **Labelled as non-Cornell.** Anything from another state is marked as such.

## Who does what

| Who | What they do with trap data |
|---|---|
| **Growers and consultants** | Hang the traps, check them weekly, and keep the records per block. Elements: "keep records of all monitoring information, sampling dates, pest or damage levels, trap catches, thresholds used for each block". |
| **NEWA** ([newa.cornell.edu](https://newa.cornell.edu)) | Weather-based models. Takes **only a biofix date** from the grower, never trap counts, and returns degree days (DD) since biofix with a management message for each DD window. More than 285 stations since the NYS Mesonet merged in (Sept 2024). A NEWA account saves your biofix dates. No public API found. |
| **NY Tree Fruit Pest Monitoring Network** ([blogs.cornell.edu/treefruitpests](https://blogs.cornell.edu/treefruitpests)) | CCE Lake Ontario Fruit, ENYCHP and Cornell IPM (Anna Wallis). Weekly reports, described below. Took over from the trap tables in *Scaffolds Fruit Journal*, which is now a podcast. |
| **Hudson Valley lab** (Peter Jentsch) | Blog and scouting reports. Gives catches as moths/trap/week or #/trap/day, and also tracks BMSB, spotted tentiform leafminer (STLM), lesser appleworm (LAW), redbanded leafroller and others. |

**What the network publishes each week.** One table per species: OFM, CM, OBLR, apple maggot, and
dogwood borer as a graph.
- **Rows** are sites, for example Geneva, Highland, LO-Wayne lake and inland, Clinton, Riverhead.
- **Columns** are weeks ("Week2 (Apr 22)"), each holding that week's catch. Totals don't add up over
  the season.
- **Two dates per site and species.**
  - *First capture*: the first moth caught.
  - *Sustained capture*: the first date of two weeks running with catches, which is the date
    entered into NEWA.
- **The DD context.** DD43 and DD50 for each station, and "upcoming pest events" with a mean ± SD in
  DD and as a calendar date (Guidelines Table 7.1.4).
- **The units are loose.** Some site values are fractions (4.5), and the reports don't say whether
  "per week" means per trap or per site.
- **Older units.** *Scaffolds* gave catches as moths/trap/day, read about twice a week.

## Setting up and checking the traps

| | CM | OFM | OBLR |
|---|---|---|---|
| Trap | Delta or Pherocon IIB | Large delta, wing or diamond. The thresholds were set on the **small IIB**, and a large delta catches more, with "no scientifically-based adjustment" (LOF handout) | Delta or IIB |
| Out by | Sources disagree: before first bloom (Quick Guide), about bloom (network), just after petal fall (fact sheet) | Pink, along with any mating-disruption dispensers | June 1 (Quick Guide), or about 700 DD43 from Jan 1. Mid-May in the Hudson Valley (fact sheet). The 2024 network caught the first one on May 13 |
| Where | Orchard edge, upwind side, near hedgerows; top third of the canopy | 5–6 ft high | About 60 ft into the block |
| Spacing | About 160 ft between CM traps; about 60 ft from other species' traps | — | About 160 ft between OBLR traps; about 60 ft from other species' traps |
| Density | In mating disruption: at least 1 per 5 acres, never fewer than 1 per 10. No figure without disruption | Without disruption: at least 1 per 10 acres with a history of damage, plus a few on the edges. With disruption: about 1 per 5 acres, plus traps upwind outside the block | Not stated |
| Check | At least weekly | **2–3 times a week until biofix**; Cornell gives no interval after that | At least weekly |
| Lure | Standard. In disruption: 10X or Trécé CM-DA Combo. A catch on a 1X lure in a disrupted block means the disruption isn't working | Standard, not long-life | Rubber septum |
| Lure and liner change | "As directed" / "follow manufacturers' guidelines". **No Cornell interval for any of the three.** | Same | Same |

Non-Cornell lure intervals, for reference: Utah State says 10X lures every 3 weeks, and 1X, DA and
Combo every 8 weeks, with liners changed when full. Ontario assumes about 6 weeks, and a new lure
between generations.

## Biofix

The Quick Guide gives one rule for all three moths: "mark 1st capture when you have captured more than
1 moth two weeks in a row". It treats "1st trap capture" and "1st sustained trap capture" as the same
thing. The network uses the first date of the first two weeks running with catches.

Other Cornell wordings exist:
- CM fact sheet: "first trap catch", and "first sustained" later on the same page.
- OBLR fact sheet: "first trap catch".
- Jentsch, for OBLR: catches "over two to three successive days".
- None of them say whether the count is per trap or summed over a block's traps.

When the grower enters no biofix, NEWA estimates one from historical DD records
([default-biofix-dates](https://newa.cornell.edu/default-biofix-dates/)), but still says "always use
your recorded biofix date". Historical averages, from Guidelines Table 7.1.4 and the network:

| | First catch, DD from Jan 1 | About |
|---|---|---|
| CM | 249 ± 55 DD50 (475 ± 85 DD43) | May 18 ± 7 d |
| OFM | 229 ± 44 DD45 | May 2 |
| OBLR (Geneva) | 884 ± 90 DD43 | June 9 ± 6 d |
| LAW (caught in OFM traps) | 420 DD43 | May 13 ± 12 d, close to the OFM first-flight peak (May 15) |

**In our code.** `phenology.sustained_biofix` takes 2 or more moths a week, two weeks running
(Monday–Sunday weeks), counted per trap, and returns the first catch of the first of those weeks. That
matches the Quick Guide. A date a person enters wins over the automatic one, as NEWA advises. The
comment on OBLR in `phenology.py` says NEWA's OBLR page doesn't define biofix. That is out of date:
NEWA's OBLR tool asks for "First Trap Catch of the First Summer Generation", and the Quick Guide
glossary covers it.

## Degree days

NEWA uses Baskerville-Emin single-sine DD with a lower threshold only, and states no upper cutoff.
Bases: CM 50°F, OFM 45°F, OBLR 43°F. Our `be_degree_days` matches this.

### CM (DD50 after biofix)

| DD | NEWA / Cornell |
|---|---|
| 50 | Egg laying begins; materials that must be on before egg laying (50–75) |
| 100–200 | Materials aimed at early egg laying. The network says 150–175, and Rimon only once a season in NY |
| 220 | First eggs hatch |
| 250 | First spray (about 3% hatch); second 10–14 days later. Light pressure: one spray at 360 (fact sheet). Elements gives 250–360 |
| 1200–1370 | **Second generation**: 1260 (fact sheet), 1260–1370 (Elements), 1200–1250 or 200–250 after the second flight starts (network). NEWA also takes a second-generation biofix |

There are usually 2 flights a year, sometimes 3. The second starts early to mid July and the third
mid-August. Table 7.1.4 for 2026: first flight ends at 1011 ± 187 DD50 (about July 6); second flight
starts at 1251 ± 223 DD50 (about July 20).

**In our code.** The milestones at 50, 100, 220 and 250 match. **Nothing after 250**, so the second
generation never shows.

### OFM (DD45, and the biofix **resets each generation**)

NEWA's OFM tool takes up to three biofixes, "First Trap Catch of the 1st / 2nd / 3rd Generation", and
runs a separate clock from each:

| Generation | DD after that generation's biofix | NEWA |
|---|---|---|
| 1 | 0–150 | Egg hatch begins at petal fall; petal-fall spray |
| 1 | 151–375 | 50–60% hatched; second spray 10–14 days after petal fall |
| 1 | 376–801 | First flight ends; too late to spray |
| 1 | 802+ | Second flight starts; enter the second biofix |
| 2 | 0–179 | Too soon. First eggs hatch at 150–200 |
| 2 | 180–235 | About 10% hatch: first spray |
| 2 | 236–680 | Peak; second spray 10–14 days later |
| 2 | 681–1030 | Too late |
| 2 | 1031+ | Third flight starts |
| 3 | 0–235 | 10% hatch: spray |
| 3 | 236–1129 | Declining; late cultivars may need another spray |
| 3 | 1130+ | Season over |

Other Cornell figures:
- **Guidelines.** Summer-generation sprays at 175–200 DD45 after each sustained catch, repeated
  every 10–14 days.
- **Elements.** First generation at 350–375 DD45.
- **Expected flights, from Jan 1 (Table 7.1.4).**

  | Flight | Starts | Peaks | Ends |
  |---|---|---|---|
  | 1st | — | 369 DD45 | 825 DD45 |
  | 2nd | 1180 ± 136 DD45 (about June 29) | — | — |
  | 3rd | 2275 ± 290 DD45 (about Aug 9) | — | — |

  The Quick Guide puts the second flight at 1000–1400 DD45 from Jan 1.

**In our code.** The OFM milestones (50, 200, 965) come from UC IPM (California and Michigan
validation). Cornell's model doesn't use them:
- Cornell times the first generation by **bloom stage** (petal fall).
- It expects the second flight at about **802**, not 965.
- It **restarts the clock** at each generation's sustained catch.

The server keeps one biofix a season and shows Jan 1 DD for the second flight, so it can't give the
summer spray timings Cornell growers use.

### OBLR (DD43 after biofix)

NEWA's OBLR tool:

| DD | NEWA |
|---|---|
| 0–250 | Moths flying; peak flight usually within 2 weeks of first catch |
| 251–450 | First hatch at about 350. Sprays here only for blocks with a history of damage (360 in Elements); second spray 10–14 days later |
| 451–599 | Peak hatch, about 25% hatched |
| 600–699 | About half hatched. **Sample terminals; threshold 3% infested** |
| 700–850 | Fruit damage starting |
| 851–1334 | Too late; larvae too large |
| 1335–1741 | Second flight |
| 1742–2126 | Second-flight peak: look in fruit clusters for small larvae |
| 2576+ | Season over |

**In our code.** The milestones at 350 and 600 match. Nothing about "too late" after 850, and nothing
about the second flight.

## Catch thresholds

| | Cornell | Notes |
|---|---|---|
| CM | "Provisional 'ballpark'" of **5 moths/trap/week** on standard lures. Jentsch: above 5 is a high-pressure block needing 2–3 first-generation sprays; below 5, one granulosis-virus spray at 350 DD | No Cornell number for 10X or CM-DA lures in disrupted blocks; there, any catch is a warning. Penn State (non-Cornell): 5/trap/week, spray in 5–8 days |
| OFM | LOF handout: **more than 30/trap/week in the first flight, more than 10 in flights 2–4** is "potentially treatable". NEWA: more than 10/trap/week marks a high-pressure block (and possible OP/pyrethroid resistance) | Set on the small IIB trap. A high catch doesn't mean spray now: spray 3–4 days after the peak, or 7 days after the flight starts |
| OBLR | **None from trap catch.** Traps only set the biofix. Spray decisions come from **sampling**: 3% of blossom clusters with live larvae at pink to bloom (overwintered larvae), and 3% of terminals at about 600 DD (summer) | NEWA's sequential sampling form: 10 clusters per tree, every other tree, at most 100 samples; resample after about 100 DD |

**Fruit and shoot checks** close the loop:
- **OFM.** Inspect fruit in July and late August. Under 2% damage after a high-pressure year allows
  fewer sprays. Over 5–10% damage calls for mating disruption plus 2–3 sprays (LOF handout).
- **All three.** Elements asks for harvest fruit samples per block. Cornell gives no sample size or %
  threshold for CM.

**In our code.** The dashboard shows each trap's catch for the week but no threshold, and no
per-trap-per-week history that could be compared with one.

## What this means for us

1. **Weekly catch per trap is the number everyone uses.** It's what the thresholds, the biofix rule
   and the network tables are written in. The server already counts it. It should keep a history of
   it per trap, and show the CM (5) and OFM (30, then 10) lines with the trap size noted.
2. **Each generation has its own biofix.** OFM in particular: three biofixes, each starting its own
   clock. CM: an optional second biofix, or 1260 DD from the first. OBLR: the second flight at 1335 DD.
   The server's one-biofix-a-season model would need a per-generation biofix to match NEWA.
3. **The OFM milestones should follow NEWA, not UC IPM**, since NEWA is what NY growers and
   extension staff read. This is a change to how the traps' advice behaves, so per CONTRIBUTING it
   needs the other person to look.
4. **Lesser appleworm lands on OFM liners.** Its first catch sits on top of the OFM first-flight peak,
   so a classifier that calls LAW "OFM" would set the OFM biofix early. Cornell gives no written key,
   only photos (LOF handout Fig. 4). The one field study of a commercial camera trap (Trapview, Italy;
   [PMC8453955](https://pmc.ncbi.nlm.nih.gov/articles/PMC8453955)) found poor automatic CM counts,
   mainly because similar-sized moths, OFM among them, were mistaken for CM. We found no Cornell or NY
   evaluation of any camera trap.
5. **The big delta changes the thresholds.** The thresholds were set on the small Pherocon IIB, and
   our liner is a large delta insert. Cornell says there is no scientific correction factor, so any
   threshold we show should say so.
6. **What NEWA can't take is our opening.** NEWA accepts only a typed-in biofix, so we could hand it
   ours. The network's tables, though, are typed in by people each week. A camera trap's weekly counts
   and sustained-catch dates are exactly the columns they publish.
7. **Lure and liner age aren't tracked.** Cornell defers to the manufacturer. The server records a lure
   change with a new liner but doesn't warn when a lure is old. Utah State's 3- and 8-week figures, or
   the label, would be the basis.

## Where Cornell's sources disagree or say nothing

- **When CM traps go out:** before bloom, about bloom, or after petal fall.
- **The biofix rule:** first catch, more than 1 moth two weeks running, any catch two weeks running,
  or 2–3 successive days. Per trap or per block is never stated.
- **CM first spray:** 230–250, 250, 250–360 or 360 DD. **CM second generation:** 1200–1250, 1260 or
  1260–1370 DD.
- **The CM threshold:** "5 CM per trap" with no time unit on the fact sheet, against 5/trap/week
  elsewhere.
- **The OFM threshold:** 30/week in the first flight (LOF handout) against 10/week as "high pressure"
  (NEWA).
- **Never stated:**
  - lure or liner change intervals
  - the trap check interval after OFM biofix
  - trap density without mating disruption
  - an upper DD cutoff
  - a correction for large traps
  - written OFM-vs-LAW features
- **What the network's numbers mean:** whether "per week" is per trap or per site, and why some values
  are fractions.

## Sources

- NEWA Quick Guide for Apple Insect Pests (Wallis, May 6 2024):
  https://file.nysipm.org/newa/NEWA-Quick-Guide-for-Apple-Insect-Pests-20240507.pdf
- NEWA tools: https://newa.cornell.edu/codling-moth, https://newa.cornell.edu/oriental-fruit-moth,
  https://newa.cornell.edu/obliquebanded-leafroller.
  [Degree days](https://newa.cornell.edu/about-degree-days),
  [default biofix dates](https://newa.cornell.edu/default-biofix-dates/),
  [OBLR sampling form](https://file.nysipm.org/newa/OBLR-sampling-form.pdf)
- Cornell IPM fact sheets:
  [CM](https://cals.cornell.edu/new-york-state-integrated-pest-management/codling-moth-cydia-pomonella),
  [OBLR](https://cals.cornell.edu/integrated-pest-management/outreach-education/fact-sheets/obliquebanded-leafroller-choristoneura-rosaceana-fruit-ipm-fact-sheet)
- Elements of IPM for Apples in NYS: http://hdl.handle.net/1813/42717
- Breth, Agnello and Tee, *Managing Codling Moth and Oriental Fruit Moth in Apples* (CCE LOF, 2013):
  https://rvpadmin.cce.cornell.edu/uploads/doc_72.pdf
- Agnello, *Eastern NY IPM Training: Orchard Pests Review*: https://rvpadmin.cce.cornell.edu/uploads/doc_297.pdf
- Cornell Pest Management Guidelines, Tree Fruit previews (Table 7.1.4):
  https://cropandpestguides.cce.cornell.edu/Preview/2023/2023_Tree_Fruit_Preview.pdf
- NY Tree Fruit Pest Monitoring Network: https://blogs.cornell.edu/treefruitpests/?p=350,
  https://blogs.cornell.edu/treefruitpests/uncategorized/weekly-report-6-17-24
- Jentsch lab: https://blogs.cornell.edu/jentsch/
- Non-Cornell:
  - [Utah State CM monitoring](https://extension.usu.edu/planthealth/ipm/files/veg-fruit-resources/res07-cm-monitoring.pdf)
  - [Penn State CM](https://extension.psu.edu/tree-fruit-insect-pest-codling-moth)
  - [Ontario pheromone traps](https://www.ontario.ca/page/pest-monitoring-proper-use-pheromone-traps)
  - [Trapview evaluation](https://pmc.ncbi.nlm.nih.gov/articles/PMC8453955)
