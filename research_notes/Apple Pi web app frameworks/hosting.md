# Hosting, deployment and security for the Apple Pi web app (researched 2026-12-04)

Scope: how to take the `apple-pi-server` (Pi 5, FastAPI + SQLite + ML pipeline, photos on disk, public via Tailscale Funnel today) to a farmer-facing public HTTPS site with login, backups and a path to cloud. All prices and limits were read on 2026-12-04 unless the note says otherwise. Many 2026 figures come from third-party blogs, and those are marked.

## 1. Exposing the Pi: Tailscale Funnel vs Cloudflare Tunnel vs Caddy + port forward vs VPS relay

### Takeaway
Funnel is fine for a demo but not for a product: it is still beta, has unpublished bandwidth caps, and works only on `*.ts.net` names, with no custom domain. Cloudflare Tunnel (free, custom domain, no inbound ports) is the best free next step. The catches are a 100 MB request-body cap on Free and a CDN term against serving video or large files, neither of which matters for JPEG trap photos. A cheap VPS running Caddy that relays over Tailscale to the Pi is the most portable choice and has no vendor terms on content.

### Cited Findings
- Funnel is "currently in beta" and available on all plans. It listens only on ports 443, 8443 and 10000, and works only with DNS names in the tailnet domain (`tailnet-name.ts.net`). Traffic "is subject to non-configurable bandwidth limits" whose size the docs don't state. It needs Tailscale ≥1.38.3, MagicDNS, HTTPS certs and the `funnel` node attribute. Frequent cert requests can hit Let's Encrypt rate limits, with a wait of up to 34 hours — [Tailscale Funnel docs](https://tailscale.com/kb/1223/funnel)
- One forum user saw about 1 Mbps over Funnel while streaming video. This is anecdotal, not an official figure — [Tailscale forum, "Bandwidth for free users?"](https://forum.tailscale.com/t/bandwidth-for-free-users/5242)
- A third-party guide concludes Funnel has "no custom domain support" and recommends a real reverse proxy "for anything you would call production". This is the guide author's opinion, not Tailscale's — [SSD Nodes: Funnel limits and ports](https://www.ssdnodes.com/learn/tailscale-funnel-limits-and-ports)
- Cloudflare Tunnel: the `cloudflared` daemon makes outbound-only connections, so the origin needs no public IP and its firewall can block all inbound traffic. Several connectors can serve one tunnel for redundancy — [Cloudflare docs, Connect networks](https://developers.cloudflare.com/cloudflare-one/connections/connect-networks/)
- Cloudflare request body limits: Free 100 MB, Pro 100 MB, Business 200 MB, Enterprise up to 5 GB — [Cloudflare Workers platform limits](https://developers.cloudflare.com/workers/platform/limits/)
- Cloudflare's Service-Specific Terms (last updated June 2, 2026): unless you are on Enterprise, serving video and other large files through the CDN requires paid services (Developer Platform, Images, Stream), and Cloudflare may limit CDN use otherwise — [Cloudflare Service-Specific Terms](https://www.cloudflare.com/service-specific-terms-developer-platform/). Cloudflare's blog says the content restriction applies only to the CDN — [Cloudflare blog: updated ToS](https://blog.cloudflare.com/updated-tos/)

### Inferences
- ESP32 photos are small JPEGs (hundreds of KB), far below the 100 MB cap, so the Cloudflare body limit and the "large files/video" term shouldn't bite. Serving a gallery of liner photos to farmers is ordinary web content. If photos later move to R2, serve them from R2, which is a Developer Platform product, rather than through the CDN cache of the Pi origin.
- Cloudflare Tunnel needs the domain's DNS on Cloudflare. A domain costs about $10–15 per year at registrars (Cloudflare Registrar sells at cost). I didn't fetch a price page, so treat that figure as approximate.
- Keep devices on the tailnet. Only the farmer-facing web UI needs to be public, and device uploads should keep going over Tailscale, not through the public tunnel. This lets you put tighter rules on the public hostname.
- Caddy with port forwarding needs a public IPv4 and a router you control. Campus networks (Cornell) and farm ISPs (often CGNAT or Starlink) usually provide neither, so this is the weakest option for a Pi. A VPS relay (Caddy on the VPS, `reverse_proxy` to the Pi's tailnet IP) gives you a custom domain, your own TLS and logs, and no third-party content terms. It costs about $4–6 per month (see Section 4).

### Gaps
- Tailscale doesn't publish Funnel's bandwidth number or a statement on production use. I didn't read the Tailscale ToS text itself.
- I found no official Cloudflare doc stating Tunnel-specific limits (connections, throughput) on the Free plan.

## 2. Pi 5 as a production server: storage, power, network, Docker, performance

### Takeaway
Boot and run from NVMe, not SD. SD cards are the usual failure point, and NVMe is several times faster, though the Pi 5's single PCIe lane caps it at a few hundred MB/s to about 900 MB/s. Add a UPS HAT or small UPS and an off-box backup. Expect the main uptime risk to be the network (campus or farm Wi-Fi, power), not the Pi itself. I found no published FastAPI + Postgres benchmark on a Pi 5.

### Cited Findings
- Pi 5 SD vs NVMe: about 100 MB/s from an SD card, against about 700–800 MB/s NVMe reads and about half that for writes, because of the PCIe limit — [How-To Geek via Yahoo Tech](https://tech.yahoo.com/computing/articles/does-raspberry-pi-5-nvme-230014482.html). QuestDB claims its drive "will exceed 2000mb/s". That conflicts with the Pi 5's x1 lane, so treat it as the drive's rating, not Pi throughput — [QuestDB: benchmark a Pi 5](https://questdb.com/blog/how-to-benchmark-raspberry-pi/)
- In a desktop test, Firefox launched in 5 s from SD and 4 s from NVMe, so the gain for app launches is modest. Sources cite long-term SD reliability as the main reason to switch, but none measure failure rates — [Android Authority](https://androidauthority.com/p-3423234)
- On server hardware, Postgres ran 9.2× more TPS on local NVMe than on EBS (16,030 vs 1,734 median). That shows storage latency dominates Postgres performance. It is not Pi data — [ClickHouse: Postgres on NVMe](https://clickhouse.com/blog/postgres-on-nvme)

### Inferences
- For a few farms, SQLite in WAL mode on NVMe is enough. Postgres becomes worthwhile for many concurrent writers or multi-tenant scale, or when the app moves to a managed DB (Section 4).
- Docker on arm64 is routine, since the official Python and Postgres images publish arm64 variants. The ML pipeline (torch, OpenCV) is the heavy part. Keep inference as a separate worker or container so the web tier stays responsive.

### Gaps
- I couldn't read the Raspberry Pi docs sections on PCIe Gen 2/Gen 3, the 27 W supply and the RTC battery (the page fetch was truncated). Check them at https://www.raspberrypi.com/documentation/computers/raspberry-pi.html.
- I found no FastAPI or Postgres benchmark on a Pi 5, and no measured SD failure rates. Run `pgbench` and `wrk`/`oha` locally if numbers are needed.
- I didn't research specific UPS HATs or campus network uptime.

## 3. Backups and photo object storage

### Takeaway
Use Litestream 0.5.x to stream SQLite to S3-compatible storage. It is mature again after a rough 0.5.0 launch in October 2025. Put photos on Cloudflare R2 (10 GB free, $0.015/GB-month after, zero egress) or Backblaze B2 (10 GB free, $6.95/TB-month, egress free up to 3× stored data). Back up the Pi's files with restic to the other provider for a second copy. Avoid MinIO for self-hosted S3: its community edition was stripped and then archived in 2025–2026. Garage or SeaweedFS are the self-hosted alternatives.

### Cited Findings
- Litestream 0.5.0 was released October 3, 2025, with a new LTX format. It can't restore from v0.3.x WAL backups, and `litestream wal` became `litestream ltx` — [Simon Willison](https://simonwillison.net/2025/Oct/3/litestream); [Fly.io: Litestream v0.5.0 is here](https://fly.io/blog/litestream-v050-is-here/)
- Early 0.5.0 had migration bugs, and one user advised waiting a release — [mtlynch: Hold off on Litestream 0.5.0](https://mtlynch.io/notes/hold-off-on-litestream-0.5.0/). Version 0.5.1 fixed `-if-replica-exists` and custom S3 endpoints — [Fly community: v0.5.1](https://community.fly.io/t/litestream-v0-5-1-released/26176). Version 0.5.4 added an experimental read-only VFS — [newreleases v0.5.4](https://newreleases.io/project/github/benbjohnson/litestream/release/v0.5.4)
- Cloudflare R2 free tier per month: 10 GB-month storage, 1M Class A ops, 10M Class B ops. Storage after that is $0.015/GB-month, and egress is free for all storage classes — [R2 pricing](https://developers.cloudflare.com/r2/pricing/)
- Backblaze B2: $6.95/TB per 30 days, the first 10 GB always free, egress free up to 3× average stored data then $0.01/GB. Class A/B/C API calls are free; Class D costs $0.004 per 10k beyond 2,500/day — [Backblaze pricing](https://www.backblaze.com/cloud-storage/pricing)
- MinIO removed most management features from the community web console in May 2025 — [Blocks & Files](https://blocksandfiles.com/2025/06/19/minio-removes-management-features-from-basic-community-edition-object-storage-code/). It entered "maintenance mode" around December 3, 2025, and stopped shipping binaries — [linuxiac](https://linuxiac.com/minio-ends-active-development/); [InfoQ](https://infoq.com/news/2025/12/minio-s3-api-alternatives/). The repo was later archived in 2026 (sources give February 12 or April 25) — [ItsFoss](https://itsfoss.com/news/minio-moves-away-from-open-source/); [Vonng blog](https://blog.vonng.com/en/db/minio-is-dead/)

### Inferences
- Sizing: at about 300 KB per photo, 10 GB holds about 33k photos. With 2 photos a day per trap, that is roughly 45 trap-seasons of 6 months before R2 charges start, and about $0.15/month per extra 10 GB.
- A simple, reliable stack: Litestream to R2 or B2 for the DB, `rclone sync` or app-level upload for photos, and nightly restic of `/etc`, the config and `flatfield.npz` to the other provider. Test a restore each term.
- Self-hosted S3 (Garage, SeaweedFS) on the Pi adds nothing here, because the data needs to be off the Pi.

### Gaps
- I didn't confirm the latest Litestream release number as of December 2026.
- I didn't fetch Garage or SeaweedFS status pages. Their current licence and status are unverified.

## 4. Cloud free and cheap tiers if the web app leaves the Pi

### Takeaway
Free PaaS tiers have shrunk in 2026. Fly.io has no free tier for new users, Railway gives a trial or about $1/month of credit, and Render's free services sleep after 15 minutes. Oracle's Always Free ARM allowance was reportedly halved. For a real product, the realistic cheap path is a small VPS (Hetzner CAX11, about €5.99/month after the 2026 increases) or Cloud Run for the web tier with Neon or Supabase Postgres and R2 photos. Cornell Red Cloud ($0.035 per core-hour) and the GitHub Student Pack credits can cover the capstone year.

### Cited Findings
- Fly.io: "no free tier for new users", only a trial — [Flavio Copes, free tiers checked Sep 2026](https://flaviocopes.com/hosting-free-tiers/); [DEV: Railway vs Render vs Fly 2026](https://dev.to/devtoolpicks/railway-vs-render-vs-flyio-for-solo-developers-in-2026-5ddf)
- Render free web services: 750 instance-hours a month, spin down after 15 minutes idle, about 1 minute cold start. One blog says free bandwidth was cut from 100 GB to 5 GB in April 2026 (unverified) — [Render article (vendor)](https://render.com/articles/platforms-with-a-real-free-tier-for-developers-in-2026); [Flavio Copes](https://flaviocopes.com/hosting-free-tiers/)
- Railway: a $5 trial for 30 days, then possibly a free plan with $1/month credit. Hobby is $5/month. Sources conflict — [Findstack](https://findstack.com/resources/railway-vs-render-vs-fly-io)
- Google Cloud Run free tier per month, per billing account: request-based billing gives 180,000 vCPU-seconds, 360,000 GiB-seconds and 2M requests. Instance-based billing gives 240,000 vCPU-s and 450,000 GiB-s — [Cloud Run pricing](https://cloud.google.com/run/pricing)
- Cloudflare Workers Free: 100,000 requests a day and 10 ms of CPU per request — [Workers limits](https://developers.cloudflare.com/workers/platform/limits/)
- Neon Free: 100 projects, 100 CU-hours per project per month, 1 GB storage per project (20 GB total), 5 GB egress, scale-to-zero after 5 minutes. Writes fail when over 1 GB, with no overage billing — [Neon plans/limits](https://neon.com/docs/introduction/limits); [Neon free-plan FAQ](https://neon.com/faqs/free-plan-limits-and-quotas)
- Supabase Free: 500 MB DB, 2 active projects, paused after about a week idle. This comes from a Neon-authored comparison, not Supabase docs — [Neon vs Supabase free plan](https://neon.com/guides/neon-vs-supabase-free-plan)
- Oracle Always Free Ampere A1: reportedly cut in 2026 to 1,500 OCPU-hours and 9,000 GB-hours a month (about 2 OCPU and 12 GB running continuously), with an effective date given as June 15 or August 18, 2026 — [InfoQ](https://infoq.com/news/2026/07/oracle-cloud-free-tier-limits/); [LinuxToday](https://www.linuxtoday.com/blog/oracle-quietly-cuts-free-tier-ampere-a1-resources-in-half/). Oracle's docs page may still say 4 OCPU/24 GB. Idle instances (95th-percentile CPU <20% over 7 days) may be reclaimed — [Oracle Always Free resources](https://docs.oracle.com/iaas/Content/FreeTier/resourceref.htm)
- Hetzner raised cloud prices on April 1, 2026 and again on June 15, 2026. CAX11 (ARM) went from 4.49 to 5.99 per month, excluding VAT and IPv4 — [Hetzner price adjustment docs](https://docs.hetzner.com/general/infrastructure-and-availability/price-adjustment/); [Northflank](https://northflank.com/blog/hetzner-cloud-server-price-increases). Cost-optimized CX/CAX plans were reported "Currently not available" in August 2026 — [Findstack](https://findstack.com/resources/hetzner-price-increase-2026)
- Cornell CAC Red Cloud moved to Compute Unit Bundle billing on June 25, 2026. One CPU core costs 1 unit/hour ($0.035/hour) and a T4 GPU costs 12 units ($0.42/hour). Exploratory accounts get 165 free compute hours and 50 GB — [CAC Red Cloud docs](https://portal.cac.cornell.edu/techdocs/redcloud); [CAC Red Cloud](https://cac.cornell.edu/RedCloud)
- The GitHub Student Developer Pack lists $200 DigitalOcean credit for 1 year, for new verified-student users. DigitalOcean's own page says $100 — [GitHub Education pack](https://education.github.com/pack); [DigitalOcean GitHub Students](https://www.digitalocean.com/github-students)

### Inferences
- The ML pipeline (torch detector + classifier) rules out most free PaaS tiers on memory alone (Render free about 512 MB). Keep inference on the Pi or a GPU or VPS worker, and move only the web, auth and DB tier to the cloud.
- A 2-core Red Cloud VM running all month costs about 2 × 730 × $0.035 ≈ $51/month (my arithmetic), more than Hetzner. It makes sense for university-hosted data or GPU retraining, not for the always-on web tier.
- Cloud Run is the best scale-to-zero option for a FastAPI container. Pair it with Neon (or Postgres on the VPS) and R2. SQLite doesn't fit Cloud Run's ephemeral disk.

### Gaps
- I didn't read the official Fly.io, Render or Railway pricing pages directly, so those figures come from 2026 blogs and vendor comparison articles.
- Supabase's official free limits were not verified.

## 5. Deploy and ops tooling: Compose, Coolify, Dokploy, Kamal, monitoring, errors, logs

### Takeaway
On a single Pi, plain Docker Compose with systemd and the existing `deploy.sh` and rollback-tag pattern is the lowest-overhead choice. Coolify runs on Pi 5 arm64 but idles at 0.5–1.2 GB RAM. For monitoring, Healthchecks.io (20 free checks) suits cron and heartbeat jobs (ESP32 and hub check-ins, backups), Uptime Kuma self-hosted (off the Pi) or a free uptime service can watch the public URL, and Sentry Developer (5k errors/month) or self-hosted GlitchTip can catch exceptions.

### Cited Findings
- Coolify runs on x86_64 and ARM64, including Raspberry Pi 4 and 5 — [Cherry Servers](https://www.cherryservers.com/blog/coolify-vs-dokploy)
- Community-reported idle RAM: Dokploy about 300–400 MB, Coolify about 500 MB–1.2 GB. Dokploy's ARM64 support is "not advertised in docs" per a vendor blog. Reports mention a January 2026 Coolify CVE batch and a Dokploy licence restructuring — [Cloudzy: Coolify vs Dokploy](https://cloudzy.com/blog/coolify-vs-dokploy/) (secondary vendor blog)
- Kamal runs nothing on the server except the app and kamal-proxy, and is laptop-driven with no UI — [DEV: self-hosted deployment tools compared](https://dev.to/ameistad/self-hosted-deployment-tools-compared-coolify-dokploy-kamal-dokku-and-haloy-2npd)
- Healthchecks.io: Hobbyist plan free with 20 checks, next tier $20/month — [Healthchecks.io pricing](https://healthchecks.io/pricing)
- Sentry Developer (free): 1 user, 5K errors and 5M spans per month, 50 replays. These come from third parties, not Sentry's page — [freetier.co](https://freetier.co/articles/free-error-tracking-monitoring-tiers-2026)

### Inferences
- The repo already has deploy scripts with auto-rollback and git tags (CONTRIBUTING.md). A PaaS UI on the Pi adds RAM and attack surface for little gain. Consider Coolify or Kamal only when moving to a VPS.
- Uptime monitoring must run off the Pi. Healthchecks.io pings from the server's own cron plus an external HTTP check covers "is it up" and "did the backup run".

### Gaps
- I didn't verify Uptime Kuma or GlitchTip current versions and arm64 images, or Sentry's official pricing page.
- I didn't research log aggregation (Loki, Better Stack free tier).

## 6. Security baseline and farm-data privacy expectations

### Takeaway
Use HTTPS at the edge (Cloudflare or Caddy), no inbound ports on the Pi (tunnel or tailnet only), and app-level login with rate-limited auth endpoints. Add standard security headers, Dependabot and CodeQL (already in CI), and backups that are encrypted at rest. For farm data, follow the voluntary Ag Data Core Principles (AFBF 2014, updated by Ag Data Transparent in 2024): farmers own their data, with notice, consent and choice for any secondary use, portability, deletion and retention terms, and anonymization rules. ADT certification exists for later.

### Cited Findings
- AFBF, with commodity groups and ag-tech providers, set out the "Privacy and Security Principles for Farm Data" in November 2014. They were updated in 2024 by Ag Data Transparent members — [Ag Data Transparent: updated principles (Feb 2024)](https://adt2018.squarespace.com/media/2024/2/26/updated-principles)
- The principles cover education, ownership, collection/access/control, notice, transparency and consistency, choice, portability, terms and definitions, disclosure, and data retention. The 2024 update added simple contracts and anonymization — [No-Till Farmer: new concepts](https://www.no-tillfarmer.com/blogs/1-covering-no-till/post/13390-new-concepts-in-the-updated-core-principles-for-ag-data); [ADT principles](https://adt2018.squarespace.com/principles)
- The principles are voluntary. ADT certifies companies, which "should strive" to put them in farmer contracts, and over 40 companies are reported certified — [ADT about](https://adt2018.squarespace.com/about); [AgWeb: 10 years of ag data](https://www.agweb.com/news/business/how-ag-data-has-changed-10-years-privacy-ai)
- With Cloudflare Tunnel, the origin can block all inbound traffic, since only traffic through Cloudflare reaches it — [Cloudflare docs](https://developers.cloudflare.com/cloudflare-one/connections/connect-networks/)

### Inferences
- Concrete baseline for this repo:
  - TLS only, with HSTS, CSP, X-Content-Type-Options, Referrer-Policy and frame-ancestors set in Caddy or FastAPI middleware.
  - Rate limiting on login and upload (Cloudflare WAF rate-limit rules or slowapi).
  - Session cookies with Secure, HttpOnly and SameSite.
  - Argon2 password hashing.
  - Per-farm tenant scoping on every query.
  - Device upload keys separate from user logins.
  - Unattended-upgrades on the Pi, SSH reachable only over the tailnet.
  - fail2ban or CrowdSec only if an inbound port is ever opened. With a tunnel, the edge WAF covers this.
  - `pip-audit` or Dependabot for Python deps, which CI already partly runs (CodeQL, Dependabot).
- Write a short farmer data policy in plain language: who owns trap photos and counts, no sale or sharing without opt-in, export on request, deletion when a farm leaves, and anonymized aggregates only with consent (for example for NEWA regional pest pressure).

### Gaps
- I didn't fetch the full 2024 principles text. Exact wording should come from agdatatransparent.com.
- I didn't check CrowdSec or fail2ban versions, or the Cloudflare free WAF rate-limit allowance.

<!-- Staged plan (summary for the report writer, drawn from the sections above):
Stage 0 (now, capstone): Pi 5 on NVMe + UPS; Cloudflare Tunnel on a team domain for the public UI (or keep Funnel for the demo); devices stay on Tailscale; Litestream -> R2/B2; photos mirrored to R2; restic nightly; Healthchecks.io + Sentry free.
Stage 1 (pilot farms): add a $5–6/mo VPS (Hetzner CAX11 or DO with Student Pack credit) as Caddy edge or move the web+DB there; Pi(s) become inference workers; Postgres when multi-tenant.
Stage 2 (product): containerised web tier on Cloud Run/VPS + managed Postgres (Neon) + R2 photos; inference on a GPU box or Red Cloud for retraining; ADT-style data terms. -->
