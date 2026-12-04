"""People on a farm: invites, password resets (emailed or made by the owner), changing roles and taking
people off a farm."""
import re
from datetime import timedelta
from email import message_from_bytes

from fastapi.testclient import TestClient
from sqlalchemy import select

from sentinel_server import auth, mail, services
from sentinel_server.app import create_app
from sentinel_server.db import session_scope
from sentinel_server.models import Invite, Membership, PasswordReset, User
from sentinel_server.settings import get_settings

PASSWORD = "correct horse battery"


def _setup() -> int:
    with session_scope() as db:
        auth.add_user(db, "owner@farm.test", PASSWORD, name="Olive", farm_name="Apple Hill")
        auth.add_user(db, "scout@farm.test", PASSWORD, name="Sam", role="scout")
        services.create_trap(db, "T1", "North gate", kind="pi")
        return db.scalar(select(Membership.farm_id))


def _login(client: TestClient, email: str, password: str = PASSWORD) -> str:
    assert client.post("/login", data={"email": email, "password": password}, follow_redirects=False).status_code == 303
    return re.search(r'name="csrf" value="([^"]+)"', client.get("/account").text).group(1)


def _outbox() -> list:
    folder = get_settings().data_dir / "outbox"
    return [message_from_bytes(p.read_bytes()) for p in sorted(folder.glob("*.eml"))] if folder.exists() else []


def _link(text: str, kind: str) -> str:
    return re.search(rf"https?://[^\s\"<]+(/{kind}/[A-Za-z0-9_-]+)", text).group(1)


def test_an_invite_makes_an_account_and_puts_it_on_the_farm():
    _setup()
    with TestClient(create_app()) as owner:
        csrf = _login(owner, "owner@farm.test")
        r = owner.post("/people/invite", data={"csrf": csrf, "email": " New@Farm.test", "role": "consultant"})
        assert r.status_code == 200 and "set up on this server" in r.text  # no mail server: the link is shown
        path = _link(r.text, "invite")
        assert "new@farm.test" in owner.get("/people").text  # waiting to join
        assert _outbox()[-1]["To"] == "new@farm.test" and path in _outbox()[-1].get_payload()
    with TestClient(create_app()) as new:
        page = new.get(path)
        assert page.status_code == 200 and "Join Apple Hill" in page.text and "Make my account" in page.text
        assert new.post(path, data={"name": "Nia", "password": "short"}).status_code == 422
        r = new.post(path, data={"name": "Nia", "password": "a long new password"}, follow_redirects=False)
        assert r.status_code == 303 and r.headers["location"] == "/"
        page = new.get("/").text
        assert "North gate" in page and "Consultant" in page and "Set up traps" not in page
        assert new.get(path).status_code == 404  # used once
        assert "work any more" in new.get(path).text


def test_someone_with_an_account_joins_by_logging_in_as_it():
    farm_id = _setup()
    with session_scope() as db:
        other = auth.add_user(db, "advisor@else.test", PASSWORD, name="Ada", farm_name="Other farm")
        token = auth.invite(db, farm_id, "advisor@else.test", "consultant")
    path = f"/invite/{token}"
    with TestClient(create_app()) as client:
        assert "already has an account" in client.get(path).text
        assert client.post(path, data={"name": "x", "password": "y" * 12}).status_code == 403  # not logged in
        _login(client, "scout@farm.test")  # someone else
        assert client.post(path, data={"csrf": re.search(r'name="csrf" value="([^"]+)"', client.get("/account").text).group(1)}).status_code == 403
        client.post("/logout")
        csrf = _login(client, "advisor@else.test")
        assert "Join Apple Hill" in client.get(path).text
        assert client.post(path, data={"csrf": csrf}, follow_redirects=False).status_code == 303
        assert "North gate" in client.get("/").text  # now looking at the farm just joined
    with session_scope() as db:
        farms = {m.farm_id: m.role for m in db.scalars(select(Membership).where(Membership.user_id == other.id))}
        assert len(farms) == 2 and farms[farm_id] == "consultant"


def test_only_owners_manage_people_and_a_farm_keeps_an_owner():
    _setup()
    with TestClient(create_app()) as scout:
        csrf = _login(scout, "scout@farm.test")
        assert scout.get("/people").status_code == 403
        assert scout.post("/people/invite", data={"csrf": csrf, "email": "x@y.test"}).status_code == 403
        assert "/people" not in scout.get("/").text
    with session_scope() as db:
        owner_id = db.scalar(select(User.id).where(User.email == "owner@farm.test"))
        scout_id = db.scalar(select(User.id).where(User.email == "scout@farm.test"))
    with TestClient(create_app()) as owner:
        csrf = _login(owner, "owner@farm.test")
        assert "People" in owner.get("/").text
        r = owner.post(f"/people/{owner_id}/role", data={"csrf": csrf, "role": "scout"})
        assert r.status_code == 422 and "needs an owner" in r.text
        assert owner.post(f"/people/{owner_id}/remove", data={"csrf": csrf}).status_code == 422
        assert owner.post(f"/people/{scout_id}/role", data={"csrf": csrf, "role": "owner"},
                          follow_redirects=False).status_code == 303
        assert owner.post(f"/people/{owner_id}/role", data={"csrf": csrf, "role": "consultant"},
                          follow_redirects=False).status_code == 303  # another owner now
        assert owner.get("/people").status_code == 403  # a consultant now
    with TestClient(create_app()) as sam:
        csrf = _login(sam, "scout@farm.test")
        assert sam.post(f"/people/{owner_id}/remove", data={"csrf": csrf}, follow_redirects=False).status_code == 303
        assert sam.post("/people/999/remove", data={"csrf": csrf}).status_code == 404
    with TestClient(create_app()) as olive:
        _login(olive, "owner@farm.test")
        assert "North gate" not in olive.get("/").text and "On no farm yet" in olive.get("/").text


