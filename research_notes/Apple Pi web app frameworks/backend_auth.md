# Backend framework, database and auth for the Orchard Sentinel farmer web app (researched 2026-12-04)

Context checked in the repo: `server/` is about 6,770 lines of Python (FastAPI + SQLAlchemy 2 + Alembic + Jinja, with an optional `postgres` extra already declaring `psycopg[binary]>=3.3.6`). It has no session, CSRF, rate-limit or scheduler library today (`server/pyproject.toml`).

Source quality: versions and dates come from PyPI, official docs or release pages unless marked "(secondary)". Many hosted-auth prices and identity-provider RAM figures exist only in third-party blogs. Those are flagged.

## Q1. Keep FastAPI, move to Django 6.x, or move to Litestar?

### Takeaway
FastAPI is current and actively released, but it gives you nothing for accounts, admin or tenancy. Its de-facto accounts library (FastAPI Users) is in maintenance mode. Django 6.x with django-allauth gives you nearly the whole required list out of the box: accounts, email verification, password reset, Google sign-in, passkeys, MFA, an admin panel and CSRF. That comes at the cost of rewriting about 6.8k lines and swapping SQLAlchemy/Alembic for the Django ORM. Litestar is still on 2.x and adds little here.

### Cited Findings
- FastAPI latest is 0.165.1, released 2026-12-03, MIT licence. It is still pre-1.0 versioning but releases frequently. — [PyPI fastapi](https://pypi.org/project/fastapi/)
- FastAPI Users 15.0.5 (2026-03-27) says: "This project is now in maintenance mode... we'll continue to provide security updates and dependency maintenance, no new features will be added". The maintainers are building an unnamed "new Python authentication toolkit that will ultimately supersede FastAPI Users". — [PyPI fastapi-users](https://pypi.org/project/fastapi-users/)
- Django 6.0 was released 2025-12-03. It added a built-in Tasks framework (task definition and queuing, but no production worker, and its built-in backends are for dev/test) and native Content Security Policy middleware (`SECURE_CSP`). — [Django 6.0 release notes](https://docs.djangoproject.com/en/6.0/releases/6.0/); [Django 6.0 released](https://www.djangoproject.com/weblog/2025/dec/03/django-60-released/); some users were disappointed that it has no DB backend or worker — [InfoQ](https://infoq.com/news/2026/01/django-6-release)
- Django 6.1 was released 2026-08-05. 6.0 now gets only security/data-loss fixes, until April 2027. — [Django 6.1 released](https://djangoproject.com/weblog/2026/aug/05/django-61-released); [6.1 release notes](https://docs.djangoproject.com/en/stable/releases/6.1)
- django-allauth latest is 65.20.0 (2026-10-16). WebAuthn security keys and passkey login arrived in 65.3.1 (2024-12-25), are off by default, and need `django-allauth[mfa]`. Headless mode (an API for SPA/mobile) needs `[headless]` and works with DRF/Ninja. A 65.19.4 (2026-09-17) security note says username-auth projects must remove `ModelBackend` from `AUTHENTICATION_BACKENDS`. — [allauth recent release notes](https://docs.allauth.org/en/dev/release-notes/recent.html); [2024 notes](https://docs.allauth.org/en/dev/release-notes/2024.html); [2025 notes](https://docs.allauth.org/en/dev/release-notes/2025.html); [allauth MFA docs](https://docs.allauth.org/en/latest/mfa)
- Litestar latest is 2.25.0 (2026-10-18), MIT. Its docs index already references "What's new in 3.0", but 3.0 is not on PyPI. — [PyPI litestar](https://pypi.org/project/litestar/); [Litestar docs](https://docs.litestar.dev/main/reference)
- Litestar has a built-in session auth backend that works with its session middleware, and an SQLAlchemy plugin (Advanced Alchemy). A third-party `litestar-auth` (3.3.0) adds users, OAuth and TOTP. — [Litestar security backends](https://docs.litestar.dev/2/usage/security/security-backends.html); [SQLAlchemy init plugin](https://docs.litestar.dev/main/usage/databases/sqlalchemy/plugins/sqlalchemy_init_plugin.html); [PyPI litestar-auth](https://pypi.org/project/litestar-auth/)

### Inferences
- What each framework gives out of the box for the stated needs:
  - Django + allauth: signup, email verification, password reset, Google/OIDC, passkeys and TOTP. Django adds admin, a CSRF middleware, session handling and per-model permissions.
  - FastAPI: none of these. You assemble them from pieces (see Q2).
  - Litestar: session auth and guards, but no accounts, admin or social login without third-party libs.
- None of the three provides multi-tenancy (org/farm membership + roles) out of the box. In every case it is about 3 tables (`org`, `membership(user, org, role)`, `invite`) plus a request-scoped "current org" check.
- Migration cost to Django: you would rewrite all routes, models (Django ORM instead of SQLAlchemy), migrations (Django migrations instead of Alembic) and tests. The ML pipeline modules can stay plain Python. A middle path is to keep FastAPI for the device upload API and the pipeline, and run a Django app for the people-facing site on the same Postgres DB. That gives two ORMs over one schema, which needs care. Mounting Django under FastAPI via ASGI is possible but unverified here.
- Recommendation for this team: if the capstone deadline matters most, stay on FastAPI and add hand-built session auth (Q2), because the existing code, tests and deploy scripts stay intact. If it is likely to become a product with a non-specialist team, Django + allauth + Django admin removes the most security-sensitive code you would otherwise write yourselves. Litestar is not worth a migration.

### Gaps
- No primary source checked for the Django Ninja latest version, or for Litestar 3.0's release date and contents.
- No measured effort figures for FastAPI→Django migrations. The estimate above is a judgement.

## Q2. FastAPI auth options, and sessions vs JWT

### Takeaway
For a server-rendered Jinja browser app, use server-side session cookies (an opaque random ID in an `HttpOnly; Secure; SameSite=Lax` cookie, session rows in the DB) plus CSRF tokens. Hash passwords with Argon2id via pwdlib, add passkeys via py_webauthn (`webauthn` on PyPI), and handle Google sign-in via Authlib's Starlette OAuth client. Avoid JWTs for the browser. Do not start new work on FastAPI Users.

### Cited Findings
- FastAPI Users is in maintenance mode (security fixes only). — [PyPI fastapi-users](https://pypi.org/project/fastapi-users/)
- pwdlib 0.4.2 (2026-11-15), MIT, single maintainer (fvoron, also the FastAPI Users author). — [PyPI pwdlib](https://pypi.org/project/pwdlib/)
- The py_webauthn library is published as `webauthn` on PyPI. The latest files show 3.0.1, but I could not confirm the release date. — [PyPI webauthn](https://pypi.org/project/webauthn); an older 2.8.0a1 pre-release is dated 2025-09-29 — [piwheels](https://www.piwheels.org/project/webauthn)
- OWASP password storage: Argon2id with a minimum of m=19 MiB, t=2, p=1 (or equivalent trade-offs such as m=47104 KiB, t=1). Use scrypt if Argon2id is unavailable (N=2^17, r=8, p=1). bcrypt is for legacy systems only, with cost ≥10 and a 72-byte input limit. PBKDF2-HMAC-SHA256 needs 600,000 iterations for FIPS. — [OWASP Password Storage Cheat Sheet](https://cheatsheetseries.owasp.org/cheatsheets/Password_Storage_Cheat_Sheet.html)
- OWASP CSRF guidance:
  - Synchronizer token for stateful apps. Never put the token in a cookie; use a hidden field or header.
  - Signed (HMAC, session-bound) double-submit for stateless apps.
  - Fetch-Metadata (`Sec-Fetch-Site`) rejection is a lightweight option for modern-browser-only apps, with an Origin/Referer fallback.
  - SameSite is defence in depth, "does not replace a proper CSRF defense in most deployments".
  - Source: [OWASP CSRF Cheat Sheet](https://cheatsheetseries.owasp.org/cheatsheets/Cross-Site_Request_Forgery_Prevention_Cheat_Sheet.html)

### Inferences
- How the FastAPI-side pieces compare:
  - Authlib is an OAuth/OIDC client. It covers "Sign in with Google" and could also front an external IdP.
  - AuthX and fastapi-login are thin JWT/cookie helpers and do not cover invites, reset or orgs.
  - Starlette's `SessionMiddleware` stores signed data client-side in the cookie. That makes server-side revocation (logout everywhere, role change) harder, so a DB-backed session table is preferable.
- JWT vs session: the Jinja dashboard is same-origin and server-rendered, so a cookie session is simpler and revocable. Keep the existing hashed per-device API keys for traps and hubs. Use JWT/OAuth only if a separate mobile app or third-party API later appears.
- On login, regenerate the session ID (session fixation), rotate it on privilege change, and set idle and absolute timeouts. This is standard OWASP Session Management guidance, but I did not fetch that sheet in this session; see https://cheatsheetseries.owasp.org/cheatsheets/Session_Management_Cheat_Sheet.html
- Pieces you still have to build yourselves on FastAPI:
  - Password-reset tokens: single-use, hashed in the DB, short expiry.
  - Invite tokens, of the same design.
  - Email sending.
  - Rate limiting: login attempts per account and per IP, stored in the DB or memory. slowapi is a common choice, but I did not check its maintenance status.
  - An audit-log table.

### Gaps
- I did not verify the current release or maintenance status of Authlib, AuthX, fastapi-login, slowapi or starlette-csrf (primary pages not fetched).
- The py_webauthn 3.0.1 release date and breaking changes are unconfirmed.

## Q3. Self-hosted identity providers small enough for a Pi 5

### Takeaway
Only Pocket ID, Kanidm, Authelia (and Rauthy) are light enough to sit comfortably beside the app, Postgres and ML on a Pi 5. Pocket ID is passkey-only, with no passwords, which is a poor fit for farmers who expect email + password. Authentik, ZITADEL and Keycloak are heavy (1–2 GB+). For a single app, an external IdP adds an extra service without removing the need for org/role tables in the app. In-app auth (or Django allauth) is the better fit.

### Cited Findings
- Pocket ID: "only supports passkey authentication", BSD-2-Clause, about 10.6k GitHub stars. — [GitHub pocket-id](https://github.com/pocket-id/pocket-id). It publishes linux/arm64 Docker images (about 21–31 MB compressed). — [Docker Hub](https://hub.docker.com/r/pocketid/pocket-id/tags). One x86 snapshot showed about 25 MiB RSS (secondary, no load details). — [virtualizationhowto, Oct 2026](https://www.virtualizationhowto.com/2026/10/i-tried-pocket-id-to-simplify-home-lab-logins-heres-what-i-found/)
- Kanidm: 1.8.0 dated 2025-10-07 and 1.10.0 listed as latest stable on 2026-05-01 (secondary). — [newreleases.io](https://newreleases.io/project/github/kanidm/kanidm/release/v1.10.1); [GitHub releases](https://github.com/kanidm/kanidm/releases). Its docs list "an aarch64 cpu supporting neon" as supported. — [Kanidm book](https://kanidm.github.io/kanidm/master/print.html)
- Rauthy (a Rust OIDC provider) reports about 17–22 MB memory. — [Rauthy README](https://raw.githubusercontent.com/sebadob/rauthy/main/README.md)
- Authelia: about 50 MB idle. It is a forward-auth gateway rather than a full user-management IdP (secondary). — [computingforgeeks comparison](https://computingforgeeks.com/keycloak-vs-authentik-vs-zitadel-vs-authelia/)
- ZITADEL: about 512 MB claimed. One tested run lost its Next.js login container to the OOM killer at 512 MiB (secondary). — [SSD Nodes comparison](https://www.ssdnodes.com/learn/keycloak-vs-authentik-vs-zitadel)
- Keycloak: the vendor sizing base is about 1250 MB for the JVM, excluding the DB (secondary). — [SSD Nodes comparison](https://www.ssdnodes.com/learn/keycloak-vs-authentik-vs-zitadel)
- Authentik: official minimum 2 vCPU / 2 GB RAM, plus PostgreSQL. — [Zima authentik requirements page](https://shop.zimaspace.com/pages/authentik-hardware-requirements); [authentik discussion](https://www.Github.com/goauthentik/authentik/discussions/9569)

### Inferences
- An 8 GB Pi 5 could technically run Authentik, but it would compete with ML inference. Keycloak is overkill.
- An external IdP gives login, MFA and passkeys, but not farm membership, invites to a farm, or per-farm roles. Those still live in the app's DB.

### Gaps
- No primary, Pi-measured RAM numbers for any IdP. Most figures are vendor minimums or x86 VPS tests.
- Did not check whether Kanidm supports password + passkey self-service registration suited to public sign-up. Its design targets organisations, not public sign-up.

## Q4. Hosted auth free tiers

### Takeaway
The largest current free tiers are WorkOS AuthKit (1M MAU, per WorkOS's own page) and Clerk/Supabase/Firebase (about 50k). All of these would be far beyond a capstone's needs. The trade-off is lock-in, plus the fact that Python is a second-class SDK for most of them (verifying JWTs/sessions server-side is fine, but the UI widgets are JS-first). Since "prefer free/open-source" is a constraint, hosted auth is a fallback, not the recommendation.

### Cited Findings
- WorkOS AuthKit: free for the first 1,000,000 MAU, then $2,500/month per extra million. Enterprise SSO is $125 per connection; staging is not billed. — [WorkOS pricing](https://workos.com/pricing); [AuthKit](https://workos.com/authkit)
- Clerk: free tier raised to 50,000 "monthly retained users" on 2026-02-05. Pro is $25/month (secondary sources; the official page was not fetched, and older articles still say 10k). — [Clerk pricing explained](https://clerk.com/articles/clerk-pricing-explained); [markaicode Nov 2026](https://markaicode.com/pricing/clerk-pricing/)
- Supabase Auth: 50,000 MAU on Free. Pro ($25/month) includes 100,000, with extra MAU at $0.00325 each (secondary). — [freetier.co 2026](https://freetier.co/articles/free-authentication-tiers-2026)
- Auth0: free tier 25,000 MAU, 1 enterprise connection (secondary). — [SSOJet 2026](https://ssojet.com/blog/auth0-free-tier-limits.md)
- Kinde: sources conflict. Most say 10,500 MAU, but a Kinde-authored page claims 25,000. — [Kinde comparison](https://kinde.com/comparisons/top-authentication-providers-2026/); [freetier.co](https://freetier.co/articles/free-authentication-tiers-2026)
- Stytch: free under 10,000 MAU (secondary). — [Stytch self-serve pricing](https://stytch.com/blog/stytch-self-serve-pricing)
- Firebase Auth with Identity Platform: 50,000 MAU free; SAML/OIDC providers are limited to 50 MAU (secondary). — [freetier.co](https://freetier.co/articles/free-authentication-tiers-2026)

### Inferences
- Lock-in: you cannot export password hashes from some vendors, or only on request. Organisations/roles models are vendor-specific (WorkOS, Clerk and Kinde have "organizations"; Supabase uses Postgres RLS).
- Supabase is the only one whose auth sits on your own Postgres schema, but it is a whole platform, not just auth.

### Gaps
- Official pricing pages for Clerk, Supabase, Auth0, Kinde, Stytch and Firebase were not fetched. Treat their numbers as approximate and verify them before deciding.
- Python SDK quality per vendor was not checked.

## Q5. Multi-tenant modelling and authorization libraries

### Takeaway
Use row-level `org_id` (farm) on every tenant-owned table, a `membership(user_id, org_id, role)` table, and a single helper that every query goes through. Four fixed roles (owner, admin, scout, agronomist-viewer) are plain RBAC. Casbin/Oso/Cerbos/OpenFGA/SpiceDB are overkill at this size. Postgres RLS is optional defence in depth once you move to Postgres.

### Cited Findings
- I found no primary sources fetched in this session for Casbin, Oso, Cerbos, OpenFGA or SpiceDB, so there are no versions or licences to cite.

### Inferences
- Relationship-based systems (OpenFGA, SpiceDB, Zanzibar-style) pay off with nested sharing (folders in folders, per-document grants) across many services. This app has one service and one level (farm → traps → photos/counts). The one cross-cutting case, an agronomist who sees several farms, is just multiple memberships.
- Postgres RLS (`CREATE POLICY ... USING (org_id = current_setting('app.org_id')::int)`) guards against a forgotten `WHERE org_id=` filter, but it adds per-connection setup with SQLAlchemy pooling. Treat it as a later hardening step.
- Devices: keep API keys scoped to a trap/hub, and let hubs belong to an org so uploads land in the right farm.

### Gaps
- No current maintenance or licence check of the policy engines. Oso's open-source library status in particular should be verified if anyone considers it.

## Q6. SQLite vs PostgreSQL 17/18 on a Pi 5; PostGIS and TimescaleDB

### Takeaway
Move to PostgreSQL 18 when multi-user accounts land. Concurrent writes from uploads, the ML worker, web sessions and a DB-backed job queue are where SQLite's single writer hurts, and Postgres unlocks RLS, PostGIS and Postgres-based job queues. The repo already has a `postgres` extra. TimescaleDB is optional and not needed at this data volume. PostGIS is cheap to add if maps need spatial queries; plain lat/lon columns suffice for pins.

### Cited Findings
- PostgreSQL 18 was released 2025-09-25. It adds asynchronous I/O (up to 3× faster reads in some cases), `uuidv7()`, and OAuth 2.0 authentication via extensions. — [PostgreSQL 18 released](https://postgresql.org/about/news/postgresql-18-released-3142/); [release notes](https://www.postgresql.org/docs/release/18/)
- TimescaleDB has two editions:
  - Community Edition uses the Timescale License (TSL): free for all Community features unless you offer TimescaleDB as a hosted DBaaS.
  - The Apache-2 "oss" build is a separate, conflicting package.
  - Both are published for arm64 (Debian 12/13, Ubuntu), including PG 18 builds (e.g. 2.28.x / 2.30.0).
  - Sources: [Tiger Data licences](https://www.tigerdata.com/legal/licenses); [packagecloud arm64 PG18 build](https://packagecloud.io/timescale/timescaledb/packages/ubuntu/noble/timescaledb-2-postgresql-18_2.28.1~ubuntu22.04-1803_arm64.deb); [oss debian13 arm64](https://packagecloud.io/timescale/timescaledb/packages/debian/trixie/timescaledb-2-oss-postgresql-16_2.30.0~debian13-1615_arm64.deb)

### Inferences
- Data volume: a few traps × a few photos/day × a few seasons is thousands to low millions of rows, which plain Postgres indexes handle easily. TimescaleDB's value (compression, continuous aggregates) would only matter at fleet scale.
- If you stay on SQLite for now: enable WAL and `busy_timeout`, keep one writer process, and back up with Litestream or `sqlite3 .backup`.
- PostgreSQL on a Pi 5: run it on the NVMe/SSD, not the SD card, for durability. This is general practice and not sourced in this session.

### Gaps
- Litestream's current version and maintenance status, Debian/Raspberry Pi OS package versions of PG 18 and PostGIS, and measured PG RAM on a Pi 5 were not checked.

## Q7. Background jobs and schedules

### Takeaway
On Postgres, use Procrastinate (a Postgres-backed queue with periodic tasks and no Redis) for ML runs, alerts and scheduled reports. If staying on SQLite or wanting minimal change, APScheduler (3.x) in-process for schedules plus a simple DB "jobs" table is enough. Celery is overkill. arq and SAQ need Redis (SAQ also supports Postgres). On Django, the 6.0 Tasks API still needs a third-party worker backend.

### Cited Findings
- Procrastinate is a "PostgreSQL-based Task Queue for Python", and its PyPI page notes it is looking for additional maintainers. — [PyPI procrastinate](https://pypi.org/pypi/procrastinate); [docs](https://procrastinate.readthedocs.io/)
- SAQ v0.26.4 (2026-05-21) supports Redis and PostgreSQL brokers. — [SAQ changelog](https://saq-py.readthedocs.io/en/stable/changelog.html); [abilian job-queue list](https://lab.abilian.com/Tech/Python/Useful%20Libraries/Job%20queues)
- PgQue v0.1 is a new pure-SQL Postgres queue (too new to rely on). — [PostgreSQL news](https://www.postgresql.org/about/news/pgque-v01-zero-bloat-postgres-queue-3284/)
- Django 6.0 Tasks has no production worker built in. — [Django 6.0 release notes](https://docs.djangoproject.com/en/6.0/releases/6.0/)

### Inferences
- ML runs are CPU-heavy on the Pi. One worker process with concurrency 1 avoids starving the web server. Procrastinate's single worker plus `@app.periodic(cron=...)` fits this.
- Bus-factor risk: Procrastinate is asking for maintainers. Keep the task layer thin so it can be swapped.

### Gaps
- APScheduler 4.0's stable release status (it was in alpha for a long time), and current versions of Dramatiq, Huey and arq, were not verified.

## Q8. OWASP basics to follow

### Takeaway
Follow the Password Storage, CSRF and Session Management cheat sheets, and use OWASP ASVS (Level 1–2) as the checklist.

### Cited Findings
- Passwords: Argon2id with m≥19 MiB, t=2, p=1. If on bcrypt, enforce the 72-byte max. — [OWASP Password Storage](https://cheatsheetseries.owasp.org/cheatsheets/Password_Storage_Cheat_Sheet.html)
- CSRF: synchronizer token (or signed double-submit), with SameSite only as defence in depth, and Fetch-Metadata acceptable for modern-browser-only apps with an Origin fallback. — [OWASP CSRF](https://cheatsheetseries.owasp.org/cheatsheets/Cross-Site_Request_Forgery_Prevention_Cheat_Sheet.html)
- Django 6.0 has built-in CSP middleware. — [Django 6.0 release notes](https://docs.djangoproject.com/en/6.0/releases/6.0/)

### Inferences
- Checklist for this app:
  - Regenerate the session on login.
  - `HttpOnly; Secure; SameSite=Lax` cookies.
  - CSRF tokens on all POST forms.
  - Rate-limit login, reset and invite endpoints.
  - Generic "if that email exists" reset messages.
  - Single-use, hashed, short-lived reset and invite tokens.
  - An audit log of logins, role changes, invites, key creation and deletes.
  - A CSP header.
  - Never log passwords or tokens.
- The dashboard is publicly exposed via Tailscale Funnel (per project memory). That raises the bar: rate limiting and lockout matter now, not later.

### Gaps
- The ASVS 5.0 chapter numbers and the Session Management / Authentication cheat sheets were not fetched in this session.
