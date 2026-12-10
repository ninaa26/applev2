"""Accounts: logging in and out, what each role may do, the form secret, and the dashboard before anyone has
an account."""
import io
import re
from datetime import timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from sentinel_server import auth, cli, services
from sentinel_server.app import create_app
from sentinel_server.db import session_scope
from sentinel_server.models import LoginSession, Review, Track, User
from sentinel_server.settings import get_settings

PASSWORD = "correct horse battery"


def _people(*who: tuple[str, str]) -> None:
    """Accounts (email, role) on one farm, all with PASSWORD, and a Pi camera trap T1."""
    with session_scope() as db:
        services.create_trap(db, "T1", "North gate", "", "CM", "pi", None)
        for email, role in who:
            auth.add_user(db, email, PASSWORD, name=email.split("@")[0].title(), role=role)


def _login(client: TestClient, email: str, password: str = PASSWORD, next: str = "/"):
    return client.post("/login", data={"email": email, "password": password, "next": next}, follow_redirects=False)


def _csrf(client: TestClient, page: str = "/account") -> str:
    m = re.search(r'name="csrf" value="([^"]+)"', client.get(page).text)
    assert m, f"no form secret on {page}"
    return m.group(1)


def test_open_as_before_until_someone_has_an_account():
    with session_scope() as db:
        services.create_trap(db, "T1", "", "", "CM", "pi", None)
    with TestClient(create_app()) as client:
        assert client.get("/").status_code == 200
        assert "Camera firmware" in client.get("/manage").text
        assert client.get("/login", follow_redirects=False).headers["location"] == "/"
        assert client.post("/traps/T1/request-photo", follow_redirects=False).status_code in (303, 422)


def test_every_page_asks_for_a_login_once_there_are_accounts():
    _people(("owner@farm.test", "owner"))
    with TestClient(create_app()) as client:
        r = client.get("/traps/T1?x=1", follow_redirects=False)
        assert r.status_code == 303 and r.headers["location"] == "/login?next=/traps/T1%3Fx%3D1"
        assert client.get("/api/v1/traps").status_code == 401
        assert client.post("/traps/T1/request-photo").status_code == 401
        # what traps, hubs, the login page itself and uptime checks need stays open
        assert client.get("/healthz").status_code == 200
        assert client.get("/static/app.css").status_code == 200
        assert "Log in to your orchard" in client.get("/login").text
        assert client.post("/api/v1/captures").status_code == 401  # its own key, not a login

        r = _login(client, "Owner@Farm.test ", "wrong password")
        assert r.status_code == 401 and "match an account" in r.text
        r = _login(client, "Owner@Farm.test ", next="/traps/T1")
        assert r.status_code == 303 and r.headers["location"] == "/traps/T1"
        cookie = r.headers["set-cookie"]
        assert "HttpOnly" in cookie and "SameSite=lax" in cookie
        page = client.get("/").text
        assert "Owner" in page and "Set up traps" in page


def test_login_only_sends_you_to_this_site():
    _people(("owner@farm.test", "owner"))
    with TestClient(create_app()) as client:
        for bad in ("//evil.example", "https://evil.example", "/\\evil.example", "\\\\evil.example", "/\\/evil.example",
                    "///evil.example", "/\\\\evil.example"):
            assert not _login(client, "owner@farm.test", next=bad).headers["location"].startswith(("//", "http", "\\"))
        assert _login(client, "owner@farm.test", next="https://evil.example").headers["location"] == "/"
        assert _login(client, "owner@farm.test", next="/traps/T1?a=b").headers["location"] == "/traps/T1?a=b"


def test_a_view_only_link_from_the_internet_needs_no_login():
    _people(("owner@farm.test", "owner"))
    with TestClient(create_app()) as client:
        funnel = {"Tailscale-Funnel-Request": "1"}
        assert client.get("/", headers=funnel).status_code == 200
        assert client.get("/manage", headers=funnel).status_code == 403
        assert client.get("/account", headers=funnel).status_code == 403


