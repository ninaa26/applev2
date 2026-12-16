"""FastAPI app: device upload API + the dashboard (log in once anyone has an account; see auth.py)."""

from __future__ import annotations

import base64
import binascii
import hashlib
import io
import json
import logging
import re
import secrets
import threading
from collections import Counter
from contextlib import asynccontextmanager
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import Any
from urllib.parse import quote, urlsplit
from zoneinfo import ZoneInfo

from fastapi import Cookie, Depends, FastAPI, File, Form, Header, HTTPException, Query, Request, UploadFile
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, RedirectResponse, Response
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from markupsafe import Markup
from PIL import Image
from pydantic import BaseModel, Field
from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from . import (
    __version__,
    alert_mail,
    alerts,
    arrivals,
    auth,
    biofix,
    catches,
    chart,
    compare,
    corrections,
    degree_days,
    errors,
    exports,
    fleet,
    fleetchart,
    health,
    liners,
    mail,
    mapview,
    oblr,
    photos,
    push,
    records,
    report,
    scouting,
    seasons,
    services,
    size,
    sprays,
    sprayweather,
    thresholds,
    weather,
)
from .db import get_session, init_db, session_scope
from .models import (
    ACTOR,
    LURE_TYPES,
    PESTS,
    ROLES,
    SPECIES,
    SPECIES_LABELS,
    Block,
    Capture,
    Card,
    Correction,
    Detection,
    Event,
    Farm,
    Firmware,
    LoginSession,
    Lure,
    Membership,
    Review,
    Spray,
    Track,
    Trap,
    User,
    utcnow,
)
from .settings import get_settings

HERE = Path(__file__).parent
# A capture uid becomes a file name: letters, digits, "_" and "-" only, so it can't point outside media/.
SAFE_UID = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]{0,79}")


class HubPairing(BaseModel):
    """A hub's report. Each entry is checked on its own in fleet.hub_pairing, so one camera sending
    something odd is skipped instead of failing the whole report."""

    waiting: list[Any] = Field(default=[], description="cameras asking to be added: {code, fw, rssi}", max_length=200)
    handed: list[Any] = Field(default=[], description="codes of cameras the hub has given their key", max_length=200)
    heard: list[Any] = Field(default=[], max_length=200,
                             description="its cameras' last check-ins: {trap_id, at, rssi, battery_v, error}")


class HubClaim(BaseModel):
    code: str = Field(default="", max_length=40, description="the pairing code on the hub's sticker")


# Headers that only a request from the internet carries: Tailscale Funnel marks each request it brings in, and
# Cloudflare adds the visitor's address and a ray id to each one its tunnel brings to the site's own domain.
INTERNET_HEADERS = ("tailscale-funnel-request", "cf-connecting-ip", "cf-ray")


def is_public(request: Request) -> bool:
    """A visitor from the internet: a request with one of those marks, or one asking for the site's public
    address (SENTINEL_PUBLIC_URL, e.g. applepie.tech). A tailnet device's requests have neither. Adding a mark
    by hand only makes a request see less, so it can't be used to get in; checking both ways means a tunnel
    that ever drops Cloudflare's headers still can't reach the forms."""
    if any(h in request.headers for h in INTERNET_HEADERS):
        return True
    public = urlsplit(get_settings().public_url).hostname
    host = (request.headers.get("host") or "").rsplit(":", 1)[0].lower()
    return bool(public) and host in (public, f"www.{public}")


def client_ip(request: Request) -> str:
    """The visitor's address: Cloudflare's tunnel brings every visitor from the same local address, and says
    whose request it is in CF-Connecting-IP. Used only to slow down password guessing, so a forged header can at
    worst spread one guesser's tries over more addresses; the per-account limit still holds."""
    if "cf-connecting-ip" in request.headers:
        return request.headers["cf-connecting-ip"][:64]
    return request.client.host if request.client else ""


def viewer(request: Request) -> auth.Viewer:
    """Who is asking (set by the login middleware; a request that skipped it sees nothing)."""
    return getattr(request.state, "viewer", auth.PUBLIC)


def safe_next(url: str, default: str = "/") -> str:
    """Only a path on this site, so a link can't send someone elsewhere after they log in. Browsers read a
    backslash as a slash ("/\\evil.example" is another site), so those go first; then no host and no scheme,
    and not "//" (browsers read "///evil.example" as another site too)."""
    url = url.replace("\\", "")
    parts = urlsplit(url)
    if url.startswith("/") and not url.startswith("//") and not parts.netloc and not parts.scheme:
        return url
    return default


def _page_context(request: Request) -> dict:
    """What every page gets: who is looking and what they may do (`can.act`, `can.manage`), the hidden
    field every form sends back, and how many insects wait in the sidebar's Review link."""
    v = viewer(request)
    ctx = {"viewer": v, "public": v.public, "can": {a: v.can(a) for a in auth.ACTIONS},
           "csrf_field": Markup('<input type="hidden" name="csrf" value="{}">').format(v.csrf) if v.csrf else ""}
    if v.public:
        return {**ctx, "nav_pending": 0, "nav_alerts": 0}
    with session_scope() as db:
        return {**ctx, "nav_pending": len(services.pending_reviews(db, farms=v.farms)),
                "nav_alerts": alerts.unseen_count(db, v.farms, v.user_id)}


async def check_form(request: Request) -> None:
    """Every form a logged-in browser sends carries its session's secret, so a page on another site can't
    send one in its name (on top of same_site_forms and the cookie's SameSite)."""
    v = viewer(request)
    ACTOR.set(v.user_id)  # events and reviews this request makes record who made them
    if request.method == "POST" and v.csrf and request.url.path != "/logout":
        form = await request.form()  # FastAPI keeps the parsed form for the route's own fields
        if not secrets.compare_digest(str(form.get("csrf", "")), v.csrf):
            raise HTTPException(403, "This form is out of date. Go back, reload the page and try again.")


log = logging.getLogger(__name__)

templates = Jinja2Templates(directory=str(HERE / "templates"), context_processors=[_page_context])


def _local(dt: datetime | None, fmt: str = "%b %d %H:%M") -> str:
    if dt is None:
        return "—"
    return dt.replace(tzinfo=UTC).astimezone(ZoneInfo(get_settings().timezone)).strftime(fmt)


def _ago(dt: datetime | None) -> str:
    if dt is None:
        return "never"
    s = (utcnow() - dt).total_seconds()
    if s < 90:
        return "just now"
    if s < 5400:
        return f"{int(s // 60)} min ago"
    if s < 172800:
        return f"{s / 3600:.0f} h ago"
    return f"{s / 86400:.0f} days ago"


templates.env.filters["local"] = _local
templates.env.filters["ago"] = _ago
templates.env.filters["fromiso"] = datetime.fromisoformat
templates.env.filters["week_temps"] = chart.span_temps
# What each event means, in a grower's words (Event.kind).
EVENT_LABELS = {
    "new_card": "New liner", "new_card_ignored": "Not a new liner after all: the same insects are still there",
    "card_full": "Liner is getting full", "card_old": "Liner is old", "glare": "Glare on the liner",
    "trap_added": "Trap added", "trap_changed": "Trap changed", "trap_removed": "Trap taken out", "trap_restored": "Trap put back",
    "firmware_asked": "Camera update sent", "firmware_updated": "Camera updated",
    "key_stopped": "Key stopped: its hub was removed, so the camera pairs again",
    "biofix_set": "Biofix set", "location_set": "Location set", "photo_asked": "Photo asked for",
    "key_replaced": "New key made", "person_invited": "Invited", "person_joined": "Joined the farm",
    "invite_cancelled": "Invite cancelled", "role_changed": "Role changed", "person_removed": "Taken off the farm",
    "reset_link_made": "Password reset link made", "shared": "Shown on the public address",
    "unshared": "No longer on the public address", "block_added": "Block added", "block_changed": "Block changed",
    "trap_moved": "Moved to a block", "lure_changed": "New lure", "lure_days_set": "Lure life changed", "report_contact": "Weekly report contact", "block_drawn": "Block drawn on the map", "scout_bloom": "Bloom stage", "scout_ofm_fruit": "OFM fruit check", "scout_harvest": "Harvest damage", "scout_oblr": "Leafroller sampling", "spray_added": "Spray", "spray_removed": "Spray taken off",
    "camera_swapped": "Camera swapped", "note_note": "Note", "note_spray": "Spray", "note_upkeep": "Trap fixed or moved",
}
CORRECTION_LABELS = {"add": "Added a box", "move": "Moved a box", "delete": "Removed a box", "label": "Relabelled a box",
                     "count": "Typed in the count", "ignore": "Left a photo out of the counts",
                     "unignore": "Brought a photo back into the counts", "fixed": "Marked a photo's problem fixed",
                     "checked": "Checked every box on a photo"}


def correction_note(c: Correction) -> str:
    after = c.after or {}
    if c.action == "add":
        return f"{SPECIES_LABELS.get(after.get('label', ''), after.get('label', ''))}" + (
            f", {after['n']} insects" if after.get("n", 1) > 1 else "")
    if c.action == "count":
        return ", ".join(f"{SPECIES_LABELS.get(k, k)} {v}" for k, v in after.items()) or "cleared"
    return ""


# The stylesheet's URL carries a hash of its contents, so a deploy never leaves a browser on a cached old copy.
CSS_V = hashlib.sha256((HERE / "static" / "app.css").read_bytes()).hexdigest()[:12]
JS_V = hashlib.sha256((HERE / "static" / "photo.js").read_bytes()).hexdigest()[:12]
MAP_V = hashlib.sha256((HERE / "static" / "map.js").read_bytes()).hexdigest()[:12]
_icons = templates.env.get_template("_icons.html").module  # the icon and logo macros, for every template
templates.env.globals.update(icon=_icons.icon, mark=_icons.mark)  # type: ignore[attr-defined]  # macros are attributes mypy can't see
templates.env.globals.update(SPECIES=SPECIES, SPECIES_LABELS=SPECIES_LABELS, PESTS=PESTS, version=__version__,
                             EVENT_LABELS=EVENT_LABELS, CSS_V=CSS_V, JS_V=JS_V, MAP_V=MAP_V, ROLES=ROLES, LURE_TYPES=LURE_TYPES,
                             HANG_BY=services.HANG_BY, PLACEMENT=services.PLACEMENT, SPACING=services.SPACING,
                             timedelta=timedelta,
                             WEATHER_NAMES=lambda src: weather_name(src), now_local=lambda: sprayweather.local_now())


def weather_name(source: str) -> str:
    """Where a trap's temperatures come from, in words."""
    if source and source.endswith("+om"):
        return weather_name(source[:-3]) + ", with Open-Meteo's model for the days it lacks"
    kind, _, rest = (source or "").partition(":")
    return {"newa": f"NEWA station {rest}", "trap": f"This trap's own sensor ({rest})",
            "om": "Open-Meteo's model at the trap's place (no station or sensor)"}.get(kind, source)


WINTER = (11, 12, 1, 2, 3)  # months the traps are put away in New York
PUT_AWAY = timedelta(days=14)  # no photo from any trap for this long in winter: the season is over


def season_over(rows: list[dict], now: datetime) -> date | None:
    """In winter, when no trap on the farm has sent a photo for two weeks: the day the last one did. Its
    traps are put away, not broken, so the orchard page says so instead of calling each one offline."""
    last = [r["health"]["last"].received_at for r in rows if r["health"].get("last")]
    if not last or services.local_date(now).month not in WINTER or now - max(last) < PUT_AWAY:
        return None
    return services.local_date(max(last))


def orchard_headline(rows: list[dict], hubs: list[dict], over: date | None = None) -> str:
    """The overview's title: the answer to "what do I do this week?" in one sentence."""
    if over is not None:
        return f"The {over.year} season is over: the traps last sent photos on {over:%B} {over.day}."
    def n_traps(n: int, verb: tuple[str, str]) -> str:
        return f"{'One trap' if n == 1 else f'{n} traps'} {verb[n != 1]}"

    states = [r["pheno"]["outlook"]["state"] for r in rows if r["pheno"]]
    down = sum(r["health"]["state"] == "offline" for r in rows) + sum(h["health"]["state"] == "offline" for h in hubs)
    if not rows:
        return "No cameras yet."
    if states.count("now"):
        return f"{n_traps(states.count('now'), ('has', 'have'))} something due now."
    if states.count("soon"):
        return f"{n_traps(states.count('soon'), ('has', 'have'))} something coming up this week."
    if down:
        return f"Nothing is due this week, but {down} device{' is' if down == 1 else 's are'} offline."
    return "Nothing is due this week."


TRAP_SORTS = {"": "Starred, then as added", "name": "Name", "block": "Block", "last": "Last photo, oldest first",
              "catch": "Catch, most first"}


def trap_finder(rows: list[dict], q: str, sort: str, only: str) -> list[dict]:
    """The Orchard page's trap list, searched by name or id, narrowed to one chip and sorted."""
    q = q.strip().lower()
    out = [r for r in rows if not q or q in r["trap"].id.lower() or q in (r["trap"].name or "").lower()]
    if only == "review":
        out = [r for r in out if r["pending"]]
    elif only in ("upkeep", "silent", "over"):
        out = [r for r in out if r[only]]
    keys = {
        "name": lambda r: (r["trap"].name or r["trap"].id).lower(),
        "block": lambda r: (r["trap"].block is None, r["trap"].block.name.lower() if r["trap"].block else "",
                            (r["trap"].name or r["trap"].id).lower()),
        "last": lambda r: r["health"]["last"].received_at if r["health"]["last"] else datetime.min,
        "catch": lambda r: -r["week"].get(r["trap"].lure, 0),
    }
    return sorted(out, key=keys[sort]) if sort in keys else out


