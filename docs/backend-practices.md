# Python backend practices: where this repo stands

Checklist for a mostly-Python GitHub repo with a server backend, checked against `server/`
(FastAPI + SQLite) and the GitHub repo settings. Last updated Oct 25 2026.

**History.** Rounds 1–9 (Oct 25): built the list, then checked it against a generic checklist,
GitHub's "Best practices for repositories", a beginner setup tutorial, Sairyss/backend-best-practices,
DataCamp's Python backend tutorial, and three dev.to articles (repository practices, GitHub Secrets,
securing code). Round 10 (Oct 25): [PR #60](https://github.com/ninaa26/applev2/pull/60) landed
items 1, 2, 6 and 11 and was checked; this branch did items 4, 7, 8 (rate limiting), 14
(`SECURITY.md`), 15 and 16. Round 11 (Oct 25): dismissed the CodeQL alerts and set the
GitHub settings for items 10, 14 and 17. Round 12: checked Dependabot PRs #61–#63 (item 6). Round 13: #61–#63 and #66 merged; checked
the top-level folder layout (under "Skipped on purpose"). Round 14: organization ideas, checked
against the repo (new section below). Round 15: all eight organization ideas done (O1–O8).

## Already in place

- **Separate envs per package, made with `uv`**, and CI runs all three test suites on every PR
  ([tests.yml](../.github/workflows/tests.yml)).
- **Tests are in their own `tests/` folders** (`server/tests/` has 11 pytest files).
- **Config comes from env vars**: `server/sentinel_server/settings.py` reads a `.env` (its own small
  loader, no `python-dotenv` needed), and [server/.env.example](../server/.env.example) is committed.
- **`.gitignore` covers** `.env`, `.venv/`, `*.pyc`, data folders and `*.pt` weights.
- **No secrets in GitHub Actions.** CI only runs tests and uses no repository secrets, and the
  workflow token defaults to read-only (checked through the API). Deploys run from a team laptop
  over Tailscale, so no server or SSH key is stored on GitHub at all.
- **Keys aren't logged**: the server and hub log lines mention trap ids and pairing codes, never the
  API keys themselves.
- **GitHub secret scanning and push protection are on** (checked through the GitHub API).
- **Branch + PR workflow**, with commit subjects starting with the area. Both collaborators work
  in this one repo, with no forks, which is what GitHub recommends for a regular team.
- **The repo has a clear name and description**, and Issues are on and in use.
- **A thorough `README.md`** at the root, with details in `docs/`, `ml/README.md` and
  `hardware/CAMERAS.md`. A fresh clone can be set up from it: the README gives the `uv venv` +
  `uv pip install -e '.[dev]'` commands.
- **Logging uses the `logging` module**: there are no `print()` calls in the server package outside
  the CLI.
- **`/healthz` exists**, and both `server/deploy.sh` and `device/deploy-hub.sh` wait for it, then
  roll back if it doesn't answer.
- **SQLite runs in WAL mode** (`db.py`), and `backup.py` takes consistent snapshots and rsyncs them
  to another machine.
- **Runs as a service** (`server/systemd/`, `server/launchd/`).
- **Heavy ML dependencies are optional extras**, so the base server install stays light.
- **API is versioned** (`/api/v1/...`), so the cameras' firmware keeps working if a `/v2` is added.
- **Input limits and key handling**: photo uploads over `max_upload_mb` get a 413, firmware uploads
  are capped, trap and hub keys are stored hashed, the dashboard password is compared in constant
  time, and hub pairing codes are 10 characters from a 31-letter alphabet (about 50 bits, too many to
  guess).
- **No XSS or SQL injection found**: FastAPI's `Jinja2Templates` autoescapes by default and no
  template uses `|safe`. Queries go through SQLAlchemy with bound parameters; the only f-string SQL
  is the column-adding code in `db.py`, which uses names from `models.py`, not user input.
- **Traffic is encrypted** by Tailscale (WireGuard) between the hub, the server and the team's
  laptops, so plain HTTP inside the tailnet is fine.
- **Database indexes** are declared in `models.py` (13 `index=True` / `Index(...)`).
- **Restoring a backup is documented** in [server-on-linux.md](server-on-linux.md), and
  `deploy.sh --rollback` restores the code and database from before the last deploy.
- **One clear entry point**: the `sentinel-server` CLI (`cli.py`).

## To do, roughly most valuable first

| # | Practice | Status |
|---|----------|--------|
| 1 | Lock dependencies (`uv.lock`) | done in PR #60: `uv.lock` for `server/` and `device/`, `uv sync --locked` in CI, deploys install the locked versions |
| 2 | Linter and formatter (`ruff`) | done in PR #60: `ruff.toml` and a lint job in CI (lint only; no formatter yet) |
| 3 | Type checking (`mypy` or `pyright`) | done: loose `mypy` on `sentinel_server` and `sentinel_device` (settings in each `pyproject.toml`), a `types` job in CI ([PR #65](https://github.com/ninaa26/applev2/pull/65)) |
| 4 | Pydantic models for request bodies | done: `HubPairing` and `HubClaim` models in `app.py` |
| 5 | Versioned schema migrations (Alembic) | done in [PR #66](https://github.com/ninaa26/applev2/pull/66): `server/sentinel_server/migrations/`, baseline `0001` |
| 6 | Dependabot + `pip-audit` | done in PR #60: `.github/dependabot.yml` (weekly uv, monthly Actions); `pip-audit` not added |
| 7 | Pre-commit hooks | done: `.pre-commit-config.yaml` (Ruff, large files, private keys); each person runs `uvx pre-commit install` once |
| 8 | Require auth on anything exposed | rate limiting done (10 wrong passwords per address per 10 min); required password + HTTPS wait for a public host |
| 9 | Ops basics | mostly done; only JSON logs are left (optional) |
| 10 | Branch protection on `master` | done Oct 25: PRs required (no approvals, so either teammate can merge their own), `lint`, `server`, `device` and `ml` must pass, no force-push or deletion; admins can still bypass in an emergency |
| 11 | GitHub Dependabot alerts + code scanning | done in PR #60: Dependabot alerts + security updates on, CodeQL default setup (Python, Actions). its 12 first-scan alerts were checked and dismissed with reasons (see below) |
| 12 | Least privilege for keys and accounts | to check |
| 13 | Add a `LICENSE` | to decide (checked: the public repo has none) |
| 14 | `SECURITY.md` + private vulnerability reporting | done: `SECURITY.md`, and private vulnerability reporting turned on Oct 25 |
| 15 | Graceful shutdown of the worker | checked, safe: each photo is one transaction and the worker writes no files, so a restart mid-photo just redoes it |
| 16 | CSRF protection + security headers on the dashboard | done: same-site check on dashboard POSTs + `nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy` |
| 17 | Repo housekeeping: topics, auto-delete merged branches | done Oct 25: topics `agriculture`, `computer-vision`, `esp32`, `fastapi`, `integrated-pest-management`, `raspberry-pi`; merged branches are deleted automatically |

1. **Lock your dependencies.** [server/pyproject.toml](../server/pyproject.toml) only gives minimum
   versions (`fastapi>=0.110`), so CI and the Pi 5 can each install different versions. Commit a
   `uv.lock` (`uv lock`), then use `uv sync --frozen` in CI and in `deploy.sh`, so what you tested
   is what you deploy.
2. **Add a linter and formatter: `ruff`.** It's one tool and fast, and it replaces both `flake8` and
   `black`. Add it to `[dev]`, put `[tool.ruff]` in each pyproject, and add a `ruff check` +
   `ruff format --check` step to CI.
3. **Add type checking with `mypy` or `pyright`.** Start loose and turn it on per module. FastAPI
   and SQLAlchemy 2.0 both have good type support.
   *Done:* `mypy` (chosen over pyright because it installs from PyPI into the locked `.venv`; pyright
   is a Node program that its pip package downloads on first run, outside `uv.lock`). It's in each
   package's `[dev]` extra, configured under `[tool.mypy]` in `server/pyproject.toml` and
   `device/pyproject.toml`, and runs in the `types` CI job. Loose for now: no `--strict`, and only
   functions with type hints are checked (no `check_untyped_defs`). Packages without type hints (torch,
   ultralytics, open_clip, flat_bug, picamera2, libcamera, gpiozero, smbus2) are skipped. The first
   run found 64 errors, nearly all a value that might be `None` (`db.get`, `cv2.imread`). They were
   fixed with `db.get_one`, `assert ... is not None` where a row or frame is known to exist, or a
   `# type: ignore[code]` that says why; none changed behavior. Run it with
   `cd server && uv run --no-sync mypy` (same in `device/`). To tighten one module, add a
   `[[tool.mypy.overrides]]` for it with `check_untyped_defs = true` or `disallow_untyped_defs = true`.
4. **Validate request bodies with Pydantic models instead of `dict`.** Endpoints like
   `api_hub_pairing(body: dict = Body(...))` in `server/sentinel_server/app.py` accept any shape.
   A `BaseModel` gives you validation, clear 422 errors and accurate `/docs` for free.
5. **Version the database schema.** Schema changes are handled by hand in
   `server/sentinel_server/db.py`. Alembic lets you upgrade the Pi 5's database safely, and moving
   to the `postgres` extra later becomes easy.
6. **Automate dependency and security updates.** Add `.github/dependabot.yml` for pip and GitHub
   Actions, and optionally run `pip-audit` in CI. GitHub's `actions/dependency-review-action` can also
   flag a PR that adds a dependency with a known vulnerability.
   The first three Dependabot PRs (Oct 25) were checked: #61 moves CI to `actions/checkout@v7` and
   `setup-uv@v7`; #62 (uvicorn) and #63 (psycopg) only raise the minimum in `pyproject.toml` to the
   version `uv.lock` already had, so nothing installed changes. They also rewrite `uv.lock` in uv's
   newer format (`revision = 5`), which the team's uv 0.12.10 reads fine.
7. **Pre-commit hooks**: a `.pre-commit-config.yaml` running ruff plus a check for large files, so
   photos or `.pt` files can't slip into a commit.
8. **Require authentication on anything exposed.** `SENTINEL_DASHBOARD_PASSWORD` is optional.
   That's fine while the server is only reachable over Tailscale, but make it required if it ever
   moves to a real cloud host. Add rate limiting to the dashboard password at the same time
   (for example a few failed tries per minute per IP); right now nothing slows down guessing. Put it
   behind HTTPS too (Caddy or `tailscale serve`/Funnel gives you a certificate), since Basic auth
   sends the password in every request.
   Since Nov 5 2026 the public Funnel address shows a view-only subset with no password and refuses
   everything else (`docs/server-on-linux.md`); the password still guards the tailnet address.
   **Since Dec 4 2026: people have their own accounts** (`sentinel-server add-user`). Once one
   exists, every page asks for a login: sessions kept in the database (only a hash of the cookie's
   token), Argon2id passwords, 10 wrong passwords in 10 minutes lock that address and that account,
   and a role per person (owner, scout, consultant) checked on every form. The shared password only
   applies until the first account is made. HTTPS is still to do (stage 17 of `docs/website-plan.md`);
   the cookie is marked Secure whenever the request came over HTTPS.
   Every change made on the dashboard now records the person and the farm (`events.user_id`,
   `reviews.user_id`, migration 0005), listed on the History page; the public address never shows
   names. The public view is a per-farm switch an owner turns on or off on the People page.
9. **Ops basics.** Already done: `/healthz` with deploy rollback, `logging`, WAL mode and backups
   pushed off the SD card. JSON log output is the only thing left, and it's only worth adding if
   logs go to a collector.
10. **Protect `master`.** On GitHub, require the `tests` check to pass and a PR before merging. The
    API currently reports `master` as not protected.
11. **Turn on Dependabot alerts and code scanning.** Do this in the repo's Settings → Code security.
    Secret scanning and push protection are already on; Dependabot alerts and security updates are
    off, and CodeQL code scanning isn't set up. CodeQL's "default setup" is free for public repos
    like this one. Turn on **Dependabot security updates** too (a separate toggle); it opens a fix PR
    when an alert appears. Version-update PRs come from the `dependabot.yml` in item 6. CodeQL
    covers the Python and the dashboard's JavaScript; the ESP32 C++ firmware needs CodeQL's
    advanced setup with a PlatformIO build, which isn't worth it for now.
12. **Least privilege.** Check that each deploy key or SSH key opens only the machine it's for, that
    hub tokens can only post for their own trap (`hub_trap` in `app.py` appears to do this), and that
    a Postgres user, if you switch to Postgres, isn't a superuser.

13. **Add a license.** The repo is public but has no license, which legally means nobody else may
    reuse the code. Because this is a Cornell capstone, ask the course staff or sponsor whether
    they need particular terms before picking one (MIT is the usual default). Add a `CITATION.cff`
    too if you'd like people to cite the project. `CONTRIBUTING.md` and `CODE_OF_CONDUCT.md` only
    matter if outsiders start contributing.
14. **Add `SECURITY.md` and turn on private vulnerability reporting.** A short `SECURITY.md` says
    whom to contact and that the system runs only on the team Tailscale. Turn on the reporting in
    Settings → Code security; it's currently off.

15. **Shut down gracefully.** uvicorn already finishes in-flight requests on SIGTERM. Check that the
    pipeline worker does the same, so that a `systemctl restart` during a deploy doesn't leave a
    photo half-processed (it should either finish the photo or leave it queued to redo).

16. **Add CSRF protection to the dashboard's POST routes.** The dashboard has 10 form routes
    (`/traps/...`, `/tracks/.../review`, `/manage/...`), including **firmware upload**
    (`/manage/firmware`) and the firmware target. A browser re-sends Basic auth on its own, so a web
    page a teammate opens could submit those forms to the server behind their back. (It would need
    the server's tailnet address, so it's unlikely, but a forged firmware upload would reach every
    camera.) The simplest fix is a middleware that rejects a non-`/api/` POST whose `Origin` (or
    `Referer`) isn't the server's own address. While there, add security headers:
    `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY` or CSP `frame-ancestors 'none'`,
    and HSTS once HTTPS is on.
    Done: the `Origin` check and headers came first; since Dec 4 2026 every form from a logged-in
    browser also carries its session's secret, checked before the route runs, and the login cookie is
    `SameSite=Lax` and `HttpOnly`. HSTS waits for HTTPS.
    Templates: an attribute written as a quoted Jinja string (`{{ 'aria-current="page"' if x }}`)
    gets its quotes escaped, so write it as `{% if x %}aria-current="page"{% endif %}`.

17. **Repo housekeeping (Settings → General).** Add topics (for example `raspberry-pi`, `esp32`,
    `fastapi`, `computer-vision`, `integrated-pest-management`) so the project can be found, which
    helps if it goes in a portfolio. Turn on "Automatically delete head branches", so merged
    `claude/...` branches don't pile up.

**CodeQL alerts (round 10).** The first scan after PR #60 opened 12 alerts on master; each was
checked and none is a real problem. All 12 were dismissed in the Security tab on Oct 25, each with
the reason below, and none is open now:

| Alerts | Rule | Why it's not a problem |
|---|---|---|
| #14, #15 | weak hashing of sensitive data | SHA-256 of a 192-bit random API key, not a password; a slow hash adds nothing |
| #12, #13 | clear-text logging | the CLI prints a new key once on purpose; only its hash is stored |
| #11 | clear-text storage | the hub must keep its own key; `identity.json` is created mode 0600 |
| #9, #10 | path injection | the upload's uid must match `SAFE_UID`, and the trap id comes from the database |
| #4–#8 | URL redirection | redirects go to `/traps/{id}` after the id was found, or to a `next` that must be a local path |

**Left for a person:** item 13 needs a decision about the license.

**Next:** choose a license (item 13). Item 3 (loose `mypy` in CI) is done; tightening it module by
module (`check_untyped_defs` first) is the next step there. Alembic (item 5) is done in PR #66.

## Organization ideas (round 14, done in round 15)

Checked against the repo on Oct 25 2026, most useful first, and all done the same day.

| # | Idea | What was found | Done |
|---|------|----------------|------|
| O1 | Delete merged remote branches | 61 remote branches, 52 already merged into `master`. Auto-delete (item 17) only covers new PRs | 42 merged branches deleted on GitHub; 6 unmerged ones kept |
| O2 | Tag what's deployed and released | No tags at all. `deploy.sh` writes the commit only to `~/applev2/DEPLOYED` on the Pi, and firmware versions live only in `FW_VERSION` in `main.cpp` | `deploy.sh`, `deploy-hub.sh` and `release.sh` tag `server-*`, `hub-*` and `fw-*` |
| O3 | Move team conventions into `CONTRIBUTING.md` | Branch/PR flow, commit prefixes, bench-Pi etiquette and deploy steps are only in `CLAUDE.md`, which a teammate may never open. Commit prefixes now include `CI:` but `CLAUDE.md` lists only four | `CONTRIBUTING.md`; `CLAUDE.md` imports it and keeps only Claude-specific notes |
| O4 | PR template | PR bodies already follow What / Checked / Not tested; `.github/pull_request_template.md` would make that the default | `.github/pull_request_template.md` |
| O5 | A docs index | The README links 10 docs but not `wiring.md` or this file. The two `*-research-status.md` files are dated snapshots mixed in with how-to guides | `docs/README.md`, linked from the README (the research pages already carried "as of" dates) |
| O6 | One command for every check | Tests run per folder with different commands; a root `justfile` or `Makefile` (`test`, `lint`, `types`) would match CI in one step | root `Makefile`: `make check` runs what CI runs |
| O7 | Tidy `ml/` | 25 scripts, already grouped by prefix (`fetch_`, `eval_`, `train_`). `mobilenet_cm_patti.py` is the only one `ml/README.md` doesn't mention | `mobilenet_cm_patti.py` documented in `ml/README.md` (kept, as the start of `train_v2.py`) |
| O8 | `code-review/` | 1.1 MB of process material at the top level; move under `docs/` or archive at semester end | moved to `docs/code-review/`; its scripts, `CLAUDE.md` and `ruff.toml` updated |

Details:

- **O2.** Have `deploy.sh` push a tag such as `server-2026-10-25` after `/healthz` answers, and
  `release.sh` a `fw-<FW_VERSION>` tag. GitHub then shows what each Pi and camera runs, and
  `git diff server-2026-10-20 server-2026-10-25` is the change list for a report.
- **O3.** Keep `CLAUDE.md` for what's specific to Claude (environments, which preview servers
  exist) and point it at `CONTRIBUTING.md` for the rest, so there's one source.
- **O5.** A short `docs/README.md` in three groups (set up: bring-up, wiring, ESP32 traps, server
  on Linux/Mac; check: camera bench, evaluation; background: research status, backend practices),
  with the research-status pages carrying an "as of" date at the top.
- Not suggested: CODEOWNERS (two people), GitHub Issues/Projects (the review ledger in
  `code-review/LEDGER.md` already tracks work; only add Issues if the course wants visible
  progress), a monorepo tool, or splitting `app.py` (552 lines is still easy to follow).

## Skipped on purpose

- **Reorganizing into `app/api/`, `core/`, `models/`, `schemas/`, `services/`.** The server is one
  package with about a dozen modules (`app.py`, `models.py`, `services.py`, `settings.py`,
  `pipeline/` and others), which already splits it by concern. A big folder move would make
  `git blame` harder to follow and gain little at this size. It's worth doing only if `app.py`
  grows too big; then split the routes into `APIRouter` modules.
- **Docker / docker-compose.** The server runs straight on a Pi 5 under systemd, with rollback in
  `deploy.sh`. On a Pi, Docker adds build time and SD-card wear, and there are no Postgres or Redis
  dependencies to mirror locally. Revisit this if the server moves to a real cloud host.
- **`python-dotenv`.** `settings.py` already loads `.env` itself.
- **Git LFS.** The largest tracked file is about 110 KB (a markdown file in
  `code-review/gemini-raw/`). Photos, datasets and `*.pt` weights are gitignored, so nothing comes
  close to GitHub's limits. Revisit this only if you decide to commit model weights or sample photos.
- **Older beginner advice: `virtualenv venv`, `pip freeze > requirements.txt`, `echo 'venv' > .gitignore`.**
  `uv` already covers the first. A `uv.lock` (item 1) is better than `pip freeze`: `pip freeze`
  lists every installed package, with no record of which ones you asked for, and differs from one
  machine to the next. Note that `echo … > .gitignore` *replaces* the whole file; use `>>` to add to
  it. This repo's `.gitignore` already covers `.venv/`.
- **SSH keys for GitHub.** That's per-person setup, not something the repo holds. If you make a new
  key, use `ssh-keygen -t ed25519`. The tutorial's `IdentitiesOnly` tip in `~/.ssh/config` helps if
  you keep several keys.
- **`git add .`** works here because `.gitignore` covers the data folders. Pre-commit (item 7) is the
  safety net for anything it misses.
- **From Sairyss/backend-best-practices (a Node.js/TypeScript list):**
  - Load and fuzz testing, OpenTelemetry tracing, profiling and benchmarking: the server takes a
    handful of uploads an hour from a few traps, so there's no load to measure. Profile the
    detection pipeline only if a photo starts taking too long.
  - Blue-green deployment: `deploy.sh` waiting for `/healthz` and rolling back covers the same need
    on one machine.
  - Conventional commits: the `Server:` / `Device:` / `ML:` / `Docs:` prefixes already do this job,
    and nothing here is released on a version number.
  - Code generation, BDD/Cucumber, a wiki: overkill for a two-person capstone; `docs/` serves as
    the wiki.
  - Its ESLint/Prettier/TypeScript advice maps to `ruff` and a type checker (items 2 and 3).
- **From DataCamp's Python backend tutorial:**
  - Redis/Memcached caching, load balancing, sharding/replication, Celery, WebSockets: built for
    much more traffic than a few traps. The Pi 5 has one SQLite file and one worker.
  - Django vs Flask vs FastAPI: FastAPI is already the tutorial's pick for ML-backed APIs.
  - Sentry: optional. `journalctl` on the Pi 5 is enough for two people; consider Sentry's free tier
    only if errors start going unnoticed.
  - Penetration testing: out of scope; items 8, 11 and 16 cover the realistic risks.
- **From the dev.to "GitHub repository best practices" article:**
  - Signed commits, linear history and merge queues in branch protection: optional for two people.
    Requiring PRs and passing tests (item 10) is the part that matters.
  - Naming a branching strategy: GitHub Flow (short branches, PR to `master`) is already what
    CLAUDE.md describes.
  - Project boards and milestones: use them if the course wants progress tracking; Issues are
    already on.
- **From the dev.to "GitHub Secrets" article:** environment secrets with required reviewers,
  organization secrets, Azure Key Vault and OIDC only matter once Actions deploys somewhere. If you
  ever move deploys into Actions, store the Tailscale auth key as an *environment* secret with
  `master` as the only allowed branch, and pass it to steps through `env:`, never `echo`.
- **From the dev.to "Securing your code with GitHub" article:** extra scanners (SonarCloud, Trivy,
  TfSec) aren't needed, because CodeQL covers the languages that matter here and there's no
  Terraform or container image. Repository security advisories only matter once someone reports a
  vulnerability through item 14.
- **Top-level layout (checked Oct 25).** One folder per part of the system (`device/`, `server/`,
  `ml/`, `hardware/`, `docs/`) is the usual shape for a hardware + server + ML project, and each
  Python folder is its own package with its own env and lock, so CI and deploys stay separate. Not
  worth a reshuffle; `code-review/` moved under `docs/` (O8), and a `LICENSE` is still to come
  (item 13). `field-tests/` stays at the top because a
  run spans the cameras, the hub and the server.
