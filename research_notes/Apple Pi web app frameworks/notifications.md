# Alerts, notifications and scheduled reports for Orchard Sentinel (checked 2026-12-04)

Scope: free or low-cost ways for a small FastAPI app on a Raspberry Pi 5 to send threshold alerts, device alerts, weekly reports and account emails to US (New York) farmers. All pages were checked 2026-12-04 unless a different date is given.

## Transactional email: providers, free tiers, deliverability, and whether the Pi can send mail itself

### Takeaway
Resend's free plan (3,000 a month, 100 a day, 3 domains) or Brevo's (300 a day) is plenty for a capstone. For production, Amazon SES at $0.10 per 1,000 emails is the cheapest option, and Postmark ($15 for 10k) is the deliverability-first choice. SendGrid no longer has a permanent free plan. The Pi should send through one of these providers' APIs or SMTP from the team's own domain, with SPF, DKIM and DMARC set up. It should never send mail directly.

### Cited Findings
- A comparison checked 2026-10-25 lists these free plans:
  - Resend: 3,000 a month, 100 a day cap, 3 domains, and received mail counts toward the quota. Paid starts at $20 for 50,000.
  - Brevo: 300 a day after account approval. Paid starts at $9 for 5,000.
  - SMTP2GO: 1,000 a month. Paid starts at $10 for 10,000.
  - MailerSend: 500 a month, 1 domain, 100 API requests a day. Paid starts at $7 for 5,000.
  - Mailgun: 100 a day, 1 domain, 1-day log retention. Paid starts at $15 for 10,000.
  - Postmark: 100 a month with no overage. Paid starts at $15 for 10,000.
  - SendGrid: 60-day trial only, 100 a day. Essentials costs $19.95 a month.
  - Cloudflare Email Sending: sends only to verified addresses on its free plan, and the domain must use Cloudflare DNS. Paid starts at $5 for 3,000.
  - Source: [MarkRelay free plan comparison](https://markrelay.com/research/free-transactional-email-api-plans-compared)
- Several 2026 comparison articles say SendGrid's permanent free plan ended in May 2025 and new accounts now get a 60-day trial. They also list Mailjet at about 6,000 a month and Mailtrap at 4,000 a month (150 a day). These are secondary sources, and Mailjet was not checked on its own pricing page. — [freetier.co](https://freetier.co/articles/free-email-sending-tiers-2026); [SuprSend](https://www.suprsend.com/post/best-transactional-email-services); [Dreamlit](https://dreamlit.ai/blog/best-transactional-email-services)
- Amazon SES pricing page:
  - $0.10 per 1,000 outbound emails (à la carte) and $0.12 per GB of attachments.
  - Dedicated IP is $24.95 a month.
  - New AWS customers get up to $200 in Free Tier credits that can apply to SES. The free plan lasts 6 months, and credits must be used within 12 months.
  - Virtual Deliverability Manager costs $0.07 per 1,000 emails.
  - The older "3,000 a month free for 12 months" figure some articles still quote is out of date.
  - Source: [AWS SES pricing](https://aws.amazon.com/ses/pricing/)
- Secondary sources disagree on SES's free tier: some say there is none, others say 3,000 a month. The AWS page above is authoritative. — [freetier.co](https://freetier.co/articles/free-email-sending-tiers-2026)

### Inferences
- Volume estimate: about 50 farms × (1 weekly report + roughly 5 alerts a week + account emails) comes to about 1,500 emails a month. That fits Resend's free plan, but Resend's 100-a-day cap could be hit if every farm's weekly report goes out on the same morning. Staggering sends or using Brevo (300 a day) avoids that. SES would cost cents a month.
- PDF or CSV attachments work with all of these APIs. On SES they are billed per GB, which is negligible here.
- Why the Pi must not send mail directly from campus or home (from general knowledge; I did not fetch a source):
  - Residential and campus IPs are usually on blocklists such as Spamhaus PBL.
  - Many ISPs and campus networks block outbound port 25.
  - The Pi has no matching reverse DNS (PTR) record, and a new IP has no sending reputation.
  - Gmail and Yahoo bulk-sender rules (2024) require SPF, DKIM and DMARC alignment.
  - Result: mail from the Pi would land in spam or be rejected.
- What to do instead: buy a domain, set SPF, DKIM (provider CNAMEs) and DMARC (`p=none`, then tighten), and use a subdomain such as `mail.applepi.farm` to keep reputation separate.
- Recommendation: Resend for the capstone (simple API, Python SDK). Move to SES when this becomes a product, or use Postmark if paying about $15 a month for top inbox placement is acceptable.

### Gaps
- Not verified on the providers' own pages: Brevo's monthly cap, Mailjet's current free tier, and MailerSend's attachment limits.
- I fetched no primary source on Gmail/Yahoo sender requirements or residential-IP blocklisting.

## Web push (pywebpush/VAPID), iOS PWA support, OneSignal/FCM, self-hosted ntfy and Gotify

### Takeaway
Standard Web Push with VAPID (pywebpush) is free and works on Android, desktop and iOS 16.4 and later, but on iPhone only after the farmer adds the site to the Home Screen and taps an in-app button to allow notifications. OneSignal's free plan still covers web push. ntfy is good for the team and ops alerts but adds friction for farmers.

### Cited Findings
- iOS and iPadOS 16.4 and later support Web Push for web apps added to the Home Screen. — [WebKit: Web Push for Web Apps on iOS and iPadOS](https://webkit.org/?p=13878)
- How the permission request works on iOS:
  - A Home Screen web app can ask for push permission only in response to a direct user action, such as tapping a button.
  - Safari tabs and bookmarks can't ask at all.
  - If the user taps "Don't Allow", iOS never shows the prompt again for that web app.
  - Sources: [Apple developer docs](https://developer.apple.com/documentation/usernotifications/sending-web-push-notifications-in-web-apps-and-browsers.md); [OneSignal iOS web push docs](https://documentation.onesignal.com/docs/web-push-for-ios)
- Declarative Web Push sends notifications without JavaScript or a service worker. It works for Home Screen web apps on iOS 18.4 and later, and it was covered at WWDC 2025. — [WebKit: Meet Declarative Web Push](https://webkit.org/?p=16535); [WWDC25 session 235](https://developer.apple.com/videos/play/wwdc2025/235)
- On iOS 26 and later, every site added to the Home Screen opens as a web app by default. This comes from a secondary source, and the same source says iOS 27 brought no new Home Screen web-app features. — [firt.dev iOS PWA notes](https://firt.dev/notes/pwa-ios/)
- OneSignal free plan:
  - Since Sept 1 (new organizations) and Oct 1 (existing ones), mobile push and in-app messages are capped at 1,000 monthly active users.
  - Web push stays free with unlimited subscribers, but each send is capped at 10,000 subscribers.
  - Sources: [OneSignal blog: what's changing on the free plan](https://onesignal.com/blog/whats-changing-on-onesignals-free-plan/); [OneSignal pricing guide](https://onesignal.com/blog/understanding-onesignals-pricing)
  - A competitor says Growth costs $19 a month plus $0.012 per MAU. I did not check this on OneSignal's pricing page. — [Pushwoosh](https://www.pushwoosh.com/blog/onesignal-free-plan-changes/)
- ntfy, self-hosted:
  - iOS needs `upstream-base-url: https://ntfy.sh`. The server sends only the message ID and a SHA256 hash of the topic URL to ntfy.sh, which wakes the iPhone through Firebase and APNs. The app then fetches the actual message from the self-hosted server.
  - Without that setting, iOS delivery can take 20–30 minutes or even hours.
  - On Android, Firebase is optional and needs a custom-built APK. Otherwise the app holds an "instant delivery" connection open.
  - Firebase topic throttling is undocumented, and ntfy blocks a visitor from Firebase for 10 minutes after a 429 error.
  - Source: [ntfy server config docs](https://docs.ntfy.sh/config/)

### Inferences
- Recommended web push path:
  - Use `pywebpush` with VAPID keys generated once and stored on the server, and store each PushSubscription (endpoint plus keys) per user and device in SQLite.
  - On a 404 or 410 response from the push service, delete the subscription.
  - Push goes through Apple, Google and Mozilla's push services, so it costs nothing and needs no third-party account.
  - The app must be served over HTTPS on a public hostname. The team's existing Tailscale Funnel URL qualifies.
- iOS onboarding: show farmers a short "Add to Home Screen, then tap Enable alerts" screen. Because "Don't Allow" is permanent on iOS, explain why before showing the system prompt.
- FCM (Firebase Cloud Messaging) is not needed for web push, since browsers already handle it. It only matters for a future native app or for ntfy's Android build.
- ntfy and Gotify suit internal ops alerts (trap offline, Pi disk full) for the team. For farmers, they mean installing a third-party app and subscribing to topics, which is worse than a PWA. Gotify has no iOS app (general knowledge, not verified).
- The project's own PWA push is better than OneSignal here: no vendor, no MAU limits, and the 10,000-per-send cap is irrelevant at this scale anyway.

### Gaps
- I did not fetch FCM pricing. My understanding is that FCM is free with no message charges, but that is not verified here.
- pywebpush's current version and maintenance status were not checked on GitHub or PyPI.
- I found no hard numbers for iOS web push payload size or rate limits.

## SMS: Twilio pricing, A2P 10DLC (2025–26), alternatives, email-to-SMS gateways

### Takeaway
Texting in the US now costs about $0.012–0.013 per segment all-in on Twilio, plus registration and number fees. Sending from a 10DLC long code requires A2P 10DLC brand and campaign registration, which has one-time fees and a monthly campaign fee, and toll-free verification is the other route. Free email-to-SMS gateways are gone: AT&T shut its gateway on 2025-06-17, T-Mobile stopped delivering in late 2024, and Verizon is phasing its gateway out through 2027-03-31. SMS should be a paid, opt-in add-on for urgent alerts only.

### Cited Findings
- Twilio US pricing page:
  - SMS costs $0.0083 per segment, outbound or inbound, and a failed message costs $0.001.
  - A local number is $1.15 a month and a toll-free number $2.15 a month.
  - Carrier fees per outbound SMS segment are AT&T $0.0035, T-Mobile $0.0045, Verizon $0.005, and others $0.0042, for both long-code and toll-free numbers.
  - There is a free trial with no credit card required, but no credit amount is stated.
  - Source: [Twilio SMS pricing, US](https://www.twilio.com/en-us/sms/pricing/us)
- A2P 10DLC fees, according to Twilio's support article (reflecting The Campaign Registry's 2025-08-01 increase):
  - Sole-proprietor brand: $4.50. Standard vetting: $41.50. Vetting appeal: $11.
  - Low-volume mixed campaign: $1.50 a month.
  - Twilio's product page still shows older figures: a $44 one-time standard brand fee, $15 campaign vetting and $1.50–$10 per campaign per month.
  - Sources: [Twilio support: 10DLC fees](https://support.twilio.com/hc/en-us/articles/1260803965530) (blocked my fetch with a 403, so these figures come from search snippets); [Twilio a2p-10dlc page](https://twilio.com/a2p-10dlc)
- Third-party sources quote yet other figures (a $46 brand fee and $15 vetting), so the fees conflict across sources. — [Message Central](https://www.messagecentral.com/10dlc); [Bandwidth](https://www.bandwidth.com/blog/how-to-register-with-10dlc-to-avoid-unnecessary-costs-in-2022/)
- Twilio A2P 10DLC docs:
  - A Sole Proprietor brand can send about 1,000 segments a day to T-Mobile (about 3,000 across carriers), with 1 campaign.
  - A Low-Volume Standard brand can send about 2,000 a day to T-Mobile (about 6,000 across carriers), with up to 5 campaigns.
  - Unregistered 10DLC traffic pays extra carrier fees.
  - Toll-free numbers and short codes sit outside 10DLC.
  - For one-time-code texts on 10DLC numbers, Twilio suggests its Verify product instead of A2P registration.
  - Source: [Twilio A2P 10DLC docs](https://www.twilio.com/docs/messaging/compliance/a2p-10dlc)
- Email-to-SMS gateways:
  - AT&T shut down email-to-text and text-to-email, including Cricket, on 2025-06-17. — [AT&T](https://www.att.com/StopEmail2Text); [Android Authority](https://www.androidauthority.com/atnt-email-to-text-feature-shutdown-3539223/)
  - Verizon is shutting down email to Vtext.com and VZWPix.com and expects to finish by 2027-03-31; some senders may lose access earlier. — [Verizon notice](https://www.verizon.com/support/vtext-vzwpix-shutdown/)
  - T-Mobile reportedly stopped delivering in Nov–Dec 2024 without a formal announcement. This comes from a secondary source only. — [SMSEagle](https://www.smseagle.eu/2025/05/08/no-support-for-email-to-text-from-att-verizon-and-t-mobile-what-are-your-alternatives/)

### Inferences
- Example cost: one SMS alert to Verizon costs about $0.0083 + $0.005 ≈ $0.013. A farm getting 30 urgent alerts a season costs about $0.40 in messages. The fixed costs dominate: $1.15 a month for the number, plus 10DLC brand, vetting and campaign fees (roughly $5–60 one-time and $1.50–10 a month, depending on which figures are current).
- A capstone without a registered business can use the Sole Proprietor brand path or a toll-free number with verification. A real LLC should register a Low-Volume Standard brand.
- Opt-in consent records and STOP/HELP handling are required for campaign approval, so build them in from the start.
- Not researched in this pass (no pricing fetched): Telnyx, Plivo and Vonage are typically cheaper per segment than Twilio but pass through the same 10DLC and carrier fees. AWS End User Messaging SMS (formerly SNS/Pinpoint SMS) also requires 10DLC or toll-free registration.
- Do not build on email-to-SMS gateways.

### Gaps
- I found no current per-segment pricing for Telnyx, Plivo, Vonage or AWS End User Messaging.
- I did not confirm the exact current standard brand and vetting fees from a page I could fetch (Twilio support returned 403).
- Toll-free verification rules and timelines were not checked.

## Notification orchestration (Apprise, Novu, Knock): worth it?

### Takeaway
Not for now. Hosted orchestrators have about 10,000 free messages or runs a month but add a vendor and a learning curve for what is three channels. A small in-house `notify()` module with a SQLite outbox is enough. Apprise is a reasonable zero-cost library for ops and team alerts.

### Cited Findings
- Knock:
  - The free Developer tier covers 10,000 notifications a month, with unlimited channels and workflows.
  - It bills per message, meaning one delivery to one user on one channel.
  - Starter costs $250 a month for 50,000 messages.
  - These are third-party summaries; Knock's own pricing page was not fetched.
  - Sources: [Courier: Knock pricing](https://www.courier.com/guides/knock-pricing); [Courier: Knock vs Novu](https://www.courier.com/guides/knock-vs-novu)
- Novu Cloud:
  - Free covers 10,000 workflow runs a month and 20 workflows, with 30-day inbox history.
  - Pro starts at $30 a month.
  - One 2026 teardown argues the free tier isn't production-ready.
  - These are third-party summaries.
  - Sources: [Courier: Knock vs Novu](https://www.courier.com/guides/knock-vs-novu); [dev.to Novu pricing teardown](https://dev.to/beton/novu-pricing-teardown-2026-2oag)

### Inferences
- Apprise (Python, MIT-licensed, from general knowledge) sends to more than 100 services through URL strings such as `ntfys://`, `mailto://`, `discord://` and `tgram://`. It suits team and ops alerts from the hub and server, but it does not manage per-user preferences, digests or delivery tracking.
- Novu is open source and self-hostable, but it needs MongoDB, Redis and several services, which is heavy for a Pi 5 already running inference.
- Revisit Knock or Novu only if the project adds a native app, in-app inbox, or many channels.

### Gaps
- I did not fetch Knock's or Novu's own pricing pages, nor Apprise's GitHub page (version, maintenance), in this pass.

## Scheduling per-user reports, avoiding duplicate sends, digesting alerts, and what NEWA, Trapview and Semios do

### Takeaway
Run one scheduler process, not one per web worker, and back it with a SQLite outbox that has a unique key, so each alert or report is sent exactly once even across restarts and retries. Debounce and digest alerts per farm. Comparable products send threshold and pest-pressure alerts by push, SMS and email, plus emailed summary reports.

### Cited Findings
- APScheduler 3.x FAQ:
  - Sharing a persistent job store between two or more processes "will lead to incorrect scheduler behavior", such as duplicate or missed runs, because there is no interprocess synchronization.
  - Recommended fix: run the scheduler in a dedicated process and talk to it over RPyC, gRPC or HTTP.
  - Source: [APScheduler FAQ](https://apscheduler.readthedocs.io/en/3.x/faq.html)
- Semios camera traps send daily images and pest counts, verified by machine learning and entomologists, plus pest-pressure alerts to desktop and mobile. Semios also sends summarized updates as emailed reports. — [Semios camera traps](https://semios.com/our-hardware/automated-camera-traps/); [Semios reporting tools](https://www.semios.com/solutions/reporting-tools)
- Trapview:
  - Its app offers push and SMS notifications.
  - An older (2016) Trapview post describes email alerts with pictures and warns that spam filters may strip images, so users should add the sender to their safe-senders list.
  - Sources: [Trapview App Store](https://apps.apple.com/ge/app/trapview/id963087576); [Trapview blog 2016](https://trapview.blogspot.com/2016)
- NY extension programs deliver time-sensitive tree-fruit pest reminders by text and email:
  - The Eastern NY Commercial Horticulture Program includes optional text alerts with its enrollment fee (the form shows $65 a year, from an older year).
  - The Lake Ontario Fruit Program offers "Fruit Facts" email reminders.
  - Sources: [ENYCHP enrollment](https://enych.cce.cornell.edu/event.php?id=921); [LOF enrollment](https://lof.cce.cornell.edu/enrollment.php)

### Inferences
- Scheduling for this app:
  - Run a single `sentinel-scheduler` systemd service, or one APScheduler `AsyncIOScheduler` in the FastAPI lifespan under a single uvicorn worker.
  - Every 5–15 minutes it should evaluate thresholds, then write rows to an `outbox` table with a UNIQUE `dedupe_key`, such as `f"{farm_id}:{rule}:{trap_id}:{season_day}"` or `f"weekly:{user_id}:{iso_week}"`, using `INSERT ... ON CONFLICT DO NOTHING`.
  - A sender loop delivers pending rows and records status, attempts and the provider message ID.
- Per-user schedules: store the user's preferred weekday, hour and time zone (America/New_York), and run an hourly job that picks up users whose local hour matches. That avoids a dynamic job per user.
- Neither arq (needs Redis) nor Celery is needed at this scale. Cron or a systemd timer calling a CLI works too, and the dedupe key keeps it idempotent.
- Avoiding alert fatigue:
  - Use hysteresis: alert when a count crosses N, and don't re-alert until it drops back below and crosses again.
  - Put a cooldown on each rule and trap, for example 24 h for device alerts.
  - Send biofix and spray-window alerts once per season or generation.
  - Route urgent alerts to push or SMS immediately, and fold lower-priority ones into a daily digest email. Offer quiet hours.
  - Let users choose channels per alert type.
  - Batch "trap offline" alerts per farm, with an offline period of a few hours before the first alert, because battery-powered ESP32 traps sleep.
- Weekly report: render HTML email with Jinja2. Generate the PDF with WeasyPrint (or attach a CSV only, which is lighter on the Pi), and link to the dashboard rather than embedding many images, since Trapview noted image stripping.

### Gaps
- I could not find NEWA's own alert or subscription mechanism. NEWA itself appears to be mainly a web tool. Check newa.cornell.edu directly.
- I found no documentation on how Trapview or Semios let users configure alert thresholds.
- I did not check APScheduler 4.x's release status. As of my knowledge it was pre-release with multi-scheduler data stores, but this is unverified.