def create_app(start_worker: bool = False) -> FastAPI:
    stop = threading.Event()

    errors.start()

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        init_db()
        thread = None
        if start_worker:
            from .pipeline.worker import run_forever

            thread = threading.Thread(target=run_forever, args=(stop,), daemon=True, name="worker")
            thread.start()
        yield
        stop.set()

    app = FastAPI(title="Apple Pi", version=__version__, lifespan=lifespan, dependencies=[Depends(check_form)])
    settings = get_settings()
    app.mount("/media", StaticFiles(directory=str(settings.media_dir)), name="media")
    app.mount("/static", StaticFiles(directory=str(HERE / "static")), name="static")

    # ---------------------------------------------------------------- forms from other sites, headers

    # The browser re-sends the dashboard password by itself, so any web page a teammate has open could post
    # the dashboard's forms (a firmware upload reaches every camera). Browsers mark a POST with the page it
    # came from: refuse it when that is another site. Traps, hubs and curl send no Origin and are let through.
    @app.middleware("http")
    async def same_site_forms(request: Request, call_next):
        if request.method not in ("GET", "HEAD", "OPTIONS") and not request.url.path.startswith("/api/"):
            origin = request.headers.get("origin") or request.headers.get("referer")
            host = request.headers.get("x-forwarded-host") or request.headers.get("host", "")
            if origin is not None and urlsplit(origin).netloc != host:
                return Response("This form must be sent from the dashboard itself.", status_code=403)
        response = await call_next(request)
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "DENY")  # no page may show the dashboard in a frame
        response.headers.setdefault("Referrer-Policy", "same-origin")
        return response

    # ---------------------------------------------------------------- who is asking

    # Traps and hubs sign their requests with their own key (a hub claiming its key has the code on its
    # sticker), /healthz says nothing worth hiding, and the login page needs its stylesheet.
    no_login = {"/api/v1/captures", "/healthz", "/login", "/manifest.webmanifest", "/sw.js"}
    no_login_prefixes = ("/api/v1/hub/", "/static/")
    # Pages for someone who can't log in yet (an invite, a forgotten password): open, and still know who is
    # logged in when someone is.
    login_optional = ("/invite/", "/forgot", "/reset/", "/confirm-email/")
    # Wrong passwords per address (the old shared password) and per address and account (logging in).
    throttle = auth.Throttle()

    # The internet sees these pages, read-only, with no password. A person who logs in from the internet gets
    # their farm as on the tailnet, except an admin (us), who is treated as any visitor there. The device API
    # (traps and hubs reach the server over the tailnet) and /docs never answer the internet.
    public_exact = {"/", "/healthz", "/weeks", "/compare", "/manifest.webmanifest", "/sw.js"}
    public_prefixes = ("/traps/", "/captures/", "/crops/", "/media/", "/static/")
    tailnet_only = ("/api/", "/docs", "/redoc", "/openapi.json")
    login_pages = {"/login", "/logout"}

    def shared_password(request: Request) -> Response | None:
        """Before anyone has an account: the old shared password (Basic auth), if one is set."""
        expected = get_settings().dashboard_password
        if not expected:
            return None
        who = request.client.host if request.client else ""
        if wait := throttle.wait(who):
            return Response("Too many wrong passwords. Try again in a few minutes.", status_code=429,
                            headers={"Retry-After": str(wait)})
        header = request.headers.get("authorization", "")
        scheme, _, token = header.partition(" ")
        try:
            given = base64.b64decode(token, validate=True).decode().partition(":")[2] if scheme.lower() == "basic" else ""
        except (binascii.Error, UnicodeDecodeError):
            given = ""
        if secrets.compare_digest(given.encode(), expected.encode()):
            return None
        if header:  # a browser's first visit, with no password yet, doesn't count
            throttle.fail(who)
        return Response("Password needed.", status_code=401,
                        headers={"WWW-Authenticate": 'Basic realm="Apple Pi", charset="UTF-8"'})

    @app.middleware("http")
    async def who_is_asking(request: Request, call_next):
        path = request.url.path
        internet = is_public(request)
        if internet:
            if path.startswith(tailnet_only):
                return Response("This public page is view-only.", status_code=403)
            if path.startswith("/static/") or path in ("/healthz", "/manifest.webmanifest", "/sw.js"):
                return await call_next(request)
        elif path in no_login or path.startswith(no_login_prefixes):
            return await call_next(request)
        with session_scope() as db:
            if internet:
                s = auth.session_for(db, request.cookies.get(auth.COOKIE, ""))
                if s is not None and not s.user.is_admin:
                    request.state.viewer = auth.viewer_for(db, s)
                elif path in login_pages or path.startswith(login_optional):
                    request.state.viewer = auth.ANON
                elif request.method in ("GET", "HEAD") and (path in public_exact or path.startswith(public_prefixes)):
                    request.state.viewer = auth.public_viewer(db)
                else:
                    return Response("This public page is view-only.", status_code=403)
            elif not auth.has_users(db):
                request.state.viewer = auth.TEAM
                refused = shared_password(request)
                if refused is not None:
                    return refused
            else:
                s = auth.session_for(db, request.cookies.get(auth.COOKIE, ""))
                if s is None and path.startswith(login_optional):
                    request.state.viewer = auth.ANON
                elif s is None:
                    if request.method in ("GET", "HEAD") and not path.startswith("/api/"):
                        nxt = path + (f"?{request.url.query}" if request.url.query else "")
                        return RedirectResponse(f"/login?next={quote(nxt)}", status_code=303)
                    return Response("Log in first.", status_code=401)
                else:
                    request.state.viewer = auth.viewer_for(db, s)
            if path.startswith("/media/"):  # photos are files under media/<trap id>/: only that trap's farm
                trap = db.get(Trap, path.split("/")[2])
                if trap is None or not request.state.viewer.sees(trap.farm_id):
                    return Response("No such photo.", status_code=404)
        return await call_next(request)

    def who_names(db: Session, rows) -> dict[int, str]:
        """The names of the people who made these events or reviews."""
        ids = {r.user_id for r in rows if r.user_id is not None}
        return {u.id: u.name or u.email for u in db.scalars(select(User).where(User.id.in_(ids)))} if ids else {}

    def fixed_by(db: Session, trap_ids: list[str], now: datetime) -> dict[str, tuple[str, datetime]]:
        """Who last corrected each trap's counts this season, by name, and when."""
        last = corrections.last_fixes(db, trap_ids, datetime(services.local_date(now).year, 1, 1))
        names = {u.id: u.name or u.email for u in db.scalars(select(User).where(User.id.in_({u for u, _ in last.values()})))}
        return {t: (names.get(u, "Someone no longer here"), at) for t, (u, at) in last.items()}

    def own_trap(db: Session, request: Request, trap_id: str, what: str = "no such trap") -> Trap:
        """The trap, if it is on one of the viewer's farms. Another farm's trap is "not found", as if it
        weren't there, so its id says nothing either."""
        trap = db.get(Trap, trap_id)
        if trap is None or not viewer(request).sees(trap.farm_id):
            raise HTTPException(404, what)
        return trap

    def own_block(db: Session, request: Request, block_id: int) -> Block:
        block = db.get(Block, block_id)
        if block is None or not viewer(request).sees(block.farm_id):
            raise HTTPException(404, "no such block")
        return block

    def need(action: str):
        def check(request: Request) -> auth.Viewer:
            v = viewer(request)
            if not v.can(action):
                raise HTTPException(403, "Your role on this farm can't do that.")
            return v
        return Depends(check)

    def is_https(request: Request) -> bool:
        return request.url.scheme == "https" or request.headers.get("x-forwarded-proto") == "https"

    # ---------------------------------------------------------------- logging in

    @app.get("/login", response_class=HTMLResponse)
    def login_page(request: Request, next: str = "/", db: Session = Depends(get_session)):
        if not auth.has_users(db):
            return RedirectResponse("/", status_code=303)
        return templates.TemplateResponse(request, "login.html", {"next": safe_next(next), "email": "", "error": None})

    @app.post("/login", response_class=HTMLResponse)
    def login(request: Request, email: str = Form(default=""), password: str = Form(default=""),
              next: str = Form(default="/"), db: Session = Depends(get_session)):
        who = client_ip(request)
        keys = (f"ip:{who}", f"email:{auth.normal_email(email)}")

        def again(error: str, status: int, headers: dict | None = None):
            return templates.TemplateResponse(request, "login.html", {"next": safe_next(next), "email": email[:254],
                                              "error": error}, status_code=status, headers=headers)

        if wait := throttle.wait(*keys):
            return again(f"Too many wrong passwords. Try again in {max(1, wait // 60)} minutes.", 429,
                         {"Retry-After": str(wait)})
        user = auth.authenticate(db, email, password[:auth.MAX_PASSWORD])
        if user is None:
            throttle.fail(*keys)
            return again("That login and password don't match an account.", 401)
        return log_in(request, db, user, safe_next(next))

    def log_in(request: Request, db: Session, user: User, to: str) -> Response:
        """Start a session for this browser and send it on."""
        token = auth.start_session(db, user, client_ip(request), request.headers.get("user-agent", ""))
        response = RedirectResponse(to, status_code=303)
        response.set_cookie(auth.COOKIE, token, max_age=int(auth.SESSION_IDLE.total_seconds()), httponly=True,
                            samesite="lax", secure=is_https(request))
        return response

    def site_url(request: Request) -> str:
        return get_settings().public_url or str(request.base_url).rstrip("/")

    # ---------------------------------------------------------------- people on a farm, invites, resets

    sends = auth.Throttle()  # reset emails asked for, per address and per account: no flooding an inbox

    def people_page(request: Request, db: Session, note: dict | None = None, error: str = "", status_code: int = 200):
        v = viewer(request)
        assert v.farm_id is not None  # need("people") means an owner on a farm, or an admin who picked one
        rows = auth.members(db, v.farm_id)
        on_other = {u.id for u, _ in rows if db.scalar(select(func.count(Membership.id)).where(
            Membership.user_id == u.id, Membership.farm_id != v.farm_id))}
        return templates.TemplateResponse(request, "people.html", {
            "farm": db.get_one(Farm, v.farm_id), "rows": rows, "invites": auth.open_invites(db, v.farm_id), "mail": mail.configured(), "note": note,
            "error": error, "on_other": on_other,
        }, status_code=status_code)

    def need_farm(v: auth.Viewer) -> int:
        if v.farm_id is None:
            raise HTTPException(409, "Pick a farm first (in the sidebar or on your Account page).")
        return v.farm_id

    @app.get("/people", response_class=HTMLResponse)
    def people(request: Request, db: Session = Depends(get_session), v: auth.Viewer = need("people")):
        need_farm(v)
        return people_page(request, db)

    @app.post("/people/invite", response_class=HTMLResponse)
    def invite_person(request: Request, email: str = Form(default=""), role: str = Form(default="scout"),
                      db: Session = Depends(get_session), v: auth.Viewer = need("people")):
        farm_id = need_farm(v)
        try:
            token = auth.invite(db, farm_id, email, role, by=v.user_id)
        except ValueError as e:
            return people_page(request, db, error=str(e), status_code=422)
        link = f"{site_url(request)}/invite/{token}"
        sent = mail.send(auth.normal_email(email), f"{v.name} asked you to join {v.farm} on Apple Pi",
                         f"{v.name} asked you to join {v.farm} on Apple Pi, the orchard trap cameras, as a {role}.\n\n"
                         f"Open this link to make your account (or join with the one you have):\n{link}\n\n"
                         f"It works once, for {auth.INVITE_DAYS} days. If you weren't expecting it, ignore it.\n")
        return people_page(request, db, note={"kind": "invite", "email": auth.normal_email(email), "link": link,
                                              "sent": sent})

    @app.post("/people/share")
    def share_farm(on: str = Form(default=""), db: Session = Depends(get_session), v: auth.Viewer = need("people")):
        auth.set_public(db, need_farm(v), on == "1")
        return RedirectResponse("/people#sharing", status_code=303)

    @app.post("/people/invites/{invite_id}/cancel")
    def cancel_invite(invite_id: int, db: Session = Depends(get_session), v: auth.Viewer = need("people")):
        try:
            auth.cancel_invite(db, need_farm(v), invite_id)
        except ValueError as e:
            raise HTTPException(404, str(e)) from e
        return RedirectResponse("/people", status_code=303)

    @app.post("/people/{user_id}/{action}", response_class=HTMLResponse)
    def person_action(user_id: int, action: str, request: Request, role: str = Form(default=""),
                      db: Session = Depends(get_session), v: auth.Viewer = need("people")):
        farm_id = need_farm(v)
        person = db.get(User, user_id)
        if person is None or not db.scalar(select(Membership.id).where(Membership.user_id == user_id,
                                                                         Membership.farm_id == farm_id)):
            raise HTTPException(404, "They aren't on this farm.")
        try:
            if action == "role":
                auth.set_role(db, farm_id, user_id, role)
            elif action == "remove":
                auth.remove_member(db, farm_id, user_id)
            elif action == "reset-link":
                # Only for someone on this farm alone: a reset link takes over the account, and with it any
                # other farm they are on, which this owner has no say over. An admin may for anyone.
                if v.role != "admin" and db.scalar(select(Membership.id).where(
                        Membership.user_id == user_id, Membership.farm_id != farm_id)):
                    raise ValueError(f"{person.email} is on another farm too: they can use Forgot password.")
                token = auth.start_reset(db, person, auth.RESET_HANDED)
                db.add(Event(kind="reset_link_made", farm_id=farm_id, payload={"note": person.email}))
                return people_page(request, db, note={"kind": "reset", "email": person.email, "sent": False,
                                                      "link": f"{site_url(request)}/reset/{token}"})
            else:
                raise HTTPException(404, "unknown action")
        except ValueError as e:
            return people_page(request, db, error=str(e), status_code=422)
        return RedirectResponse("/people", status_code=303)

    def bare(request: Request, name: str, ctx: dict, status_code: int = 200):
        return templates.TemplateResponse(request, name, ctx, status_code=status_code)

    @app.get("/invite/{token}", response_class=HTMLResponse)
    def invite_page(token: str, request: Request, db: Session = Depends(get_session)):
        inv = auth.invite_for(db, token)
        if inv is None:
            return bare(request, "invite.html", {"inv": None}, 404)
        return bare(request, "invite.html", {"inv": inv, "token": token, "has_account": auth.user_by_email(db, inv.email),
                                             "min_password": auth.MIN_PASSWORD, "error": ""})

    @app.post("/invite/{token}", response_class=HTMLResponse)
    def accept_invite(token: str, request: Request, name: str = Form(default=""), password: str = Form(default=""),
                      db: Session = Depends(get_session)):
        inv = auth.invite_for(db, token)
        if inv is None:
            return bare(request, "invite.html", {"inv": None}, 404)
        v = viewer(request)
        existing = auth.user_by_email(db, inv.email)
        if existing is not None:  # join with the account they have: only while logged in as it
            if v.user_id != existing.id:
                raise HTTPException(403, "Log in as the invited account first.")
            auth.accept_invite(db, inv, existing)
            db.get_one(LoginSession, v.session_id).farm_id = inv.farm_id
            return RedirectResponse("/", status_code=303)
        try:
            user = auth.add_user(db, inv.email, password, name=name, role=None)
        except ValueError as e:
            return bare(request, "invite.html", {"inv": inv, "token": token, "has_account": None, "name": name,
                                                 "min_password": auth.MIN_PASSWORD, "error": str(e)}, 422)
        auth.accept_invite(db, inv, user)
        return log_in(request, db, user, "/")

    @app.get("/forgot", response_class=HTMLResponse)
    def forgot_page(request: Request):
        return bare(request, "forgot.html", {"mail": mail.configured(), "sent_to": None})

    @app.post("/forgot", response_class=HTMLResponse)
    def forgot(request: Request, email: str = Form(default=""), db: Session = Depends(get_session)):
        """Always the same answer, so it doesn't tell anyone which emails have an account."""
        who = client_ip(request)
        keys = (f"ip:{who}", f"email:{auth.normal_email(email)}")
        user = auth.user_by_email(db, email)
        if (not sends.wait(*keys) and user is not None and user.disabled_at is None and "@" in user.email
                and mail.configured()):
            sends.fail(*keys)
            token = auth.start_reset(db, user)
            mail.send(user.email, "Set a new password for Apple Pi",
                      f"Someone (we hope you) asked to set a new password for {user.email} on Apple Pi.\n\n"
                      f"Open this link to choose one. It works once, for an hour:\n{site_url(request)}/reset/{token}\n\n"
                      "If it wasn't you, ignore this email: your password stays as it is.\n")
        return bare(request, "forgot.html", {"mail": mail.configured(), "sent_to": auth.normal_email(email)[:254]})

    @app.get("/reset/{token}", response_class=HTMLResponse)
    def reset_page(token: str, request: Request, db: Session = Depends(get_session)):
        r = auth.reset_for(db, token)
        return bare(request, "reset.html", {"ok": r is not None, "token": token, "min_password": auth.MIN_PASSWORD,
                                            "email": db.get_one(User, r.user_id).email if r else "", "error": ""},
                    200 if r else 404)

    @app.post("/reset/{token}", response_class=HTMLResponse)
    def reset_password(token: str, request: Request, password: str = Form(default=""), db: Session = Depends(get_session)):
        r = auth.reset_for(db, token)
        if r is None:
            return bare(request, "reset.html", {"ok": False}, 404)
        user = db.get_one(User, r.user_id)
        try:
            auth.set_password(db, user.email, password)  # logs out every browser
        except ValueError as e:
            return bare(request, "reset.html", {"ok": True, "token": token, "email": user.email, "error": str(e),
                                                "min_password": auth.MIN_PASSWORD}, 422)
        r.used_at = utcnow()
        return log_in(request, db, user, "/")

    def account_page(request: Request, db: Session, done: str = "", error: str = "", status_code: int = 200,
                     link: str = ""):
        user = db.get_one(User, viewer(request).user_id)
        p = alert_mail.pref(db, user.id)
        return templates.TemplateResponse(request, "account.html", {
            "user": user, "min_password": auth.MIN_PASSWORD, "done": done, "error": error,
            "pref": p, "confirmed": alert_mail.confirmed(user, p), "how_choices": alert_mail.HOW,
            "hours": alert_mail.HOURS, "kinds": alerts.KINDS, "mail": mail.configured(), "link": link,
            "phones": push.for_user(db, user.id), "push_key": push.public_key(),
        }, status_code=status_code)

    @app.post("/account/push")
    def push_on(request: Request, endpoint: str = Form(""), p256dh: str = Form(""), auth_key: str = Form("", alias="auth"),
                db: Session = Depends(get_session)):
        """This phone's push address, from the browser (push.js)."""
        user = account_user(request, db)
        try:
            sub = push.subscribe(db, user.id, endpoint, p256dh, auth_key, request.headers.get("user-agent", ""))
        except ValueError as e:
            return JSONResponse({"error": str(e)}, status_code=422)
        return JSONResponse({"id": sub.id, "label": sub.label})

    @app.post("/account/push/{sub_id}/remove")
    def push_off(sub_id: str, request: Request, db: Session = Depends(get_session)):
        user = account_user(request, db)
        sub = next((s for s in push.for_user(db, user.id) if str(s.id) == sub_id), None)
        if sub is None:
            raise HTTPException(404)
        push.unsubscribe(db, user.id, sub_id=sub.id)
        return RedirectResponse("/account#push", status_code=303)

    @app.post("/account/push/{sub_id}/test", response_class=HTMLResponse)
    def push_test(sub_id: str, request: Request, db: Session = Depends(get_session)):
        user = account_user(request, db)
        sub = next((s for s in push.for_user(db, user.id) if str(s.id) == sub_id), None)
        if sub is None:
            raise HTTPException(404)
        if push.test(sub):
            return account_page(request, db, done=f"Sent a test to {sub.label}. It should show in a few seconds.")
        push.unsubscribe(db, user.id, sub_id=sub.id)
        return account_page(request, db, error=f"{sub.label} no longer takes push alerts, so it was taken off the list.")

    def account_user(request: Request, db: Session) -> User:
        v = viewer(request)
        user = db.get(User, v.user_id) if v.user_id else None
        if user is None:
            raise HTTPException(403, "Log in first.")
        return user

    @app.post("/account/alerts", response_class=HTMLResponse)
    def save_alert_prefs(request: Request, how: str = Form(default=""), hour: int = Form(default=7),
                         kinds: list[str] = Form(default=[]), weekly: str = Form(default=""),
                         db: Session = Depends(get_session)):
        user = account_user(request, db)
        try:
            alert_mail.save(db, user.id, how, hour, kinds, weekly=bool(weekly))
        except ValueError as e:
            return account_page(request, db, error=str(e), status_code=422)
        return account_page(request, db, done="Saved what you hear about.")

    @app.post("/account/confirm-email", response_class=HTMLResponse)
    def send_confirm(request: Request, db: Session = Depends(get_session)):
        user = account_user(request, db)
        keys = (f"confirm:{user.id}",)
        if sends.wait(*keys):
            return account_page(request, db, error="Several links went out just now. Try again in a few minutes.",
                                status_code=429)
        sends.fail(*keys)
        token = alert_mail.start_confirm(db, user)
        url = f"{site_url(request)}/confirm-email/{token}"
        if mail.configured():
            mail.send(user.email, "Confirm your email for Apple Pi alerts",
                      f"Open this link to get Apple Pi alerts at {user.email}. It works once, for "
                      f"{alert_mail.CONFIRM_DAYS} days:\n{url}\n\nIf you didn't ask for this, ignore this email.\n")
            return account_page(request, db, done=f"We've emailed a link to {user.email}. Open it to start getting alerts.")
        return account_page(request, db, link=url,
                            done="This server can't send email yet, so here is the link. Open it to confirm.")

    @app.get("/confirm-email/{token}", response_class=HTMLResponse)
    def confirm_email(token: str, request: Request, db: Session = Depends(get_session)):
        user = alert_mail.confirm(db, token)
        return bare(request, "confirm_email.html", {"email": user.email if user else ""}, 200 if user else 404)

    @app.get("/account", response_class=HTMLResponse)
    def account(request: Request, db: Session = Depends(get_session)):
        if viewer(request).user_id is None:  # no accounts yet: nothing to show
            return RedirectResponse("/", status_code=303)
        return account_page(request, db)

    @app.post("/account/password", response_class=HTMLResponse)
    def change_password(request: Request, current: str = Form(default=""), new: str = Form(default=""),
                        db: Session = Depends(get_session)):
        v = viewer(request)
        user = account_user(request, db)
        who = request.client.host if request.client else ""
        keys = (f"ip:{who}", f"email:{user.email}")
        if throttle.wait(*keys):
            return account_page(request, db, error="Too many wrong passwords. Try again in a few minutes.", status_code=429)
        if auth.authenticate(db, user.email, current[:auth.MAX_PASSWORD]) is None:
            throttle.fail(*keys)
            return account_page(request, db, error="Your password now isn't right, so nothing changed.", status_code=422)
        try:
            auth.set_password(db, user.email, new, keep=v.session_id)
        except ValueError as e:
            return account_page(request, db, error=str(e), status_code=422)
        return account_page(request, db, done="Password changed. Other phones and computers will need to log in again.")

    @app.post("/farm")
    def pick_farm(request: Request, farm_id: str = Form(default=""), next: str = Form(default="/"),
                  db: Session = Depends(get_session)):
        """Look at another of your farms (an admin: any farm, or every farm with an empty farm_id)."""
        s = db.get(LoginSession, viewer(request).session_id) if viewer(request).session_id else None
        try:
            want = int(farm_id) if farm_id else None
        except ValueError:
            want = -1
        if s is None or want == -1 or not auth.can_pick(db, s, want):
            raise HTTPException(404, "no such farm")
        s.farm_id = want
        # a trap page of the farm just left would be "not found": go to the new farm's orchard instead
        return RedirectResponse(safe_next(next) if safe_next(next) in ("/", "/review", "/manage", "/account") else "/",
                                status_code=303)

    @app.post("/logout")
    def logout(ap_session: str = Cookie(default=""), db: Session = Depends(get_session)):
        auth.end_session(db, ap_session)
        response = RedirectResponse("/login", status_code=303)
        response.delete_cookie(auth.COOKIE)
        response.headers["Clear-Site-Data"] = '"cache", "storage"'  # the pages kept for no signal (sw.js)
        return response

    # ---------------------------------------------------------------- installing on a phone (stage 15a)

    @app.get("/manifest.webmanifest")
    def manifest():
        return JSONResponse({
            "name": "Apple Pi", "short_name": "Apple Pi", "description": "Orchard moth traps: catches, timing, alerts.",
            "start_url": "/", "scope": "/", "display": "standalone", "background_color": "#f8f4ee",
            "theme_color": "#f8f4ee",
            "icons": [{"src": f"/static/icon-{n}.png", "sizes": f"{n}x{n}", "type": "image/png", "purpose": "any maskable"}
                      for n in (192, 512)],
        }, media_type="application/manifest+json")

    @app.get("/sw.js")
    def service_worker():
        """At the root, so it can keep every page (a worker only reaches pages under its own path)."""
        return FileResponse(Path(__file__).parent / "static" / "sw.js", media_type="text/javascript",
                            headers={"Cache-Control": "no-cache"})

    # ---------------------------------------------------------------- device API

    def device_trap(authorization: str = Header(default=""), db: Session = Depends(get_session)) -> Trap:
        key = authorization.removeprefix("Bearer ").strip()
        trap = db.scalar(select(Trap).where(Trap.api_key_hash == services.hash_key(key))) if key else None
        if trap is None:
            raise HTTPException(401, "unknown or missing trap API key")
        if trap.retired_at is not None:
            raise HTTPException(410, f"trap {trap.id} was removed from the orchard on the dashboard")
        services.note_seen(trap)
        return trap

    def hub_trap(trap: Trap = Depends(device_trap), db: Session = Depends(get_session)) -> Trap:
        if trap.kind not in services.HUB_KINDS:
            raise HTTPException(403, f"{trap.id} is a camera, not a hub")
        fleet.hub_key_used(db, trap)
        return trap

    # A plain def: FastAPI runs it in a worker thread. As `async def`, its database and file work blocked the
    # event loop, and with it every other request, for as long as an upload took.
    @app.post("/api/v1/captures", status_code=201)
    def upload_capture(
        image: UploadFile = File(...),
        meta: str = Form(...),
        trap: Trap = Depends(device_trap),
        db: Session = Depends(get_session),
    ):
        try:
            m = json.loads(meta)
            captured = datetime.fromisoformat(m["captured_at"])
        except (ValueError, KeyError, TypeError) as e:
            raise HTTPException(422, f"bad meta: {e}") from e
        if m.get("trap_id") not in (None, trap.id):
            raise HTTPException(422, f"meta trap_id {m.get('trap_id')!r} does not match this key's trap {trap.id!r}")
        captured = captured.astimezone(UTC).replace(tzinfo=None) if captured.tzinfo else captured
        uid = str(m.get("capture_uid") or Path(image.filename or "capture").stem)
        if not SAFE_UID.fullmatch(uid):
            raise HTTPException(422, f"bad capture_uid {uid!r}: use letters, digits, _ and - (max 80)")

        existing = db.scalar(select(Capture).where(Capture.trap_id == trap.id, Capture.uid == uid))
        if existing is not None:
            return JSONResponse(
                {"capture_id": existing.id, "card_id": existing.card_id, "config": trap.device_config or {}, "duplicate": True},
                status_code=409,
            )

        limit = int(settings.max_upload_mb * 1_000_000)
        data = image.file.read(limit + 1)
        if len(data) > limit:
            raise HTTPException(413, f"photo larger than {settings.max_upload_mb:g} MB")
        try:
            with Image.open(io.BytesIO(data)) as im:
                im.verify()
        except Exception:
            raise HTTPException(422, "image is not a readable picture") from None

        # A photo goes on the liner that was in the trap when it was taken, not the one there when it arrives:
        # photos wait in the trap's (or hub's) queue while the server is out of reach, and a liner may have
        # been changed on the dashboard meanwhile. A "new liner" photo only opens one if it is the newest.
        current = services.open_card(db, trap.id)
        if current is None or (m.get("new_card") and current.installed_at < captured):
            card = services.start_new_card(db, trap.id, at=captured, note="from trap" if m.get("new_card") else "first photo")
        else:
            card = services.card_at(db, trap.id, captured)  # type: ignore[assignment]  # the trap has a liner, so this finds one

        rel = Path(trap.id) / captured.strftime("%Y/%m/%d") / f"{uid}.jpg"
        dest = settings.media_dir / rel
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(data)

        env, power = m.get("env") or {}, m.get("power") or {}
        cap = Capture(
            trap_id=trap.id, card_id=card.id, uid=uid, captured_at=captured, image_path=str(rel),
            wake_reason=m.get("wake_reason", ""), temp_c=env.get("temp_c"), rh=env.get("rh"),
            battery_v=power.get("battery_v"), meta=m, status="new",
        )
        db.add(cap)
        fleet.note_firmware(db, trap, str((m.get("device") or {}).get("sw_version") or ""))
        if trap.photo_requested_at is not None and captured >= trap.photo_requested_at:
            trap.photo_requested_at = None  # the photo asked for on the dashboard (or a newer one) is here
        db.flush()
        return {"capture_id": cap.id, "card_id": card.id, "config": trap.device_config or {}}

    @app.get("/api/v1/hub/nodes")
    def api_hub_nodes(trap: Trap = Depends(device_trap), db: Session = Depends(get_session)):
        """The ESP32 traps this hub takes photos from, with their key hashes so the hub can check them,
        which of them have a photo asked for on the dashboard, and which have firmware to install."""
        fleet.hub_key_used(db, trap)
        return {"nodes": services.hub_nodes(db, trap.id), "photo_requests": services.photo_requests(db, trap.id),
                "firmware": fleet.hub_firmware(db, trap.id)}

    @app.get("/api/v1/hub/firmware/{version}")
    def api_hub_firmware(version: str, trap: Trap = Depends(hub_trap)):
        try:
            path = fleet.firmware_path(version)
        except ValueError as e:
            raise HTTPException(404, str(e)) from e
        if not path.exists():
            raise HTTPException(404, f"no firmware {version}")
        return FileResponse(path, media_type="application/octet-stream")

    @app.post("/api/v1/hub/pairing")
    def api_hub_pairing(body: HubPairing, trap: Trap = Depends(hub_trap), db: Session = Depends(get_session)):
        """Cameras near this hub asking to be added, and keys it has handed over; replies with new keys."""
        health.note_checkins(db, trap, body.heard)
        return {"assigned": fleet.hub_pairing(db, trap, body.waiting, body.handed)}

    @app.post("/api/v1/hub/claim")
    def api_hub_claim(body: HubClaim, db: Session = Depends(get_session)):
        """A new hub with no key asks with the pairing code on its sticker; 404 until it is added on the dashboard."""
        got = fleet.claim_hub(db, body.code)
        if got is None:
            raise HTTPException(404, "not added on the dashboard yet")
        return got

    @app.get("/api/v1/traps")
    def api_traps(request: Request, db: Session = Depends(get_session)):
        out = []
        for t in services.active_traps(db, viewer(request).farms):
            h = services.trap_health(db, t)
            out.append({
                "id": t.id, "name": t.name, "lure": t.lure, "kind": t.kind, "hub_id": t.hub_id, "state": h["state"],
                "last_photo_at": h["last"].captured_at.isoformat() if h.get("last") else None,
                "week_counts": dict(services.week_counts(db, t.id)),
                "pending_reviews": len(services.pending_reviews(db, t.id)),
            })
        return out

    @app.get("/api/v1/traps/{trap_id}/counts")
    def api_counts(trap_id: str, request: Request, days: int = 30, db: Session = Depends(get_session)):
        own_trap(db, request, trap_id)
        return [{"date": r["date"].isoformat(), "counts": r["counts"]} for r in services.daily_counts(db, trap_id, days)]

    @app.get("/healthz")
    def healthz(db: Session = Depends(get_session)):
        """For the deploy check and the outside uptime check: up, and the database answers."""
        try:
            db.execute(text("SELECT 1"))
        except Exception:
            log.exception("health check: the database didn't answer")
            return JSONResponse({"ok": False, "version": __version__, "error": "database"}, status_code=503)
        return {"ok": True, "version": __version__}

    # ---------------------------------------------------------------- dashboard actions

    @app.post("/traps/{trap_id}/new-card")
    def new_card(trap_id: str, request: Request, note: str = Form(default="installed from dashboard"),
                 lure: str = Form(default=""), db: Session = Depends(get_session), _: auth.Viewer = need("act")):
        own_trap(db, request, trap_id)
        try:
            services.start_new_card(db, trap_id, note=note, lure=lure or None)
        except ValueError as e:
            raise HTTPException(422, str(e)) from e
        return RedirectResponse(f"/traps/{trap_id}", status_code=303)

    @app.post("/traps/{trap_id}/biofix")
    def set_biofix(trap_id: str, request: Request, date: str = Form(default=""), db: Session = Depends(get_session),
                   _: auth.Viewer = need("manage")):
        """Confirm the biofix, or set another date (YYYY-MM-DD); empty goes back to the one from the catches."""
        trap = own_trap(db, request, trap_id)
        if not date.strip():
            trap.biofix_date = None
            db.add(Event(trap_id=trap.id, kind="biofix_set", payload={"note": "back to the date from the catches"}))
        else:
            try:
                when = datetime.strptime(date.strip(), "%Y-%m-%d").date()
            except ValueError:
                raise HTTPException(422, "biofix date must be YYYY-MM-DD") from None
            if when > services.local_date(services.utcnow()):
                raise HTTPException(422, "the biofix can't be in the future")
            trap.biofix_date = when
            db.add(Event(trap_id=trap.id, kind="biofix_set", payload={"note": when.strftime("%b %-d, %Y")}))
        return RedirectResponse(f"/traps/{trap_id}", status_code=303)

    @app.post("/traps/{trap_id}/location")
    def set_location(trap_id: str, request: Request, lat: str = Form(default=""), lon: str = Form(default=""),
                     next: str = Form(default=""), db: Session = Depends(get_session), _: auth.Viewer = need("manage")):
        """Where a trap or hub is: for the map, and for the weather on its (or its cameras') photos. Both empty
        forgets it. The map's dragged pins send this too, asking for JSON back instead of the trap page."""
        trap = own_trap(db, request, trap_id)
        wants_json = "application/json" in request.headers.get("accept", "")
        try:
            where = weather.parse_location(lat, lon)
        except ValueError as e:
            if wants_json:
                return JSONResponse({"error": str(e)}, status_code=422)
            raise HTTPException(422, str(e)) from e
        if where != (trap.lat, trap.lon):
            trap.lat, trap.lon = where
            weather.forget(db, trap)
            db.add(Event(trap_id=trap.id, kind="location_set",
                         payload={"note": f"{where[0]:.5f}, {where[1]:.5f}" if where[0] is not None else "cleared"}))
        if wants_json:
            return JSONResponse({"id": trap.id, "lat": trap.lat, "lon": trap.lon})
        return RedirectResponse(safe_next(next) if next else f"/traps/{trap_id}", status_code=303)

    @app.post("/traps/{trap_id}/block")
    def set_block(trap_id: str, request: Request, block: str = Form(default=""), db: Session = Depends(get_session),
                  _: auth.Viewer = need("manage")):
        """Put the trap in a block of its farm by name (a new name makes the block), or in none."""
        services.move_trap(db, own_trap(db, request, trap_id), block)
        return RedirectResponse(f"/traps/{trap_id}", status_code=303)

    def parse_day(text: str) -> date:
        """A date from a form, today when empty."""
        if not text.strip():
            return services.local_date(utcnow())
        try:
            return datetime.strptime(text.strip(), "%Y-%m-%d").date()
        except ValueError:
            raise HTTPException(422, "The date must be a date, like 2026-06-01.") from None

    @app.post("/traps/{trap_id}/lure")
    def new_lure(trap_id: str, request: Request, species: str = Form(...), kind: str = Form(...),
                 on: str = Form(default=""), db: Session = Depends(get_session), _: auth.Viewer = need("act")):
        trap = own_trap(db, request, trap_id)
        try:
            services.record_lure(db, trap, species, kind, parse_day(on))
        except ValueError as e:
            raise HTTPException(422, str(e)) from e
        return RedirectResponse(f"/traps/{trap_id}#lure", status_code=303)

    @app.post("/traps/{trap_id}/star")
    def star(trap_id: str, request: Request, next: str = Form(default=""), db: Session = Depends(get_session)):
        """Star a trap for yourself, or unstar it: starred traps go first on the Orchard page."""
        v = viewer(request)
        if not v.user_id:
            raise HTTPException(403, "Log in to star traps.")
        own_trap(db, request, trap_id)
        services.toggle_star(db, v.user_id, trap_id)
        return RedirectResponse(safe_next(next, f"/traps/{trap_id}"), status_code=303)

    def not_public(request: Request) -> auth.Viewer:
        v = viewer(request)
        if v.public:
            raise HTTPException(403, "This public page is view-only.")
        return v

    @app.get("/weeks", response_class=HTMLResponse)
    def weeks_page(request: Request, species: str = "", per: str = "week", span: str = "8",
                   db: Session = Depends(get_session)):
        """The trap network's table: traps grouped by block down the side, weeks across, one pest at a time."""
        v = viewer(request)
        traps = services.camera_traps(db, v.farms)
        lures = [sp for sp in PESTS if any(t.lure == sp for t in traps)] or PESTS
        species = species if species in PESTS else lures[0]
        today = services.local_date(utcnow())
        weeks = catches.season_weeks(today) if span == "season" else catches.weeks_back(8 if span != "4" else 4, today)
        per_day = per == "day"
        shown = [t for t in traps if t.lure == species]
        table = catches.week_table(db, shown, species, weeks, per_day)
        levels = {}
        for g in table:
            for r in g["rows"]:
                rl = thresholds.rule(db, r.trap)
                for w in weeks:
                    n = r.counts[w]
                    levels[(r.trap.id, w)] = rl.level(None if n is None else n * 7 if per_day else n, w)
        doubt = health.count_doubts(db, shown, {w: (w - timedelta(days=6), w) for w in weeks})
        # The pest across the orchard, from the first week shown (or the first photo of the season) to today.
        oc_start = weeks[0] - timedelta(days=6)
        if span == "season":
            firsts = [d for t in shown if (d := services.first_photo_day(db, t.id, today.year))]
            if firsts:  # from the Monday of the week the first trap went out
                oc_start = max(oc_start, min(firsts) - timedelta(days=min(firsts).weekday()))
        oc = chart.build_orchard(db, shown, species, oc_start, today)
        return templates.TemplateResponse(request, "weeks.html", {
            "oc": oc, "oc_narrow": chart.geometry(oc, 360) if oc else None,
            "oc_wide": chart.geometry(oc, 860) if oc else None,
            "levels": levels, "doubt": doubt, "threshold": thresholds.for_block(None, species),
            "no_threshold": thresholds.NO_THRESHOLD.get(species), "small_trap_note": thresholds.SMALL_TRAP_NOTE,
            "species": species, "lures": lures, "per_day": per_day, "span": span, "weeks": weeks, "today": today,
            "table": table, "others": len(traps) - len(shown),
            "dates": {t.id: catches.capture_dates(db, t, today.year) for t in shown},
            "season_start": date(today.year, 1, 1),
        })

    def report_farm(db: Session, v: auth.Viewer) -> Farm | None:
        """The farm the report is for: the one being looked at, else the viewer's first (or the only one)."""
        if v.farm_id is not None:
            return db.get(Farm, v.farm_id)
        q = select(Farm).order_by(Farm.id)
        if v.farms is not None:
            q = q.where(Farm.id.in_(v.farms))
        return db.scalar(q)

    @app.get("/compare", response_class=HTMLResponse)
    def compare_page(request: Request, year: str = "", span: str = "", by: str = "trap", block: str = "",
                     species: str = "", db: Session = Depends(get_session)):
        """One chart per pest, a line per trap or per block, week by week through a season."""
        v = viewer(request)
        today = services.local_date(utcnow())
        traps = services.camera_traps(db, v.farms)
        blocks = sorted({t.block.name for t in traps if t.block})
        if block:
            traps = [t for t in traps if t.block and t.block.name == block]
        years = compare.years(db, traps, today)
        yr = int(year) if year.isdigit() and int(year) in years else today.year
        by = by if by in ("trap", "block") else "trap"
        pests = [sp for sp in PESTS if any(t.lure == sp for t in traps) and (not species or sp == species)]
        if span not in compare.SPANS:  # May to September, unless that has nothing and the rest of the year has
            span = "season"
            charts = [compare.build(db, traps, sp, compare.weeks_for(yr, span, today), by) for sp in pests]
            if not any(c.has_data for c in charts):
                span = "year"
        weeks = compare.weeks_for(yr, span, today)
        charts = [compare.build(db, traps, sp, weeks, by) for sp in pests]
        return templates.TemplateResponse(request, "compare.html", {
            "charts": [(c, compare.geometry(c, 360), compare.geometry(c, 860)) for c in charts],
            "years": years, "year": yr, "span": span, "spans": compare.SPANS, "by": by, "blocks": blocks,
            "block": block if block in blocks else "", "species": species, "weeks": weeks,
            "empty_season": span == "season" and not any(c.has_data for c in charts),
        })

    @app.get("/seasons", response_class=HTMLResponse)
    def seasons_page(request: Request, year: str = "", db: Session = Depends(get_session)):
        """A season against the one before: where the pressure was, disruption, catch against damage."""
        v = not_public(request)  # harvest damage is the farm's own business
        today = services.local_date(utcnow())
        traps = services.camera_traps(db, v.farms)
        years = compare.years(db, traps, today)
        yr = int(year) if year.isdigit() and int(year) in years else today.year
        pests = []
        for sp in PESTS:
            blocks = seasons.build(db, traps, sp, yr)
            if blocks:
                pests.append({"pest": sp, "label": seasons.label(sp), "blocks": blocks,
                              "disruption": seasons.disruption(blocks),
                              "check": seasons.model_check(db, traps, sp, yr, today)})
        return templates.TemplateResponse(request, "seasons.html", {
            "years": years, "year": yr, "pests": pests, "change": seasons.change, "share": scouting.share,
            "this_year": yr == today.year,
        })

    @app.get("/map", response_class=HTMLResponse)
    def map_page(request: Request, show: str = "d7", db: Session = Depends(get_session)):
        """Traps as pins on a map, with the same traps as a list under it."""
        v = not_public(request)  # where a farm's traps are is the farm's business
        all_pins = mapview.pins(db, services.camera_traps(db, v.farms))
        placed = [p for p in all_pins if p["lat"] is not None and p["lon"] is not None]
        show = show if show in dict(mapview.SHOWN) else "d7"
        # With no camera placed yet, a hub's place still lets someone who manages the farm start dragging pins.
        centre = mapview.centre(placed) or mapview.centre(
            [{"lat": h.lat, "lon": h.lon} for h in services.hubs(db, v.farms) if h.lat is not None])
        farm_blocks = services.blocks(db, v.farms)
        drawn = mapview.shapes(farm_blocks)
        if centre is None and drawn["features"]:
            ring = drawn["features"][0]["geometry"]["coordinates"][0]
            centre = (sum(p[1] for p in ring) / len(ring), sum(p[0] for p in ring) / len(ring))
        return templates.TemplateResponse(request, "map.html", {
            "blocks": [{"id": b.id, "name": b.name, "drawn": bool(b.shape)} for b in farm_blocks], "shapes": drawn,
            "cover_m": round(mapview.cover_radius_m(), 1), "too_close": mapview.too_close(placed),
            "spacing_ft": mapview.SPACING_FT,
            "pins": all_pins, "placed": placed, "unplaced": [p for p in all_pins if p not in placed],
            "centre": centre, "show": show, "shown": mapview.SHOWN, "csrf": v.csrf or "",
        })

    @app.get("/report", response_class=HTMLResponse)
    def report_page(request: Request, week: str = "", db: Session = Depends(get_session)):
        """The weekly report as a page, for any week; prints as the PDF."""
        v = not_public(request)
        farm = report_farm(db, v)
        if farm is None:
            raise HTTPException(404, "No farm yet.")
        today = services.local_date(utcnow())
        latest = report.last_full_week(today)
        try:
            wk = catches.week_ending(date.fromisoformat(week)) if week else latest
        except ValueError:
            raise HTTPException(422, "Give the week as a date, like 2026-06-14.") from None
        wk = min(wk, catches.week_ending(today))
        r = report.build(db, farm, wk)
        return templates.TemplateResponse(request, "report.html", {
            "r": r, "latest": latest, "this_week": catches.week_ending(today),
            "weeks": [latest - timedelta(weeks=i) for i in range(-1, 12)], "sent_when": report.SENT_WHEN,
            "can_contact": v.can("people"), "to": report.recipients(db, farm) if v.can("people") else [],
            "error": request.query_params.get("error", ""),
        })

    RECORDS = {"scouting": "Weekly scouting report", "season": "Season record", "biofix": "Biofix record sheet"}

    def records_week(week: str, today: date) -> date:
        try:
            wk = catches.week_ending(date.fromisoformat(week)) if week else report.last_full_week(today)
        except ValueError:
            raise HTTPException(422, "Give the week as a date, like 2026-06-14.") from None
        return min(wk, catches.week_ending(today))

    @app.get("/records", response_class=HTMLResponse)
    def records_page(request: Request, show: str = "scouting", week: str = "", year: str = "", block: str = "",
                     db: Session = Depends(get_session)):
        """Records for audits, filled in from the traps: the weekly scouting report, a block's season record and
        NEWA's biofix record sheet. Each prints as a PDF."""
        v = not_public(request)
        today = services.local_date(utcnow())
        show = show if show in RECORDS else "scouting"
        traps = records.cameras(db, v.farms)
        years = compare.years(db, traps, today)
        yr = int(year) if year.isdigit() and int(year) in years else today.year
        ctx: dict[str, Any] = {"show": show, "kinds": RECORDS, "years": years, "year": yr, "farm": report_farm(db, v)}
        if show == "scouting":
            wk = records_week(week, today)
            latest = report.last_full_week(today)
            ctx.update(week=wk, rows=records.scouting(db, traps, wk), this_week=catches.week_ending(today),
                       weeks=[latest - timedelta(weeks=i) for i in range(-1, 26)])
        elif show == "season":
            blocks = services.blocks(db, v.farms)
            b = next((x for x in blocks if str(x.id) == block), blocks[0] if blocks else None)
            ctx.update(blocks=blocks, block=b, season=records.season(db, b, yr, today) if b else None,
                       share=scouting.share, summary=scouting.summary, spray_until=sprays.until)
        else:
            ctx.update(rows=records.biofix_sheet(db, traps, yr))
        return templates.TemplateResponse(request, "records.html", ctx)

    @app.get("/records/scouting.csv")
    def records_scouting_csv(request: Request, week: str = "", db: Session = Depends(get_session)):
        v = not_public(request)
        wk = records_week(week, services.local_date(utcnow()))
        head, rows = records.scouting_rows(records.scouting(db, records.cameras(db, v.farms), wk), wk)
        return Response(exports.as_csv(head, rows), media_type="text/csv; charset=utf-8", headers={
            "Content-Disposition": f'attachment; filename="apple-pi-scouting-report-{wk}.csv"'})

    @app.post("/report/contact")
    def report_contact(request: Request, email: str = Form(default=""), db: Session = Depends(get_session),
                       v: auth.Viewer = need("people")):
        """The farm's extension contact (or anyone without an account) who also gets the weekly report."""
        farm = db.get_one(Farm, need_farm(v))
        email = auth.normal_email(email)[:254]
        user_part, at, domain = email.partition("@")
        if email and not (at and user_part and "." in domain.strip(".") and "@" not in domain
                          and not any(c.isspace() for c in email)):
            return RedirectResponse("/report?error=That+doesn%27t+look+like+an+email+address.", status_code=303)
        old = farm.report_to
        farm.report_to = email[:254]
        db.add(Event(kind="report_contact", farm_id=farm.id, user_id=v.user_id,
                     payload={"note": f"{old or 'nobody'} → {email or 'nobody'}"}))
        return RedirectResponse("/report#send", status_code=303)

    @app.get("/export/{kind}.{fmt}")
    def export(kind: str, fmt: str, request: Request, start: str = "", end: str = "", species: str = "",
               per: str = "week", trap: str = "", db: Session = Depends(get_session)):
        """Catches to download: daily, weekly (the network's layout) or biofix; as csv or xlsx."""
        v = not_public(request)
        if kind not in ("daily", "weekly", "biofix") or fmt not in ("csv", "xlsx"):
            raise HTTPException(404)
        today = services.local_date(utcnow())
        try:
            first = date.fromisoformat(start) if start else date(today.year, 1, 1)
            last = min(date.fromisoformat(end), today) if end else today
        except ValueError:
            raise HTTPException(422, "Dates must look like 2026-06-01.") from None
        if first > last or (last - first).days > 3 * 366:
            raise HTTPException(422, "Pick a start before the end, at most three years apart.")
        traps = [own_trap(db, request, trap)] if trap else services.camera_traps(db, v.farms)
        if kind == "daily":
            head, rows = exports.daily_rows(db, traps, first, last)
        elif kind == "weekly":
            head, rows = exports.weekly_rows(db, traps, first, last, [species] if species in PESTS else PESTS,
                                             per_day=per == "day")
        else:
            head, rows = exports.biofix_rows(db, traps, last.year)
        name = f"apple-pi-{kind}-{first.isoformat()}-to-{last.isoformat()}"
        if fmt == "csv":
            body, media = exports.as_csv(head, rows), "text/csv; charset=utf-8"
        else:
            body = exports.as_xlsx(head, rows, kind)
            media = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
        return Response(body, media_type=media, headers={"Content-Disposition": f'attachment; filename="{name}.{fmt}"'})

    @app.get("/preseason", response_class=HTMLResponse)
    def preseason(request: Request, db: Session = Depends(get_session)):
        """What every trap needs before the season, to print and take round the orchard."""
        v = viewer(request)
        if v.public:
            raise HTTPException(403, "This public page is view-only.")
        rows = services.preseason(db, v.farms)
        return templates.TemplateResponse(request, "preseason.html", {
            "rows": rows, "hang_by": services.HANG_BY, "battery_low": services.BATTERY_LOW_V,
            "today": services.local_date(utcnow()), "pests": sorted({r["trap"].lure for r in rows}, key=PESTS.index),
        })

    @app.get("/fleet", response_class=HTMLResponse)
    def fleet_page(request: Request, show: str = "", db: Session = Depends(get_session)):
        """How every camera is doing, for whoever looks after the hardware: tiles that each open the cameras
        they count (?show=battery:low), then every camera worst first. Not on the public address."""
        v = viewer(request)
        if v.public:
            raise HTTPException(403, "This public page is view-only.")
        f = health.fleet(db, services.camera_traps(db, v.farms), services.hubs(db, v.farms))
        group, _, state = show.partition(":")
        tile = next((t for t in f["tiles"] if t["group"] == group and t["state"] == state), None)
        rows = [h for h in f["rows"] if h.state(group) == state] if tile else f["rows"]
        return templates.TemplateResponse(request, "fleet.html", {
            **f, "shown": rows, "tile": tile, "now": utcnow(), "late_after": health.LATE_AFTER,
            "need_look": sum(h.rank < 9 for h in f["rows"]),
        })

    @app.get("/fleet/{trap_id}", response_class=HTMLResponse)
    def fleet_camera(request: Request, trap_id: str, db: Session = Depends(get_session)):
        """The history behind one camera's health words: 30 days of photos received, battery and signal."""
        if viewer(request).public:
            raise HTTPException(403, "This public page is view-only.")
        trap = own_trap(db, request, trap_id, "no such camera")
        if trap.kind == "hub":
            raise HTTPException(404, "no such camera")
        h, rows = fleetchart.days_of(db, trap, utcnow())
        return templates.TemplateResponse(request, "fleet_camera.html", {"h": h, "rows": rows, "charts": fleetchart.charts(rows)})

    @app.post("/traps/{trap_id}/notes")
    def add_note(trap_id: str, request: Request, kind: str = Form(default="note"), text: str = Form(default=""),
                 on: str = Form(default=""), also: list[str] = Form(default=[]), db: Session = Depends(get_session),
                 _: auth.Viewer = need("act")):
        """A note, spray or fix on this trap, and on any other traps of the farm ticked with it."""
        trap = own_trap(db, request, trap_id)
        traps = [trap] + [t for t in (db.get(Trap, i) for i in dict.fromkeys(also) if i != trap_id)
                          if t is not None and t.farm_id == trap.farm_id]
        try:
            services.add_note(db, traps, kind, text, parse_day(on))
        except ValueError as e:
            raise HTTPException(422, str(e)) from e
        return RedirectResponse(f"/traps/{trap_id}#on-trap", status_code=303)

    @app.post("/blocks/{block_id}/lure")
    def block_lure(block_id: int, request: Request, species: str = Form(...), kind: str = Form(...),
                   on: str = Form(default=""), db: Session = Depends(get_session), _: auth.Viewer = need("act")):
        """One new lure in every working trap for this pest in the block."""
        block = own_block(db, request, block_id)
        day = parse_day(on)
        traps = [t for t in block.traps if t.retired_at is None and t.kind != "hub" and t.lure == species]
        if not traps:
            raise HTTPException(422, "No traps for this pest in the block.")
        try:
            for trap in traps:
                services.record_lure(db, trap, species, kind, day)
        except ValueError as e:
            raise HTTPException(422, str(e)) from e
        return RedirectResponse(f"/blocks/{block_id}", status_code=303)

    @app.post("/manage/lure-days")
    async def lure_days(request: Request, db: Session = Depends(get_session), v: auth.Viewer = need("manage")):
        """How long each type of lure lasts on this farm, in days."""
        farm = db.get(Farm, v.farm_id) if v.farm_id else None
        if farm is None:
            raise HTTPException(422, "Pick a farm first.")
        form = await request.form()
        days = {}
        for kind in LURE_TYPES:
            text = str(form.get(f"days_{kind}", "")).strip()
            if text:
                if not text.isdigit() or not 1 <= int(text) <= 365:
                    raise HTTPException(422, "Days must be a whole number from 1 to 365.")
                days[kind] = int(text)
        services.set_lure_days(db, farm, days)
        return RedirectResponse("/manage#lures", status_code=303)

    def block_page(request: Request, db: Session, block: Block, error: str | None = None, status_code: int = 200):
        traps = [t for t in block.traps if t.retired_at is None and t.kind != "hub"]
        cameras = [{"trap": t, "health": services.trap_health(db, t), "lure": services.lure_status(db, t)} for t in traps]
        per_species = Counter(t.lure for t in traps)
        return templates.TemplateResponse(request, "block.html", {
            "block": block, "cameras": cameras, "per_species": [(sp, per_species[sp]) for sp in PESTS if per_species[sp]],
            "advice": services.block_advice(block), "error": error, "lure_kinds": services.LURE_KINDS_FOR,
            "today": services.local_date(utcnow()), "stages": scouting.STAGES,
            "scout": scouting.for_block(db, block, services.local_date(utcnow()).year),
            "scout_reading": scouting.reading, "scout_share": scouting.share, "scout_summary": scouting.summary,
            "sprays": sprays.for_block(db, block), "targets": sprays.TARGETS, "spray_why": sprays.why,
            "spray_until": sprays.until, "sw": sprayweather.for_block(db, block),
        }, status_code=status_code)

    @app.post("/blocks/{block_id}/sprays", response_class=HTMLResponse)
    async def block_spray(block_id: int, request: Request, db: Session = Depends(get_session),
                          v: auth.Viewer = need("act")):
        """A spray on the block, with each trap's reading that week kept as the reason."""
        block = own_block(db, request, block_id)
        form = {k: str(val)[:500] for k, val in (await request.form()).items()}
        try:
            on = parse_day(form.get("on", ""))
            if on > services.local_date(utcnow()):
                raise ValueError("That day hasn't come yet.")
            sprays.add(db, block, form, on, v.user_id)
        except ValueError as e:
            return block_page(request, db, block, str(e), 422)
        return RedirectResponse(f"/blocks/{block_id}#sprays", status_code=303)

    @app.post("/blocks/{block_id}/sprays/{spray_id}/remove")
    def block_spray_remove(block_id: int, spray_id: str, request: Request, db: Session = Depends(get_session),
                           v: auth.Viewer = need("act")):
        """Take off a spray entered by mistake (History keeps that it was)."""
        block = own_block(db, request, block_id)  # first, so another farm's block is a 404 whatever the spray
        sp = db.get(Spray, int(spray_id)) if spray_id.isdigit() else None
        if sp is None or sp.block_id != block.id:
            raise HTTPException(404, "No such spray on this block.")
        sprays.remove(db, sp, block, v.user_id)
        return RedirectResponse(f"/blocks/{block_id}#sprays", status_code=303)

    @app.post("/blocks/{block_id}/scout", response_class=HTMLResponse)
    async def block_scout(block_id: int, request: Request, db: Session = Depends(get_session),
                          v: auth.Viewer = need("act")):
        """A scouting check on the block: a bloom stage, an OFM fruit check or harvest damage."""
        block = own_block(db, request, block_id)
        form = {k: str(val)[:500] for k, val in (await request.form()).items()}
        try:
            on = parse_day(form.get("on", ""))
            if on > services.local_date(utcnow()):
                raise ValueError("That day hasn't come yet.")
            scouting.record(db, block, form.get("kind", ""), on, form, v.user_id)
        except ValueError as e:
            return block_page(request, db, block, str(e), 422)
        return RedirectResponse(f"/blocks/{block_id}#scouting", status_code=303)

    @app.get("/blocks/{block_id}/oblr", response_class=HTMLResponse)
    def block_oblr(block_id: int, request: Request, plan: str = "", db: Session = Depends(get_session),
                   v: auth.Viewer = need("act")):
        """Leafroller sequential sampling, a tree at a time, one-handed on a phone."""
        block = own_block(db, request, block_id)
        today = services.local_date(utcnow())
        # Degree days since the leafroller biofix, from the block's leafroller traps (the furthest along).
        pheno = [p for t in block.traps if t.retired_at is None and t.lure == "OBLR"
                 if (p := services.phenology_status(db, t)) and p.get("dd") is not None]
        dd = max(pheno, key=lambda p: p["dd"]) if pheno else None
        if plan not in oblr.PLANS:  # bloom until the leafroller flight has started, summer after
            plan = "summer" if dd else "bloom"
        return templates.TemplateResponse(request, "oblr.html", {
            "block": block, "plans": oblr.PLANS, "plan": oblr.PLANS[plan], "tables": oblr.tables(), "dd": dd,
            "today": today, "results": oblr.RESULTS,
            "past": scouting.for_block(db, block, today.year)["oblr"], "scout_summary": scouting.summary,
        })

    @app.get("/blocks/{block_id}", response_class=HTMLResponse)
    def block_view(block_id: int, request: Request, db: Session = Depends(get_session)):
        return block_page(request, db, own_block(db, request, block_id))

    @app.post("/blocks")
    def block_add(request: Request, name: str = Form(...), db: Session = Depends(get_session),
                  v: auth.Viewer = need("manage")):
        if v.farm_id is None:
            raise HTTPException(422, "Pick a farm first: a block belongs to one.")
        block = services.block_named(db, v.farm_id, name)
        if block is None:
            raise HTTPException(422, "A block needs a name.")
        return RedirectResponse(f"/blocks/{block.id}", status_code=303)

    @app.post("/blocks/{block_id}", response_class=HTMLResponse)
    def block_edit(block_id: int, request: Request, name: str = Form(default=""), cultivar: str = Form(default=""),
                   acres: str = Form(default=""), disrupted: str = Form(default=""),
                   disruption_product: str = Form(default=""), disrupted_on: str = Form(default=""),
                   db: Session = Depends(get_session), _: auth.Viewer = need("manage")):
        block = own_block(db, request, block_id)
        try:
            area = float(acres) if acres.strip() else None
            if area is not None and not 0 < area < 100_000:
                raise ValueError
        except ValueError:
            return block_page(request, db, block, "Acres must be a number, like 6.5.", 422)
        try:
            since = datetime.strptime(disrupted_on, "%Y-%m-%d").date() if disrupted_on.strip() else None
        except ValueError:
            return block_page(request, db, block, "The date the dispensers went up must be a date.", 422)
        try:
            services.update_block(db, block, name=name, cultivar=" ".join(cultivar.split())[:120], acres=area,
                                  disrupted=bool(disrupted), disruption_product=" ".join(disruption_product.split())[:120],
                                  disrupted_on=since)
        except ValueError as e:
            db.rollback()
            return block_page(request, db, db.get_one(Block, block_id), str(e), 422)
        return RedirectResponse(f"/blocks/{block_id}", status_code=303)

    @app.post("/blocks/{block_id}/shape")
    def block_shape(block_id: int, request: Request, shape: str = Form(default=""), db: Session = Depends(get_session),
                    _: auth.Viewer = need("manage")):
        """The block's outline, drawn on the map (JSON corners), or cleared when empty. Answers JSON."""
        block = own_block(db, request, block_id)
        try:
            ring = mapview.parse_shape(shape)
        except ValueError as e:
            return JSONResponse({"error": str(e)}, status_code=422)
        block.shape = ring
        db.add(Event(farm_id=block.farm_id, kind="block_drawn",
                     payload={"note": f"{block.name}: {mapview.acres(ring):.1f} acres" if ring else f"{block.name}: cleared"}))
        return JSONResponse({"id": block.id, "acres": round(mapview.acres(ring), 1) if ring else None})

    @app.post("/traps/{trap_id}/request-photo")
    def request_photo(trap_id: str, request: Request, db: Session = Depends(get_session),
                      _: auth.Viewer = need("act")):
        trap = own_trap(db, request, trap_id)
        try:
            services.request_photo(trap)
            db.add(Event(trap_id=trap.id, kind="photo_asked", payload={"note": ""}))
        except ValueError as e:
            raise HTTPException(422, str(e)) from e
        return RedirectResponse(f"/traps/{trap_id}", status_code=303)

    @app.post("/tracks/{track_id}/review")
    def review(track_id: int, label: str = Form(...), reviewer: str = Form(default=""), next: str = Form(default="/review"),
               count: int | None = Form(default=None), db: Session = Depends(get_session),
               v: auth.Viewer = need("act")):
        t = db.get(Track, track_id)
        if t is None or not v.sees(db.get_one(Card, t.card_id).trap.farm_id):
            raise HTTPException(404, "no such insect")
        if label == "reject":
            t.review_status = "rejected"
        elif label in SPECIES:
            t.reviewed_label = label
            t.review_status = "confirmed"
            if count is not None:  # touching insects: the reviewer's count replaces the estimate
                t.n_insects = max(1, min(50, count))
        else:
            raise HTTPException(422, f"unknown label {label!r}")
        db.add(Review(track_id=t.id, label=label, reviewer=(v.name if v.user_id else reviewer)[:60]))
        return RedirectResponse(safe_next(next, "/review"), status_code=303)

    @app.get("/crops/{detection_id}.jpg")
    def crop_image(detection_id: int, request: Request, db: Session = Depends(get_session)):
        d = db.get(Detection, detection_id)
        if d is None:
            raise HTTPException(404)
        own_trap(db, request, d.capture.trap_id)
        from .pipeline.classify import crop

        path = settings.media_dir / d.capture.image_path
        if not path.is_file():  # the photo was cleared away: a missing picture, not a server error
            raise HTTPException(404)
        with Image.open(path) as img:
            c = crop(img, d, pad=0.6).convert("RGB")
            c.thumbnail((320, 320))
            buf = io.BytesIO()
            c.save(buf, "JPEG", quality=90)
        return Response(buf.getvalue(), media_type="image/jpeg", headers={"Cache-Control": "max-age=86400"})

    # ---------------------------------------------------------------- dashboard pages

    @app.get("/", response_class=HTMLResponse)
    def overview(request: Request, q: str = "", sort: str = "", only: str = "", db: Session = Depends(get_session)):
        rows: list[dict[str, Any]] = []
        v = viewer(request)
        traps = services.camera_traps(db, v.farms)
        stars = services.starred(db, v.user_id)
        now = utcnow()
        for t in traps:
            card = services.open_card(db, t.id)
            rows.append({
                "trap": t, "health": services.trap_health(db, t), "week": services.week_counts(db, t.id),
                "pending": len(services.pending_reviews(db, t.id)), "card": card,
                "liner_days": (now - card.installed_at).total_seconds() / 86400 if card else 0,
                "pheno": services.phenology_status(db, t), "lure": services.lure_status(db, t),
                "fullness": services.liner_fullness(db, card), "starred": t.id in stars,
            })
        rows.sort(key=lambda r: not r["starred"])  # stable: starred first, then as before
        max_days = get_settings().liner_max_days
        for r in rows:
            r["silent"] = r["health"]["state"] in ("offline", "never")
            r["level"] = (thresholds.Level("") if r["silent"]
                          else thresholds.rule(db, r["trap"]).level(r["week"].get(r["trap"].lure, 0)))
            r["over"] = r["level"].state in ("act", "disrupted")
            r["upkeep"] = (r["lure"]["state"] in ("overdue", "soon") or r["liner_days"] > max_days
                           or bool(r["fullness"] and r["fullness"]["full"]))
        chips = {"review": sum(bool(r["pending"]) for r in rows), "upkeep": sum(r["upkeep"] for r in rows),
                 "silent": sum(r["silent"] for r in rows), "over": sum(r["over"] for r in rows)}
        by_pest = []
        for sp in PESTS:
            mine = [r for r in rows if r["trap"].lure == sp]
            if mine:
                by_pest.append({"pest": sp, "n": len(mine), "silent": sum(r["silent"] for r in mine),
                                **{k: sum(r["level"].state in states for r in mine) for k, states in
                                   (("ok", ("ok",)), ("watch", ("watch",)), ("act", ("act", "disrupted")))},
                                "none": sp in thresholds.NO_THRESHOLD})
        shown = trap_finder(rows, q, sort, only)
        heard_24h = sum(1 for r in rows if r["health"]["last"] and r["health"]["last"].received_at >= now - timedelta(days=1))
        events_q = services.on_farms(select(Event), v.farms, Event.farm_id)
        if v.public:  # the internet sees what happened to the traps, not who did it or who was invited
            events_q = events_q.where(Event.trap_id.is_not(None), Event.kind.not_like("note_%"))
        events = list(db.scalars(events_q.order_by(Event.at.desc()).limit(12)))
        hubs = [{"trap": h, "health": services.hub_health(h),
                 "cameras": sum(t.hub_id == h.id for t in traps)} for h in services.hubs(db, v.farms)]
        over = season_over(rows, now)
        ws = catches.window_starts(services.local_date(now))
        doubt = health.count_doubts(db, traps, {k: (ws[k], services.local_date(now)) for k, _ in catches.WINDOWS}, now)
        return templates.TemplateResponse(request, "overview.html", {
            "rows": rows, "doubt": doubt, "hubs": hubs, "events": events, "names": {} if v.public else who_names(db, events), "headline": orchard_headline(rows, hubs, over), "season_over": over, "orchard": services.orchard_summary(db, traps, v.farms),
            "today": services.local_date(now), "liner_max_days": max_days, "stars": stars,
            "counts": catches.count_table(db, [r["trap"] for r in rows], services.local_date(now)), "windows": catches.WINDOWS,
            "fixed_by": {} if v.public else fixed_by(db, [r["trap"].id for r in rows], now),
            "window_starts": catches.window_starts(services.local_date(now)), "now": now, "heard_24h": heard_24h,
            "shown": shown, "chips": chips, "q": q, "sort": sort if sort in TRAP_SORTS else "", "only": only if only in chips else "",
            "sorts": TRAP_SORTS, "by_pest": by_pest, "levels": {r["trap"].id: r["level"] for r in rows},
        })

    def threshold_card(db: Session, trap: Trap) -> dict:
        """The trap page's threshold card: the figures in use, how this week reads, and the spray windows a
        codling moth week over threshold adds (Modified PETE)."""
        rl = thresholds.rule(db, trap)
        today = services.local_date(utcnow())
        week = catches.trap_weeks(db, trap, trap.lure, catches.season_weeks(today))
        this_week = week.counts[catches.week_ending(today)]
        t = thresholds.for_block(trap.block, trap.lure)
        pete = []
        if trap.lure == "CM" and t and not rl.masked:
            days, _ = services.weather_days(db, trap.id)
            pete = thresholds.pete_windows(week.counts, t["act"], days, today)
        later = rl.later_from is not None
        in_use = ((t["watch_later"], t["act_later"]) if later and "act_later" in t else (t["watch"], t["act"])) if t else (None, None)
        return {"th": {"fig": t, "watch": in_use[0], "act": in_use[1], "rule": rl,
                       "now": rl.level(this_week, catches.week_ending(today)),
                       "this_week": this_week, "pete": pete, "pete_dd": thresholds.PETE_DD,
                       "none": thresholds.NO_THRESHOLD.get(trap.lure), "ofm": thresholds.OFM_TIMING,
                       "small": thresholds.SMALL_TRAP_NOTE}}

    @app.get("/thresholds", response_class=HTMLResponse)
    def thresholds_view(request: Request, db: Session = Depends(get_session)):
        """Every block's thresholds on one page (not buried in set-up), with Cornell's figures beside them."""
        return thresholds_page(request, db)

    def thresholds_page(request: Request, db: Session, error: str = ""):
        v = not_public(request)
        blocks = services.blocks(db, v.farms)
        loose = [t for t in services.camera_traps(db, v.farms) if t.block is None]
        return templates.TemplateResponse(request, "thresholds.html", {
            "blocks": [{"block": b, "fig": {p: thresholds.for_block(b, p) for p in thresholds.FIELDS},
                        "history": thresholds.history(db, b)[:3]} for b in blocks],
            "defaults": thresholds.DEFAULTS, "fields": thresholds.FIELDS, "labels": thresholds.LABELS,
            "loose": loose, "notes": thresholds, "error": error,
        }, status_code=422 if error else 200)

    @app.post("/thresholds/{block_id}", response_class=HTMLResponse)
    async def thresholds_set(block_id: int, request: Request, db: Session = Depends(get_session),
                             _: auth.Viewer = need("manage")):
        block = own_block(db, request, block_id)
        form = await request.form()
        values: dict[str, dict[str, float]] = {}
        try:
            for pest, fields in thresholds.FIELDS.items():
                values[pest] = {f: float(str(form.get(f"{pest}_{f}", "")).strip() or thresholds.DEFAULTS[pest][f])
                                for f in fields}
            thresholds.set_for_block(db, block, values)
        except ValueError as e:
            msg = str(e) if "watch" in str(e) or "number" in str(e) else "A threshold is a number of moths."
            db.rollback()
            return thresholds_page(request, db, error=f"{block.name}: {msg}")
        return RedirectResponse(f"/thresholds#block-{block_id}", status_code=303)

    @app.get("/alerts", response_class=HTMLResponse)
    def alerts_page(request: Request, db: Session = Depends(get_session)):
        """What happened that someone should know about, newest first, each kind on a day grouped together.
        Each person marks them seen for themselves."""
        v = not_public(request)
        rows = alerts.listed(db, v.farms, v.user_id)
        return templates.TemplateResponse(request, "alerts.html", {
            "groups": alerts.groups(rows), "unseen": sum(not r["seen"] for r in rows), "kinds": alerts.KINDS,
            "days": alerts.SHOWN_DAYS, "can_mark": bool(v.user_id), "today": services.local_date(utcnow())})

    @app.post("/alerts/seen")
    async def alerts_seen(request: Request, db: Session = Depends(get_session)):
        """Mark alerts seen: the ids sent, or every one on the page with all=1."""
        v = not_public(request)
        if not v.user_id:
            raise HTTPException(403, "Log in to mark alerts seen.")
        form = await request.form()
        if form.get("all"):
            ids = [r["alert"].id for r in alerts.listed(db, v.farms, v.user_id) if not r["seen"]]
        else:
            try:
                ids = [int(str(x)) for x in form.getlist("id")]
            except ValueError:
                raise HTTPException(422, "alert ids are numbers") from None
        alerts.mark_seen(db, v.user_id, ids, v.farms)
        return RedirectResponse("/alerts", status_code=303)

    @app.get("/biofix", response_class=HTMLResponse)
    def biofix_view(request: Request, changed: int | None = None, db: Session = Depends(get_session)):
        """Every block's biofix for each pest on one page, so a block without one stands out."""
        done = "" if changed is None else f"{changed} trap{'s' if changed != 1 else ''} changed."
        return biofix_page(request, db, done=done)

    def biofix_page(request: Request, db: Session, error: str = "", done: str = ""):
        v = not_public(request)
        return templates.TemplateResponse(request, "biofix.html", {**biofix.table(db, v.farms), "error": error,
                                                                   "done": done},
                                          status_code=422 if error else 200)

    @app.post("/biofix", response_class=HTMLResponse)
    async def biofix_set(request: Request, db: Session = Depends(get_session), _: auth.Viewer = need("manage")):
        """Set (or clear) the biofix of the ticked block-and-pest cells at once."""
        v = viewer(request)
        form = await request.form()
        picked = {str(k) for k in form.getlist("cell")}
        cells = [c for r in biofix.table(db, v.farms)["rows"] for c in r["cells"] if c.key in picked and c.traps]
        if not cells:
            return biofix_page(request, db, error="Tick at least one block and pest that has a trap.")
        when = None
        if form.get("action") != "clear":
            raw = str(form.get("date", "")).strip()
            try:
                when = date.fromisoformat(raw)
            except ValueError:
                return biofix_page(request, db, error="Pick a date for the biofix.")
            today = services.local_date(utcnow())
            if when > today or when.year != today.year:
                return biofix_page(request, db, error="A biofix is a day of this season, up to today.")
        return RedirectResponse(f"/biofix?changed={biofix.apply(db, cells, when)}", status_code=303)

    def timing_chart(db: Session, trap: Trap, period: str, mode: str, start: str, end: str) -> dict:
        """The trap page's timing chart and its controls, from the query string."""
        today = services.local_date(utcnow())
        period = period if period in chart.PERIODS else "30"
        try:
            chosen = (date.fromisoformat(start), date.fromisoformat(end)) if start and end else (None, None)
        except ValueError:
            chosen = (None, None)
        a, b = chart.period_dates(period, today, *chosen)
        if period == "season" and not chosen[0]:  # start at the trap's first photo of the season, not Jan 1
            seen = catches.watched_days(db, trap.id, a, b)
            a = min(seen) if seen else a
        c = chart.build(db, trap, a, b, mode)
        return {"tc": c, "tc_narrow": chart.geometry(c, 360), "tc_wide": chart.geometry(c, 860),
                "tc_period": "dates" if chosen[0] else period, "tc_periods": chart.PERIODS, "tc_modes": chart.MODES}

    @app.get("/traps/{trap_id}/degree-days.csv")
    def trap_degree_days(trap_id: str, request: Request, db: Session = Depends(get_session)):
        """The trap's degree-day table for the season so far and the forecast days, as CSV."""
        not_public(request)
        trap = own_trap(db, request, trap_id)
        today = services.local_date(utcnow())
        t = degree_days.table(db, trap, date(today.year, 1, 1), today + timedelta(days=degree_days.AFTER))
        if not t["rows"]:
            raise HTTPException(404, "No degree-day model for this trap's lure.")
        head = ["date", "high F", "low F", f"DD{t['model'].base_f:.0f} that day", "DD since Jan 1", "DD since biofix",
                "forecast"]
        rows = [[r.day.isoformat(), "" if r.high is None else round(r.high, 1), "" if r.low is None else round(r.low, 1),
                 "" if r.dd is None else r.dd, "" if r.since_jan1 is None else r.since_jan1,
                 "" if r.since_biofix is None else r.since_biofix, "yes" if r.forecast else ""] for r in t["rows"]]
        return Response(exports.as_csv(head, rows), media_type="text/csv; charset=utf-8", headers={
            "Content-Disposition": f'attachment; filename="apple-pi-{trap_id}-degree-days-{today.year}.csv"'})

    @app.get("/traps/{trap_id}/chart.svg")
    def trap_chart_svg(trap_id: str, request: Request, period: str = "30", mode: str = "daily", start: str = "",
                       end: str = "", db: Session = Depends(get_session)):
        """The timing chart as a picture to download."""
        trap = own_trap(db, request, trap_id)
        if trap.kind == "hub":
            raise HTTPException(404, "A hub has no catches.")
        tc = timing_chart(db, trap, period, mode, start, end)
        svg = templates.get_template("_chart.html").module.timing_svg(tc["tc"], tc["tc_wide"], trap_id, standalone=True)  # type: ignore[attr-defined]
        name = f"apple-pi-{trap_id}-{tc['tc'].start.isoformat()}-to-{tc['tc'].end.isoformat()}.svg"
        return Response('<?xml version="1.0" encoding="UTF-8"?>\n' + str(svg), media_type="image/svg+xml",
                        headers={"Content-Disposition": f'attachment; filename="{name}"'})

    @app.get("/traps/{trap_id}", response_class=HTMLResponse)
    def trap_page(trap_id: str, request: Request, period: str = "30", mode: str = "daily", start: str = "",
                  end: str = "", try_on: str = "", try_days: str = "", db: Session = Depends(get_session)):
        trap = own_trap(db, request, trap_id)
        if trap.kind == "hub":  # no photos or liner: its status and its cameras
            cameras = [{"trap": t, "health": services.trap_health(db, t)}
                       for t in services.camera_traps(db, viewer(request).farms) if t.hub_id == trap_id]
            return templates.TemplateResponse(request, "hub.html", {
                "trap": trap, "health": services.hub_health(trap), "cameras": cameras,
            })
        caps = list(db.scalars(select(Capture).where(Capture.trap_id == trap_id).order_by(Capture.captured_at.desc()).limit(40)))
        daily = services.daily_counts(db, trap_id, 30)
        peak = max([sum(r["counts"].values()) for r in daily] + [1])
        latest = caps[0] if caps else None
        boxes = photos.photo_boxes(db, latest) if latest else []
        v = viewer(request)
        events_q = select(Event).where(Event.trap_id == trap_id)
        if v.public:
            events_q = events_q.where(Event.kind.not_like("note_%"))  # the farm's own notes stay with the farm
        events = list(db.scalars(events_q.order_by(Event.at.desc()).limit(15)))
        return templates.TemplateResponse(request, "trap.html", {
            "trap": trap, "caps": caps, "latest": latest, "boxes": boxes, "species": photos.species_counts(boxes), "daily": daily, "peak": peak,
            "health": services.trap_health(db, trap), "card": services.open_card(db, trap_id),
            "pheno": services.phenology_status(db, trap), "pending": len(services.pending_reviews(db, trap_id)),
            "checks": services.spot_checks(db, trap_id), "today": services.local_date(utcnow()),
            "blocks": services.blocks(db, frozenset({trap.farm_id}) if trap.farm_id else None),
            "lure": services.lure_status(db, trap), "lure_kinds": services.LURE_KINDS_FOR,
            "lures": list(db.scalars(select(Lure).where(Lure.trap_id == trap_id).order_by(Lure.put_in_on.desc()).limit(8))),
            "fullness": services.liner_fullness(db, services.open_card(db, trap_id)), "now": utcnow(),
            "starred": trap_id in services.starred(db, v.user_id),
            "counts": catches.trap_counts(db, trap), "windows": catches.WINDOWS,
            **threshold_card(db, trap), **timing_chart(db, trap, period, mode, start, end),
            "ddt": degree_days.table(db, trap), "ahead": degree_days.ahead_behind(db, trap),
            "arrived": arrivals.summary(db, trap, services.local_date(utcnow()).year),
            "coming": degree_days.coming_events(db, trap), "no_curves": degree_days.NO_CURVES,
            "on_liner": catches.liner_catch(db, trap, card.id if (card := services.open_card(db, trap_id)) else None),
            "events": events, "names": {} if v.public else who_names(db, events), "note_kinds": services.NOTE_KINDS,
            "farm_traps": [t for t in services.camera_traps(db, frozenset({trap.farm_id}) if trap.farm_id else None)
                           if t.id != trap_id],
            **({"covers": [], "trial": {}} if v.public else spray_cover(db, trap, try_on, try_days)),
        })

    def spray_cover(db: Session, trap: Trap, try_on: str, try_days: str) -> dict:
        """This season's sprays for the trap's pest laid over its stages, and a spray only being thought about."""
        today = services.local_date(utcnow())
        mine = [sp for sp in sprays.for_trap(db, trap) if sp.on.year == today.year]
        trial: dict[str, Any] = {"on": today, "days": 14, "text": ""}
        try:
            if try_on:
                trial["on"] = date.fromisoformat(try_on)
            if try_days:
                trial["days"] = min(max(int(try_days), 1), sprays.MAX_LASTS)
        except ValueError:
            trial["text"] = "Give a date and a number of days."
        if not (mine or try_on):
            return {"covers": [], "trial": trial}
        stages = chart.season_stages(db, trap, today)
        covers = []
        for sp in mine:
            last = sprays.until(sp) or sp.on
            covers.append((sp, chart.coverage_text(chart.coverage(stages, sp.on, last), sp.on, last, stages)))
        if try_on and not trial["text"]:
            last = trial["on"] + timedelta(days=trial["days"] - 1)
            trial["text"] = chart.coverage_text(chart.coverage(stages, trial["on"], last), trial["on"], last, stages)
        return {"covers": covers, "trial": trial}

    @app.get("/traps/{trap_id}/liners", response_class=HTMLResponse)
    def trap_liners(trap_id: str, request: Request, db: Session = Depends(get_session)):
        """Every liner the trap has had: dates, catch and last photo."""
        trap = own_trap(db, request, trap_id)
        return templates.TemplateResponse(request, "liners.html", {"trap": trap, "liners": liners.history(db, trap)})

    @app.get("/traps/{trap_id}/liners/{card_id}", response_class=HTMLResponse)
    def trap_liner(trap_id: str, card_id: str, request: Request, db: Session = Depends(get_session)):
        """One liner filling up, a day at a time."""
        trap = own_trap(db, request, trap_id)  # first, so another farm's trap is a 404 whatever the liner
        every = liners.history(db, trap)
        liner = next((x for x in every if str(x.card.id) == card_id), None)
        if liner is None:
            raise HTTPException(404, "No such liner on this trap.")
        frames = liners.frames(db, trap, liner.card)
        lapse = [{"id": f.capture.id, "src": f"/media/{f.capture.image_path}", "day": f.day.strftime("%a %b %-d"),
                  "pest": f.pest, "all_moths": f.all_moths} for f in frames]
        return templates.TemplateResponse(request, "liner.html", {
            "trap": trap, "liner": liner, "frames": frames, "lapse": lapse, "of": len(every)})

    @app.get("/traps/{trap_id}/photos", response_class=HTMLResponse)
    def trap_photos(trap_id: str, request: Request, page: int = 1, db: Session = Depends(get_session),
                    from_: str = Query(default="", alias="from"), to: str = "", show: str = "", group: str = ""):
        """Every photo from the trap, newest first, with its count. `from` and `to` (local days) narrow it, as a
        chart bar does; `show` keeps the ones with a problem, waiting for review or left out of the counts;
        `group` heads them by week, month or liner."""
        trap = own_trap(db, request, trap_id)
        per_page = 48
        where = [Capture.trap_id == trap_id]
        try:
            days = (date.fromisoformat(from_), date.fromisoformat(to or from_)) if from_ else None
        except ValueError:
            days = None
        if days:  # a little wider in UTC, then exact on the local day
            where += [Capture.captured_at >= datetime.combine(days[0] - timedelta(days=1), datetime.min.time()),
                      Capture.captured_at < datetime.combine(days[1] + timedelta(days=2), datetime.min.time())]
        q = select(Capture).where(*where).order_by(Capture.captured_at.desc())
        everything = list(db.scalars(q))
        if days:
            everything = [c for c in everything if days[0] <= services.local_date(c.captured_at) <= days[1]]
        waiting = photos.waiting(db, trap_id, everything)
        kinds = {
            "problems": [c for c in everything if c.fixed_at is None and c.ignored_at is None and photos.problem(c)],
            "waiting": [c for c in everything if c.id in waiting],
            "ignored": [c for c in everything if c.ignored_at is not None],
        }
        every = kinds.get(show, everything)
        show = show if show in kinds else ""
        total = len(every)
        pages = max(1, -(-total // per_page))
        page = min(max(1, page), pages)
        caps = every[(page - 1) * per_page:page * per_page]
        group = group if group in ("week", "month", "liner") else ""
        counts = photos.thumb_counts(db, trap, caps)
        groups: list[dict[str, Any]] = []
        for c in caps:
            d = services.local_date(c.captured_at)
            title = (f"Week ending {catches.week_ending(d).strftime('%b %-d')}" if group == "week" else
                     d.strftime("%B %Y") if group == "month" else f"Liner {c.card_id}" if group == "liner" else "")
            if not groups or groups[-1]["title"] != title:
                groups.append({"title": title, "caps": [], "new": 0})
            groups[-1]["caps"].append(c)
            groups[-1]["new"] += counts[c.id][0] if c.ignored_at is None else 0
        cards = {c.id: c for c in trap.cards}
        return templates.TemplateResponse(request, "photos.html", {
            "trap": trap, "caps": caps, "page": page, "pages": pages, "total": total, "days": days, "show": show,
            "group": group, "groups": groups, "counts": counts, "waiting": waiting,
            "n_all": len(everything), "n_kinds": {k: len(v) for k, v in kinds.items()}, "cards": cards,
            "problems": {c.id: photos.problem(c) for c in caps},
        })

    def manage_page(request: Request, db: Session, new_key: dict | None = None, error: str | None = None,
                    status_code: int = 200):
        traps = services.all_traps(db, viewer(request).farms)
        return templates.TemplateResponse(request, "manage.html", {
            "traps": traps, "hubs": [t for t in traps if t.kind in services.HUB_KINDS and t.retired_at is None],
            "health": {t.id: services.trap_health(db, t) for t in traps}, "suggest_id": services.next_trap_id(db),
            "kinds": services.TRAP_KINDS, "new_key": new_key, "error": error,
            "server_url": str(request.base_url).rstrip("/"), "waiting": fleet.waiting_cameras(db, viewer(request).farms),
            "firmware": list(db.scalars(select(Firmware).order_by(Firmware.uploaded_at.desc()))),
            "esp32s": [t for t in traps if t.kind == "esp32" and t.retired_at is None],
            "blocks": services.blocks(db, viewer(request).farms),
            "farm": db.get(Farm, viewer(request).farm_id) if viewer(request).farm_id else None,
        }, status_code=status_code)

    # ---------------------------------------------------------------- set-up walkthrough (stage 16)
    # Add a hub, then a camera, one step per screen; each step waits until the device has reported in.

    def setup_page(request: Request, db: Session, step: str, trap: Trap | None = None, error: str = "",
                   status_code: int = 200):
        farms = viewer(request).farms
        hubs = [t for t in services.all_traps(db, farms) if t.kind in services.HUB_KINDS and t.retired_at is None]
        return templates.TemplateResponse(request, "setup.html", {
            "step": step, "trap": trap, "error": error, "hubs": hubs,
            "hub_health": {h.id: services.trap_health(db, h) for h in hubs},
            "blocks": services.blocks(db, farms), "code_alphabet": fleet.HUB_CODE_ALPHABET,
        }, status_code=status_code)

    @app.get("/setup", response_class=HTMLResponse)
    def setup(request: Request, step: str = "", db: Session = Depends(get_session), _: auth.Viewer = need("manage")):
        """Start with a hub when the farm has none, else with a camera."""
        if step not in ("hub", "camera"):
            hubs = [t for t in services.all_traps(db, viewer(request).farms) if t.kind == "hub" and t.retired_at is None]
            step = "camera" if hubs else "hub"
        return setup_page(request, db, step)

    @app.post("/setup/hub", response_class=HTMLResponse)
    def setup_hub(request: Request, code: str = Form(""), name: str = Form(""), db: Session = Depends(get_session),
                  v: auth.Viewer = need("manage")):
        try:
            trap = fleet.add_hub_with_code(db, code, services.next_trap_id(db), name.strip()[:120], farm_id=v.farm_id)
        except ValueError as e:
            return setup_page(request, db, "hub", error=str(e).capitalize() + ".", status_code=422)
        return RedirectResponse(f"/setup/wait/{trap.id}", status_code=303)

    @app.post("/setup/camera", response_class=HTMLResponse)
    def setup_camera(request: Request, code: str = Form(""), secret: str = Form(""), name: str = Form(""),
                     block: str = Form(""), lure: str = Form("CM"), db: Session = Depends(get_session),
                     v: auth.Viewer = need("manage")):
        try:
            trap = fleet.add_waiting_camera(db, code, secret, services.next_trap_id(db), name.strip()[:120],
                                            block.strip()[:120], lure, farms=v.farms)
        except ValueError as e:
            return setup_page(request, db, "camera", error=str(e).capitalize() + ".", status_code=422)
        return RedirectResponse(f"/setup/place/{trap.id}", status_code=303)

    @app.get("/setup/place/{trap_id}", response_class=HTMLResponse)
    def setup_place(trap_id: str, request: Request, db: Session = Depends(get_session), _: auth.Viewer = need("manage")):
        return setup_page(request, db, "place", own_trap(db, request, trap_id))

    @app.get("/setup/wait/{trap_id}", response_class=HTMLResponse)
    def setup_wait(trap_id: str, request: Request, db: Session = Depends(get_session), _: auth.Viewer = need("manage")):
        return setup_page(request, db, "wait", own_trap(db, request, trap_id))

    @app.get("/setup/status/{trap_id}")
    def setup_status(trap_id: str, request: Request, db: Session = Depends(get_session), _: auth.Viewer = need("manage")):
        """Has it reported in: a hub asking for its camera list, a camera's first photo."""
        trap = own_trap(db, request, trap_id)
        h = services.trap_health(db, trap)
        if trap.kind == "hub":
            seen = h.get("seen_at")
            return {"done": h["state"] == "online", "text": f"Heard from {_ago(seen)}" if seen else "Not heard from yet"}
        last = h.get("last")
        return {"done": last is not None, "text": f"First photo {_ago(last.received_at)}" if last else "No photo yet",
                "url": f"/captures/{last.id}" if last else None}

    @app.get("/setup/waiting")
    def setup_waiting(request: Request, db: Session = Depends(get_session), _: auth.Viewer = need("manage")):
        """Cameras switched on near this farm's hubs and asking to be added."""
        return [{"code": w.code, "hub": w.hub_id, "rssi": w.rssi, "seen": _ago(w.first_seen_at)}
                for w in fleet.waiting_cameras(db, viewer(request).farms)]

    @app.get("/manage", response_class=HTMLResponse)
    def manage(request: Request, db: Session = Depends(get_session), _: auth.Viewer = need("manage")):
        return manage_page(request, db)

    @app.post("/manage/traps", response_class=HTMLResponse)
    def manage_add(request: Request, trap_id: str = Form(...), name: str = Form(default=""), block: str = Form(default=""),
                   lure: str = Form(default="CM"), kind: str = Form(default="esp32"), hub_id: str = Form(default=""),
                   lat: str = Form(default=""), lon: str = Form(default=""), pair_code: str = Form(default=""),
                   db: Session = Depends(get_session), v: auth.Viewer = need("manage")):
        try:
            # An ESP32 camera goes by its hub's location (see weather.location), so only Pis are asked for one.
            la, lo = weather.parse_location(lat, lon) if kind != "esp32" else (None, None)
            if kind == "hub" and pair_code.strip():  # the hub fetches its key itself with the code on its sticker
                trap = fleet.add_hub_with_code(db, pair_code, trap_id.strip(), name.strip()[:120], block.strip()[:120], la, lo,
                                               farm_id=v.farm_id)
                return manage_page(request, db, new_key={"trap": trap, "key": None, "why": "paired"})
            key = services.create_trap(db, trap_id.strip(), name.strip()[:120], block.strip()[:120], lure, kind,
                                       hub_id or None, la, lo, farm_id=v.farm_id)
        except ValueError as e:
            return manage_page(request, db, error=str(e), status_code=422)
        return manage_page(request, db, new_key={"trap": db.get(Trap, trap_id.strip()), "key": key, "why": "added"})

    @app.post("/manage/waiting/{code}", response_class=HTMLResponse)
    def manage_add_waiting(code: str, request: Request, trap_id: str = Form(...), secret: str = Form(default=""),
                           name: str = Form(default=""), block: str = Form(default=""), lure: str = Form(default="CM"),
                           db: Session = Depends(get_session), v: auth.Viewer = need("manage")):
        """Add a camera that powered on near a hub and is waiting, with the secret on its sticker: its key goes to
        the camera through the hub, sealed with that secret."""
        try:
            trap = fleet.add_waiting_camera(db, code, secret, trap_id.strip(), name.strip()[:120], block.strip()[:120],
                                            lure, farms=v.farms)
        except ValueError as e:
            return manage_page(request, db, error=str(e), status_code=422)
        return manage_page(request, db, new_key={"trap": trap, "key": None, "why": "paired"})

    @app.post("/manage/waiting/{code}/swap", response_class=HTMLResponse)
    def manage_swap_waiting(code: str, request: Request, trap_id: str = Form(...), secret: str = Form(default=""),
                            db: Session = Depends(get_session), v: auth.Viewer = need("manage")):
        """A waiting camera takes the place of a trap's camera (dead, or its key stopped with its hub), with the
        secret on its sticker; the trap keeps its name, catches and biofix."""
        trap = own_trap(db, request, trap_id)
        try:
            fleet.swap_waiting_camera(db, code, secret, trap, farms=v.farms)
        except ValueError as e:
            return manage_page(request, db, error=str(e), status_code=422)
        return manage_page(request, db, new_key={"trap": trap, "key": None, "why": "paired"})

    @app.post("/manage/firmware", response_class=HTMLResponse)
    def manage_firmware_upload(request: Request, file: UploadFile = File(...), note: str = Form(default=""),
                               db: Session = Depends(get_session), _: auth.Viewer = need("fleet")):
        try:
            fleet.add_firmware(db, file.file.read(fleet.MAX_FIRMWARE + 1), note.strip())
        except ValueError as e:
            return manage_page(request, db, error=str(e), status_code=422)
        return RedirectResponse("/manage#firmware", status_code=303)

    @app.post("/manage/firmware/target", response_class=HTMLResponse)
    def manage_firmware_target(request: Request, version: str = Form(default=""), trap_id: str = Form(default="all"),
                               db: Session = Depends(get_session), v: auth.Viewer = need("manage")):
        """Send a firmware version to one of the farm's ESP32 cameras or all of them (empty version: stop
        sending one)."""
        ids = [t.id for t in services.active_traps(db, v.farms) if t.kind == "esp32"] \
            if trap_id == "all" else [own_trap(db, request, trap_id).id]
        try:
            fleet.set_firmware_target(db, version or None, ids)
        except ValueError as e:
            return manage_page(request, db, error=str(e), status_code=422)
        return RedirectResponse("/manage#firmware", status_code=303)

    @app.post("/manage/traps/{trap_id}/{action}", response_class=HTMLResponse)
    def manage_action(trap_id: str, action: str, request: Request, db: Session = Depends(get_session),
                      _: auth.Viewer = need("manage")):
        trap = own_trap(db, request, trap_id)
        if action == "remove":
            services.retire_trap(db, trap)
        elif action == "restore":
            services.restore_trap(db, trap)
        elif action == "new-key":
            key = services.new_api_key()
            trap.api_key_hash = services.hash_key(key)
            fleet.hub_key_used(db, trap)  # a hub's pairing claim would still hand out the old key
            db.add(Event(trap_id=trap.id, kind="key_replaced", payload={"note": "the old one stops working"}))
            return manage_page(request, db, new_key={"trap": trap, "key": key, "why": "new key"})
        else:
            raise HTTPException(404, "unknown action")
        return RedirectResponse("/manage", status_code=303)

    @app.get("/captures/{capture_id}", response_class=HTMLResponse)
    def capture_page(capture_id: int, request: Request, db: Session = Depends(get_session)):
        cap = db.get(Capture, capture_id)
        if cap is None:
            raise HTTPException(404, "no such photo")
        own_trap(db, request, cap.trap_id, "no such photo")
        tracks = {d.track_id: db.get(Track, d.track_id) for d in cap.detections if d.track_id}
        trap = db.get_one(Trap, cap.trap_id)
        boxes = photos.photo_boxes(db, cap)
        cc = photos.caption(db, cap, trap, boxes)
        fixes = [] if viewer(request).public else corrections.photo_fixes(db, cap)
        by = {f.action: f for f in fixes}
        return templates.TemplateResponse(request, "capture.html", {
            "problem": photos.problem(cap), "waiting": photos.waiting(db, cap.trap_id, [cap]).get(cap.id, 0),
            "checked": by.get("checked"), "ignored": by.get("ignore"), "count_fixed": by.get("count"),
            "fixes": fixes, "names": who_names(db, fixes), "CORRECTION_LABELS": CORRECTION_LABELS,
            "cap": cap, "tracks": tracks, "trap": trap, "boxes": boxes, "cc": cc,
            "before_boxes": photos.photo_boxes(db, cc["prev"]) if cc["prev"] else [], "located": weather.location(db, trap) is not None,
            "wx_pending": cap.captured_at >= utcnow() - weather.LOOK_BACK,
            "hub": db.get(Trap, trap.hub_id) if trap.hub_id else None,
        })

    @app.post("/captures/{capture_id}/boxes")
    def fix_boxes(capture_id: int, request: Request, edits: str = Form(default=""), db: Session = Depends(get_session),
                  v: auth.Viewer = need("act")):
        """The box editor's changes to a photo, as a JSON list (corrections.apply_edits)."""
        cap = db.get(Capture, capture_id)
        if cap is None:
            raise HTTPException(404, "no such photo")
        own_trap(db, request, cap.trap_id, "no such photo")
        try:
            changes = json.loads(edits)
            if not isinstance(changes, list):
                raise ValueError("The changes are a list.")
            n = corrections.apply_edits(db, cap, changes, reviewer=v.name[:60] if v.user_id else "")
        except (ValueError, json.JSONDecodeError) as e:
            db.rollback()
            raise HTTPException(422, str(e)) from e
        return {"saved": n}

    def photo_to_fix(db: Session, request: Request, capture_id: int) -> Capture:
        cap = db.get(Capture, capture_id)
        if cap is None:
            raise HTTPException(404, "no such photo")
        own_trap(db, request, cap.trap_id, "no such photo")
        return cap

    @app.post("/captures/{capture_id}/count")
    def fix_count(capture_id: int, request: Request, CM: str = Form(default=""), OFM: str = Form(default=""),
                  OBLR: str = Form(default=""), clear: str = Form(default=""), db: Session = Depends(get_session),
                  _: auth.Viewer = need("act")):
        """The quick fix: the number of each pest new in this photo, typed in. Blank (or Clear) leaves it to the boxes."""
        cap = photo_to_fix(db, request, capture_id)
        from_boxes = {s["label"]: s["new"] for s in photos.species_counts(photos.photo_boxes(db, cap))}
        try:
            typed = {sp: None if clear or not v.strip() else int(v) for sp, v in (("CM", CM), ("OFM", OFM), ("OBLR", OBLR))}
            corrections.set_count(db, cap, typed, from_boxes)
        except ValueError as e:
            raise HTTPException(422, str(e) if "invalid literal" not in str(e) else "A count is a whole number.") from e
        return RedirectResponse(f"/captures/{capture_id}#fix", status_code=303)

    @app.post("/captures/{capture_id}/{action}")
    def fix_photo(capture_id: int, action: str, request: Request, next: str = Form(default=""),
                  db: Session = Depends(get_session), v: auth.Viewer = need("act")):
        """ignore / unignore: leave the photo out of every count, or bring it back; fixed: its problem was dealt
        with; checked: every box on it looks right."""
        cap = photo_to_fix(db, request, capture_id)
        if action in ("ignore", "unignore"):
            corrections.set_ignored(db, cap, action == "ignore")
        elif action == "fixed":
            corrections.mark_fixed(db, cap)
        elif action == "checked":
            try:
                corrections.check_all(db, cap, reviewer=v.name[:60] if v.user_id else "")
            except ValueError as e:
                raise HTTPException(422, str(e)) from e
        else:
            raise HTTPException(404, "no such change")
        return RedirectResponse(safe_next(next, f"/captures/{capture_id}#fix"), status_code=303)

    @app.get("/history", response_class=HTMLResponse)
    def history(request: Request, who: str = "", db: Session = Depends(get_session)):
        """Every change on the farm, newest first, with who made it: what the dashboard and the server did
        (events) and every insect a person labelled (reviews). `who`: a person's id, or "server"."""
        v = viewer(request)
        if v.public:
            raise HTTPException(403, "This public page is view-only.")
        limit = 300
        ev_q = services.on_farms(select(Event), v.farms, Event.farm_id)
        rv_q = services.on_farms(
            select(Review, Card.trap_id).join(Track, Review.track_id == Track.id).join(Card, Track.card_id == Card.id)
            .join(Trap, Card.trap_id == Trap.id), v.farms)
        if who == "server":
            ev_q, rv_q = ev_q.where(Event.user_id.is_(None)), rv_q.where(Review.user_id.is_(None))
        elif who.isdigit():
            ev_q, rv_q = ev_q.where(Event.user_id == int(who)), rv_q.where(Review.user_id == int(who))
        events = list(db.scalars(ev_q.order_by(Event.at.desc()).limit(limit)))
        reviews = [(r, trap_id) for r, trap_id in db.execute(rv_q.order_by(Review.created_at.desc()).limit(limit))]
        rows = [{"at": e.at, "user_id": e.user_id, "what": EVENT_LABELS.get(e.kind, e.kind.replace("_", " ").capitalize()),
                 "trap_id": e.trap_id, "note": (e.payload or {}).get("note") or ""} for e in events]
        rows += [{"at": r.created_at, "user_id": r.user_id, "trap_id": trap_id, "track_id": r.track_id,
                  "what": "Marked not an insect" if r.label == "reject" else f"Labelled {SPECIES_LABELS.get(r.label, r.label).lower()}",
                  "note": "" if r.user_id else r.reviewer} for r, trap_id in reviews]
        cr_q = services.on_farms(select(Correction, Capture.trap_id).join(Capture, Correction.capture_id == Capture.id)
                                 .join(Trap, Capture.trap_id == Trap.id)
                                 .where(Correction.action != "label",  # labels and removals are reviews, above
                                        ~((Correction.action == "delete") & Correction.track_id.is_not(None))), v.farms)
        if who == "server":
            cr_q = cr_q.where(Correction.user_id.is_(None))
        elif who.isdigit():
            cr_q = cr_q.where(Correction.user_id == int(who))
        fixes = [(c, trap_id) for c, trap_id in db.execute(cr_q.order_by(Correction.created_at.desc()).limit(limit))]
        rows += [{"at": c.created_at, "user_id": c.user_id, "trap_id": trap_id, "capture_id": c.capture_id,
                  "what": CORRECTION_LABELS.get(c.action, c.action.capitalize()), "note": correction_note(c)}
                 for c, trap_id in fixes]
        rows.sort(key=lambda r: r["at"], reverse=True)
        people = [(u.id, u.name or u.email) for u, _ in auth.members(db, v.farm_id)] if v.farm_id else []
        return templates.TemplateResponse(request, "history.html", {
            "rows": rows[:limit], "names": who_names(db, events + [r for r, _ in reviews] + [c for c, _ in fixes]), "who": who,
            "people": people, "limit": limit,
        })

    @app.get("/review", response_class=HTMLResponse)
    def review_page(request: Request, db: Session = Depends(get_session)):
        items = []
        for t in services.pending_reviews(db, farms=viewer(request).farms)[:60]:
            det = db.scalar(select(Detection).where(Detection.track_id == t.id).order_by(Detection.det_conf.desc()))
            trap = db.get(Trap, det.capture.trap_id) if det else None
            items.append({"track": t, "det": det, "trap": trap,
                          "mm": size.length_mm(settings.media_dir, det, trap) if det else None})
        return templates.TemplateResponse(request, "review.html", {"items": items, "fits": size.fits,
                                                                   "on_liner": size.ON_LINER, "size_source": size.SOURCE})

    return app