def test_the_cloudflare_tunnel_and_the_sites_own_address_are_the_internet(monkeypatch):
    """applepie.tech comes through a Cloudflare Tunnel: view-only like Funnel, by its headers or by its name,
    until someone logs in there."""
    _people(("owner@farm.test", "owner"))
    with TestClient(create_app()) as client:
        tunnel = {"CF-Connecting-IP": "203.0.113.9", "CF-Ray": "8f00000000000000-BOS"}
        assert client.get("/", headers=tunnel).status_code == 200
        assert 'href="/login"' in client.get("/", headers=tunnel).text
        for path in ("/manage", "/account", "/review"):
            assert client.get(path, headers=tunnel).status_code == 403, path
        assert client.post("/traps/T1/request-photo", headers=tunnel).status_code == 403
        assert client.post("/api/v1/captures", headers=tunnel).status_code == 403  # traps use the tailnet
        monkeypatch.setattr(get_settings(), "public_url", "https://applepie.tech")
        for host in ("applepie.tech", "www.applepie.tech", "APPLEPIE.TECH:443"):
            assert client.get("/manage", headers={"Host": host}).status_code == 403, host
        assert client.get("/", headers={"Host": "applepie.tech"}).status_code == 200
        assert client.get("/manage", headers={"Host": "apple-pi-server:8000"}).status_code != 403  # the tailnet


def test_forms_need_the_session_secret():
    _people(("owner@farm.test", "owner"))
    with TestClient(create_app()) as client:
        _login(client, "owner@farm.test")
        assert client.post("/traps/T1/request-photo").status_code == 403
        assert client.post("/traps/T1/request-photo", data={"csrf": "guess"}).status_code == 403
        r = client.post("/traps/T1/biofix", data={"csrf": _csrf(client), "date": ""}, follow_redirects=False)
        assert r.status_code == 303
        assert 'name="csrf"' in client.get("/traps/T1").text  # every form on the page carries it


def _post_routes(app) -> list[str]:
    """Every dashboard form's URL, with made-up ids filled in."""
    out = []
    for route in app.routes:
        path = getattr(route, "path", "")
        if "POST" in getattr(route, "methods", ()) and not path.startswith(
                ("/api/", "/login", "/logout", "/account", "/farm", "/invite/", "/forgot", "/reset/")) \
                and not path.endswith("/star") and path != "/alerts/seen":  # a star or a seen alert is the person's own
            out.append(re.sub(r"\{[^}]+\}", lambda m: "1" if m.group(0) == "{track_id}" else "T1", path))
    return out


def test_a_consultant_sees_everything_and_changes_nothing():
    _people(("owner@farm.test", "owner"), ("advisor@farm.test", "consultant"))
    app = create_app()
    with TestClient(app) as client:
        _login(client, "advisor@farm.test")
        csrf = _csrf(client)
        routes = _post_routes(app)
        assert "/manage/traps" in routes and "/tracks/1/review" in routes and len(routes) >= 10
        for path in routes:
            r = client.post(path, data={"csrf": csrf, "label": "CM", "trap_id": "T9", "version": ""})
            assert r.status_code == 403, path
        assert client.get("/manage").status_code == 403
        assert client.get("/").status_code == 200 and client.get("/review").status_code == 200
        page = client.get("/traps/T1").text
        assert "New liner" not in page and "Save biofix" not in page and "Set up traps" not in page


