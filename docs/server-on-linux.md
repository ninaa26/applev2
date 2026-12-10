# Running the server on Linux (the Pi 5 now, a cloud server later)

The server takes the photos the hub sends, detects, classifies and counts insects, and serves the
dashboard. It all runs in one process (`sentinel-server serve`). Since Oct 22 2026 it runs on a
Raspberry Pi 5 (`apple-pi-server`) standing in for a cloud server we'll rent later. The same steps
work on any Linux machine: moving means copying `server/data/` and changing the hub's `server_url`.
For the Mac, see [server-on-mac.md](server-on-mac.md).

## How big a machine

| | Need |
|---|---|
| Memory | **8 GB**. The server with the v1 classifier (BioCLIP 2) uses about 2.2–3 GB. On the 4 GB Pi 5 a second copy of the model, loaded by hand while the server ran, ran it out of memory (Oct 22 2026), and the server itself went into swap on a cluttered photo. |
| CPU | Light. On the 4 GB Pi 5, 20–30 s per ESP32 photo with the classifier; 20 traps × 6 photos a day is under an hour of work a day. No GPU needed. |
| Disk | ESP32 photos are about 200 kB: about 0.2 GB per trap per season. 20–50 GB is plenty. |

Candidates for later: AWS Lightsail's 8 GB plan ($44 a month: 2 vCPUs, 160 GB SSD, 5 TB transfer,
from AWS's price list on Oct 22 2026), a similar machine elsewhere, or a Pi 5 with 8 GB and an NVMe SSD.

## Setup (once)

On Raspberry Pi OS (64-bit) or Ubuntu, logged in as the user that will run it (`pi` below):

```bash
curl -LsSf https://astral.sh/uv/install.sh | sh                  # uv, which brings Python 3.12
git clone https://github.com/ninaa26/applev2.git ~/applev2
cd ~/applev2/server && ~/.local/bin/uv sync --locked --python 3.12 --extra bioclip  # torch + open_clip for the classifier
```

The classifier's head is not in git: copy it from the machine that trained it, for example
`scp ml/models/classifier/bioclip_head/current/head.npz pi@apple-pi-server:applev2/ml/models/classifier/bioclip_head/current/`.

`cp .env.example .env` and set:

```
SENTINEL_CLASSIFIER=bioclip-v1
SENTINEL_CLASSIFIER_HEAD=../ml/models/classifier/bioclip_head/current/head.npz
```

Then create the database and the hub:

```bash
.venv/bin/sentinel-server init
.venv/bin/sentinel-server add-trap T1 --kind hub --name "Fieldhouse hub"     # prints the hub's key
```

Give each person an account. Until the first one exists the dashboard is open to anyone who can reach
it; from then on every page asks for a login:

```bash
.venv/bin/sentinel-server add-user nina@example.com --name Nina --role owner --farm "Cornell orchards"
.venv/bin/sentinel-server add-user advisor@example.com --name Sam --role consultant   # sees, can't change
.venv/bin/sentinel-server users
```

Each person is on a farm, and only sees that farm's traps, photos and counts; someone on more than one
picks the farm in the sidebar or on their Account page. The first farm made takes every trap already on
the server and stays visible on the public Funnel address, as the dashboard was; a later farm is private.
Traps added on the dashboard go on the farm being looked at (`add-trap --farm` from the command line).

After the first owner, people join by invite: an owner opens **People**, types their email and a role,
and the server emails them a link (good for a week, once) to make their account. Forgotten passwords use
**Forgot your password?** on the login page. Both need email: set `SENTINEL_SMTP_HOST` and the other
`SENTINEL_SMTP_*` settings in `.env` (see `.env.example`). Without them nothing is sent, and the People
page shows the invite link, or a **Reset link** for someone on that farm alone, for the owner to pass on.
Invite and reset links only open where the server is reachable (the tailnet today; the public address
once stage 17 of `docs/website-plan.md` gives the site its own).

Roles: **owner** does everything, **scout** reviews insects, records liners and asks for photos, and
**consultant** only looks. A forgotten password is reset with `sentinel-server set-password <email>`,
which also logs that person out everywhere. Passwords are kept as Argon2id hashes, and 10 wrong ones in
10 minutes lock that address and that account for a while.

The ESP32 cameras are added on the dashboard (**Set up traps**). A database from before hubs had their
own kind has the hub as a Pi camera trap: `sentinel-server set-kind T1 hub` turns it into a hub, which
drops it from the trap table and the orchard totals.

## Keep it running

[server/systemd/sentinel-server.service](../server/systemd/sentinel-server.service) starts it at boot and
restarts it if it stops (edit the user and paths for another machine):

```bash
sudo cp ~/applev2/server/systemd/sentinel-server.service /etc/systemd/system/
sudo systemctl daemon-reload && sudo systemctl enable --now sentinel-server
journalctl -u sentinel-server -f        # "worker started (baseline-cv-0.4+bioclip2-v1:v1)"
```