def test_owners_only_see_and_change_their_own_farm_s_people():
    farm_id = _setup()
    with session_scope() as db:
        auth.add_user(db, "b@other.test", PASSWORD, name="Bo", farm_name="Berry Lane")
        bo_id = db.scalar(select(User.id).where(User.email == "b@other.test"))
        token = auth.invite(db, farm_id, "someone@farm.test", "scout")
        invite_id = db.scalar(select(Invite.id))
    with TestClient(create_app()) as owner:
        csrf = _login(owner, "owner@farm.test")
        assert "b@other.test" not in owner.get("/people").text
        for action in ("role", "remove", "reset-link"):
            assert owner.post(f"/people/{bo_id}/{action}", data={"csrf": csrf, "role": "scout"}).status_code == 404
    with TestClient(create_app()) as bo:
        csrf = _login(bo, "b@other.test")
        assert bo.post(f"/people/invites/{invite_id}/cancel", data={"csrf": csrf}).status_code == 404
    with session_scope() as db:
        assert auth.invite_for(db, token) is not None


def test_a_forgotten_password_is_reset_by_an_emailed_link(monkeypatch):
    _setup()
    sent = []
    monkeypatch.setattr(mail, "configured", lambda: True)
    real = mail.send
    monkeypatch.setattr(mail, "send", lambda to, subject, body: sent.append(body) or real(to, subject, body) or True)
    with TestClient(create_app()) as client:
        r = client.post("/forgot", data={"email": "nobody@farm.test"})
        r2 = client.post("/forgot", data={"email": "Scout@farm.test"})
        assert "emailed it a link" in r.text and "emailed it a link" in r2.text  # same answer
        assert len(sent) == 1
        path = _link(sent[0], "reset")
        assert "scout@farm.test" in client.get(path).text
        assert client.post(path, data={"password": "short"}).status_code == 422
        r = client.post(path, data={"password": "a brand new password"}, follow_redirects=False)
        assert r.status_code == 303 and client.get("/").status_code == 200  # logged in
        assert client.get(path).status_code == 404  # once
    with session_scope() as db:
        assert auth.authenticate(db, "scout@farm.test", "a brand new password") is not None


def test_reset_emails_are_limited_and_expire(monkeypatch):
    _setup()
    sent = []
    monkeypatch.setattr(mail, "configured", lambda: True)
    monkeypatch.setattr(mail, "send", lambda to, subject, body: sent.append(body) or True)
    with TestClient(create_app()) as client:
        for _ in range(auth.WRONG_LIMIT + 3):
            client.post("/forgot", data={"email": "scout@farm.test"})
        assert len(sent) == auth.WRONG_LIMIT
        path = _link(sent[-1], "reset")
        assert client.get(_link(sent[0], "reset")).status_code == 404  # a newer link replaces it
        with session_scope() as db:
            for r in db.scalars(select(PasswordReset)):
                r.expires_at -= timedelta(hours=2)
        assert client.get(path).status_code == 404


def test_an_owner_makes_a_reset_link_only_for_someone_on_their_farm_alone():
    farm_id = _setup()
    with session_scope() as db:
        scout_id = db.scalar(select(User.id).where(User.email == "scout@farm.test"))
        auth.add_user(db, "both@farm.test", PASSWORD, name="Both", role="scout")
        both = db.scalar(select(User).where(User.email == "both@farm.test"))
        db.add(Membership(user_id=both.id, farm_id=auth.farm_for(db, "Second farm").id, role="owner"))
        both_id = both.id
    with TestClient(create_app()) as owner:
        csrf = _login(owner, "owner@farm.test")
        r = owner.post(f"/people/{scout_id}/reset-link", data={"csrf": csrf})
        assert r.status_code == 200 and "for a day" in r.text
        path = _link(r.text, "reset")
        r = owner.post(f"/people/{both_id}/reset-link", data={"csrf": csrf})
        assert r.status_code == 422 and "on another farm too" in r.text
    with TestClient(create_app()) as sam:
        assert sam.post(path, data={"password": "set by a link"}, follow_redirects=False).status_code == 303
    assert farm_id


def test_invite_rules():
    farm_id = _setup()
    with session_scope() as db:
        try:
            auth.invite(db, farm_id, "scout@farm.test", "scout")
            raise AssertionError("invited someone already on the farm")
        except ValueError as e:
            assert "already on this farm" in str(e)
        first = auth.invite(db, farm_id, "new@farm.test", "scout")
        second = auth.invite(db, farm_id, "new@farm.test", "owner")
        assert auth.invite_for(db, first) is None and auth.invite_for(db, second).role == "owner"
        db.scalar(select(Invite).where(Invite.role == "owner")).expires_at -= timedelta(days=auth.INVITE_DAYS + 1)
        assert auth.invite_for(db, second) is None
        assert db.scalar(select(Invite.token_hash)) != first  # only the hash is kept