def test_a_scout_records_liners_and_reviews_but_doesnt_set_up_traps(tmp_path):
    _people(("owner@farm.test", "owner"), ("scout@farm.test", "scout"))
    with session_scope() as db:  # one insect waiting for review
        card = services.open_card(db, "T1") or services.start_new_card(db, "T1")
        from sentinel_server.models import Capture
        cap = Capture(trap_id="T1", card_id=card.id, uid="a", captured_at=card.installed_at, image_path="x.jpg")
        db.add(cap)
        db.flush()
        db.add(Track(card_id=card.id, first_seen_at=cap.captured_at, last_seen_at=cap.captured_at,
                     first_capture_id=cap.id, x1=0, y1=0, x2=1, y2=1))
    with TestClient(create_app()) as client:
        _login(client, "scout@farm.test")
        csrf = _csrf(client)
        page = client.get("/traps/T1").text
        assert "New liner" in page and "Save biofix" not in page
        assert client.post("/traps/T1/new-card", data={"csrf": csrf, "lure": "CM"}, follow_redirects=False).status_code == 303
        r = client.post("/tracks/1/review", data={"csrf": csrf, "label": "CM", "reviewer": "someone else"},
                        follow_redirects=False)
        assert r.status_code == 303
        assert client.post("/traps/T1/biofix", data={"csrf": csrf, "date": ""}).status_code == 403
        assert client.get("/manage").status_code == 403
    with session_scope() as db:
        assert db.scalar(select(Review.reviewer)) == "Scout"  # who was logged in, not what the form said


def test_ten_wrong_passwords_lock_that_account_for_a_while():
    _people(("owner@farm.test", "owner"))
    with TestClient(create_app()) as client:
        for _ in range(auth.WRONG_LIMIT):
            assert _login(client, "owner@farm.test", "not the password").status_code == 401
        r = _login(client, "owner@farm.test")
        assert r.status_code == 429 and "Too many" in r.text and int(r.headers["retry-after"]) > 0


def test_logging_out_ends_the_session():
    _people(("owner@farm.test", "owner"))
    with TestClient(create_app()) as client:
        token = _login(client, "owner@farm.test").cookies[auth.COOKIE]
        r = client.post("/logout", follow_redirects=False)
        assert r.status_code == 303 and r.headers["location"] == "/login"
        client.cookies.set(auth.COOKIE, token)  # an old copy of the cookie doesn't work either
        assert client.get("/", follow_redirects=False).status_code == 303


def test_a_month_unused_logs_you_out():
    _people(("owner@farm.test", "owner"))
    with TestClient(create_app()) as client:
        _login(client, "owner@farm.test")
        with session_scope() as db:
            for s in db.scalars(select(LoginSession)):
                s.last_used_at -= auth.SESSION_IDLE + timedelta(minutes=1)
        assert client.get("/", follow_redirects=False).status_code == 303
    with session_scope() as db:
        assert db.scalar(select(LoginSession)) is None


def test_changing_your_password_logs_out_your_other_browsers():
    _people(("owner@farm.test", "owner"))
    app = create_app()
    with TestClient(app) as phone, TestClient(app) as laptop:
        _login(phone, "owner@farm.test")
        _login(laptop, "owner@farm.test")
        csrf = _csrf(laptop)
        r = laptop.post("/account/password", data={"csrf": csrf, "current": "wrong", "new": "a new long password"})
        assert r.status_code == 422 and "nothing changed" in r.text
        assert laptop.post("/account/password", data={"csrf": csrf, "current": PASSWORD, "new": "short"}).status_code == 422
        r = laptop.post("/account/password", data={"csrf": csrf, "current": PASSWORD, "new": "a new long password"})
        assert r.status_code == 200 and "Password changed" in r.text
        assert laptop.get("/", follow_redirects=False).status_code == 200
        assert phone.get("/", follow_redirects=False).status_code == 303
        assert _login(phone, "owner@farm.test", "a new long password").status_code == 303


def test_turned_off_accounts_cant_log_in():
    _people(("owner@farm.test", "owner"))
    with TestClient(create_app()) as client:
        _login(client, "owner@farm.test")
        with session_scope() as db:
            db.scalar(select(User)).disabled_at = services.utcnow()
        assert client.get("/", follow_redirects=False).status_code == 303
        assert _login(client, "owner@farm.test").status_code == 401