The first start downloads BioCLIP 2 (about 1.6 GB, to `~/.cache/huggingface`). After `git pull` or a
change to `.env`: `sudo systemctl restart sentinel-server`.

## Deploying a fix

From the Mac, in the repo, on the commit to deploy (normally `master` after the pull request is merged):

```bash
server/deploy.sh                 # to pi@apple-pi-server; server/deploy.sh <user@host> for another
server/deploy.sh --rollback      # put back the code and database from before the last deploy
```

It saves the server's code and a snapshot of its database to `~/deploy-backups/<time>/` (the last 10 are
kept), copies `server/sentinel_server/` over, installs the versions in `uv.lock` if it or `pyproject.toml` changed, and
restarts. If `/healthz` doesn't answer within 60 s it puts the old code and packages back and restarts again;
if the new code had already migrated the database, it puts the snapshot back too, so the database matches the
old code (anything saved in it between the snapshot and the failed start is lost; photo files stay). The
deployed commit is in `~/applev2/server/DEPLOYED`. Hubs and cameras:
[esp32-traps.md](esp32-traps.md#fixing-and-updating-in-the-field).

## Changing the database

The schema is versioned with [Alembic](https://alembic.sqlalchemy.org/). The revisions are in
[server/sentinel_server/migrations/versions/](../server/sentinel_server/migrations/versions/), and the
server runs the ones a database hasn't had every time it starts (`init_db()`, also `sentinel-server init` and
every other command), so a deploy migrates the Pi 5's database by itself. `0001` is the baseline, the schema
when Alembic came in: a database from before it gets only the tables, columns and indexes it lacks and is
stamped `0001`, and one that already has them all (the Pi 5's) is only stamped. A migration runs in one
transaction, also on SQLite, so one that fails leaves the database as it was and the server doesn't start
(deploy.sh then puts the old code back).

To change a table, on the Mac in `server/`:

1. Change the model in `sentinel_server/models.py`.
2. Write the revision against a scratch database at the current schema:

   ```bash
   export SENTINEL_DATA_DIR=$(mktemp -d)
   .venv/bin/alembic upgrade head
   .venv/bin/alembic revision --autogenerate --rev-id 0002 -m "add trap colour"
   ```

   Number revisions in order (`0002`, `0003`, …). Read the new file in `migrations/versions/` and fix it:
   autogenerate misses renames (it writes a drop and an add) and server defaults it can't compare. A
   new `NOT NULL` column needs a `server_default`, or old rows have no value; on SQLite, changing or dropping a
   column goes in `with op.batch_alter_table(...)`, which autogenerate already writes.
3. `.venv/bin/alembic check` should say "No new upgrade operations detected", and
   `.venv/bin/python -m pytest -q tests/test_migrations.py` checks that a new database built from the
   revisions matches the models.
4. Commit the model and the revision together.

Keep revisions additive (new tables, new nullable or defaulted columns, new indexes) where you can: older code
then still runs on the newer database, so going back to an older commit doesn't need the database put back.
An older checkout that finds a revision it doesn't know logs a warning and leaves the database alone. After
a revision that drops or renames something, `server/deploy.sh --rollback` is the way back, since it restores
the database snapshot too. With the `postgres` extra and `SENTINEL_DATABASE_URL`, the same revisions build a
Postgres database.

## Back it up

Everything the season produces is in `server/data/`: the database and the photos. One dead SD card loses
it all, so a copy goes to another machine every night. `sentinel-server backup` takes a snapshot of the
database with SQLite's backup API (safe while the server is writing), copies new photos next to it, and
keeps the last 14 snapshots.

On the Pi (installed on apple-pi-server Dec 10 2026):

```bash
sudo cp ~/applev2/server/systemd/sentinel-backup.{service,timer} /etc/systemd/system/
sudo systemctl daemon-reload && sudo systemctl enable --now sentinel-backup.timer
sudo systemctl start sentinel-backup     # one now
systemctl list-timers sentinel-backup    # next run, 03:30
journalctl -u sentinel-backup            # "backed up sentinel-….db and N new photos"
```

The far copy is pulled by the team Mac, which can already reach the Pi over Tailscale, so the Pi needs no
way into the Mac. From the repo on the Mac:

```bash
server/tools/pull-backup.sh   # rsync pi@apple-pi-server:sentinel-backup/ to ~/sentinel-backup-pi, then try restoring it
```

It deletes nothing on the Mac apart from snapshots past the newest 30, warns when the newest one is over
36 hours old, and ends with `sentinel-server try-restore`: the newest snapshot is checked for damage,
copied into a scratch folder with the photos, the server is started on it (running any migrations, as a
real restore would), and it prints what the restored server holds. First tried Dec 10 2026: 1,513
photos and 477 insects, the newest 50 photo files all there. To run it every morning,
`server/tools/tech.applepie.pull-backup.plist` is a launchd job (the steps are in the file); a run missed
while the Mac was asleep happens when it wakes.

To restore for real, stop the server, copy the newest `sentinel-*.db` to `server/data/sentinel.db` and the
`media/` folder to `server/data/media/`, and start it again. (`--push USER@HOST:folder` on the `backup`
command pushes instead of being pulled, if the far machine takes SSH logins from the Pi.)

## Error reports and the uptime check

- **Uptime**: `.github/workflows/uptime.yml` checks `https://applepie.tech/healthz` (the server and its
  database answer) and the Orchard page every 15 minutes from GitHub. A failing run emails whoever last
  changed the schedule.
- **Error reports**: with `SENTINEL_SENTRY_DSN` set (a free Sentry project's DSN) and the `sentry` extra
  installed (`uv sync --locked --extra sentry`), failed requests and errors the worker logs go to Sentry,
  which emails about new ones. No user details, cookies, form fields, query strings or stack-frame
  variables are sent. Unset, nothing is sent.

## Reaching it

Install Tailscale and log in with the team account (`sudo tailscale up --ssh --hostname apple-pi-server`).
The dashboard is then `http://apple-pi-server:8000` from any device on the tailnet, and the hub's
`server_url` is the same address. Turn off key expiry for the server in the Tailscale admin console,
or it drops off the tailnet after about 6 months. A cloud server for growers will want a domain name and
HTTPS (for example Caddy with Let's Encrypt) instead.

**The public, view-only site.** Anyone on the internet can look at
<https://apple-pi-server.tail603a2c.ts.net/>, with no password or Tailscale. It comes from Tailscale
Funnel (`sudo tailscale funnel --bg 8000`; `sudo tailscale funnel reset` takes it down again) and it
keeps working after a reboot. Funnel marks what it brings in with a `Tailscale-Funnel-Request` header,
and `dashboard_password` in `app.py` lets those requests see only the overview, trap, capture and photo
pages, with the buttons and the hub's coordinates left out. They get 403 for every form, `/manage`,
`/review`, the JSON API and `/docs`, even with the password, so changing anything still happens at
`http://apple-pi-server:8000` on the tailnet, and traps and hubs keep using that address too. Photos,
counts and trap names are visible to everyone. Devices on the tailnet that open the https address skip
Funnel, so they get the password prompt instead of the public page.

**applepie.tech.** The same view-only site at the team's own domain, through a Cloudflare Tunnel: the
`cloudflared` service on the server Pi keeps an outgoing connection to Cloudflare, and Cloudflare sends
`https://applepie.tech` and `https://www.applepie.tech` down it to `http://127.0.0.1:8000`. Nothing on the
Pi listens to the internet and no router port is opened; Cloudflare holds the certificate. The domain is
registered at Namify (renews Dec 4 each year) with its nameservers pointed at Cloudflare, where the DNS
records and the tunnel live (free plan). Cloudflare adds `CF-Connecting-IP` and `CF-Ray` to every
request it brings, and `is_public` in `app.py` treats those, like Funnel's header, as the internet: the
same view-only pages until someone logs in (Log in, at the foot of the sidebar). A farm's people who log in
there get their farm as on the tailnet; admin accounts don't (they are a visitor there), and the JSON API and
`/docs` answer 403 to the internet whoever asks. As a second guard, a request for the host in
`SENTINEL_PUBLIC_URL` counts as the internet too, which also makes invite and password-reset emails link to
applepie.tech.

Two shared demo logins live there (Dec 2026): `demo`, an owner on the first farm, which holds the real hub
and cameras and is the one the public sees; and `farmer1`, an owner on "Cornell orchard, 2026 season
(sample)", made by `server/tools/sample_season.py` from the Geneva 2026 weekly cards and the team Drive
cards: six traps on three blocks drawn over real orchard rows, a scout and a consultant, sprays, scouting and
the season's alerts (rebuild it with `--replace`). To show a day in the middle of a season, build a copy
with `--until` and serve it under `server/tools/as_of.py` at that day. Both have short
passwords, which only the command line allows (`add-user NAME --short-password`); anyone who knows one can
change that farm, so keep real growers' farms off those logins. The tunnel's
settings are in `/etc/cloudflared/config.yml` (`sudo systemctl status cloudflared`; `cloudflared tunnel
info apple-pi-server`). The Funnel address keeps working alongside it.

**On Cornell's network** a Pi has to be registered before it gets real internet: until then every
website it looks up resolves to Cornell's registration page. Register its Wi-Fi MAC at
mycomputers.cit.cornell.edu (Add Device with No Browser), then reconnect its Wi-Fi. Registration
expires (the Pi 5's runs to Jan 22 2027). If `curl` fails with "certificate is not yet valid", the
clock is wrong: `sudo timedatectl set-ntp true` once it has internet.