def test_passwords_are_kept_only_as_argon2id_hashes():
    _people(("owner@farm.test", "owner"))
    with session_scope() as db:
        user = db.scalar(select(User))
        assert user.password_hash.startswith("$argon2id$") and PASSWORD not in user.password_hash
        with pytest.raises(ValueError, match="already has an account"):
            auth.add_user(db, "OWNER@farm.test", PASSWORD)
        with pytest.raises(ValueError, match="at least"):
            auth.add_user(db, "new@farm.test", "short")


def test_logging_in_on_the_public_site():
    """A farm's people log in on applepie.tech and get their farm; us (admins) only on the tailnet. The device
    API and /docs never answer the internet, logged in or not."""
    _people(("owner@farm.test", "owner"))
    with session_scope() as db:
        auth.add_user(db, "us@team.test", PASSWORD, role=None, is_admin=True)
    tunnel = {"CF-Connecting-IP": "203.0.113.9", "CF-Ray": "8f00000000000000-BOS"}
    with TestClient(create_app(), headers=tunnel) as client:
        assert "Log in to your orchard" in client.get("/login").text
        assert _login(client, "owner@farm.test").status_code == 303
        assert client.get("/manage").status_code == 200
        assert client.post("/traps/T1/request-photo", data={"csrf": _csrf(client)},
                           follow_redirects=False).status_code in (303, 422)  # past the login, to the route
        assert client.get("/api/v1/traps").status_code == 403
        assert client.get("/docs").status_code == 403
        with session_scope() as db:
            assert db.scalar(select(LoginSession.ip)) == "203.0.113.9"  # the visitor, not the tunnel
    with TestClient(create_app(), headers=tunnel) as admin:
        assert _login(admin, "us@team.test").status_code == 303
        assert admin.get("/manage").status_code == 403


def test_a_demo_account_with_a_username_and_a_short_password(monkeypatch, capsys):
    """For a shared demo login: a username instead of an email, and a short password, from the command line
    only. The website's own forms still ask for 10 characters."""
    monkeypatch.setattr("sys.stdin", io.StringIO("apple pie\n"))
    assert cli.main(["add-user", "demo", "--farm", "Demo farm"]) == 1  # too short without the flag
    monkeypatch.setattr("sys.stdin", io.StringIO("apple pie\n"))
    assert cli.main(["add-user", "Demo", "--farm", "Demo farm", "--short-password"]) == 0
    monkeypatch.setattr("sys.stdin", io.StringIO("short\n"))
    assert cli.main(["add-user", "farmer2", "--short-password"]) == 1  # still 6 at least
    with pytest.raises(ValueError):
        auth.check_password("apple pie")
    for bad in ("x", "has space", "1farmer"):
        assert not auth.is_username(bad), bad
    with TestClient(create_app()) as client:
        assert client.post("/forgot", data={"email": "demo"}).status_code == 200  # no email to send to: nothing
        assert _login(client, "DEMO", "apple pie").status_code == 303
        assert client.get("/").status_code == 200


def test_add_user_and_set_password_from_the_command_line(monkeypatch, capsys):
    monkeypatch.setattr("sys.stdin", io.StringIO(PASSWORD + "\n"))
    assert cli.main(["add-user", "nina@farm.test", "--name", "Nina", "--farm", "Cornell orchards"]) == 0
    assert "as owner on Cornell orchards" in capsys.readouterr().out
    monkeypatch.setattr("sys.stdin", io.StringIO("x\n"))
    assert cli.main(["set-password", "nina@farm.test"]) == 1  # too short
    monkeypatch.setattr("sys.stdin", io.StringIO("another long password\n"))
    assert cli.main(["set-password", "nina@farm.test"]) == 0
    assert cli.main(["users"]) == 0
    assert "owner on Cornell orchards" in capsys.readouterr().out
    with session_scope() as db:
        assert auth.authenticate(db, "nina@farm.test", "another long password") is not None
