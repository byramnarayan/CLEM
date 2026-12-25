"""Phase 8, part A: people, the Admin role, links, codes, and the work that moves when somebody leaves."""
from datetime import timedelta

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import text

from app.api.deps import login_guard
from app.api.v1.agent.services.masking import full_mask
from app.api.v1.auth.services import links
from app.api.v1.auth.services.people import first_people
from app.core.clock import real_now
from app.core.config import get_settings
from app.core.database import session_scope
from app.core.errors import ClemError
from app.main import app
from app.models import Case, SignInEvent, SignInLink, User, UserChange
from app.reference_cache import reference_cache
from app.worker.engine import changing

PASSWORD = "river stone maple"


@pytest.fixture
def mails(monkeypatch):
    """What the mail server would get."""
    sent = []
    monkeypatch.setattr(links, "send_mail", lambda to, subject, body: sent.append((to, body)) or True)
    return sent


@pytest.fixture
def desk(demo, mails):
    login_guard._wrong.clear()
    yield demo
    forget_people()


def forget_people() -> None:
    with changing() as session:
        session.execute(text('ALTER TABLE clem."user" DISABLE TRIGGER USER'))
        session.execute(text("TRUNCATE clem.user_change, clem.sign_in_link, clem.sign_in_event"))
        session.execute(text('UPDATE clem."case" SET owner_id = 1 WHERE owner_id IN '
                             '(SELECT id FROM clem."user" WHERE email IS NOT NULL)'))
        session.execute(text('DELETE FROM clem."user" WHERE email IS NOT NULL'))
        session.execute(text("UPDATE clem.\"user\" SET status = 'active'"))
        session.execute(text("SET CONSTRAINTS ALL IMMEDIATE"))
        session.execute(text('ALTER TABLE clem."user" ENABLE TRIGGER USER'))
        reference_cache.changed(session)


def client(name: str | None = None, password: str = "clem-demo") -> TestClient:
    made = TestClient(app)
    if name:
        answer = made.post("/api/auth/login", json={"username": name, "password": password})
        assert answer.is_success, answer.text
    return made


def ask(who: TestClient, name="Lena Moss", email="Lena@example.com", role="treasurer"):
    return who.post("/api/people", json={"name": name, "email": email, "role": role, "reason": "New in the team"})


def approve(who: TestClient, change_id: int, yes: bool = True):
    return who.post(f"/api/people/changes/{change_id}/answer", json={"approve": yes, "reason": "Known to me"})


def link_in(mail: tuple[str, str]) -> str:
    return mail[1].split("/welcome#")[1].split()[0]


def choose(link: str, code: str, password: str = PASSWORD):
    return client().post("/api/auth/first-password", json={"link": link, "code": code, "password": password})


def new_person(mails, **values) -> str:
    """Asked by the Admin, approved by the senior, and with a password. Returns the email."""
    made = ask(client("admin"), **values).json()["id"]
    code = approve(client("senior"), made).json()["code"]
    assert choose(link_in(mails[-1]), code).is_success
    return mails[-1][0]


# 109
def test_a_new_person_needs_two_people_and_both_halves_of_the_invitation(desk, mails):
    admin, senior = client("admin"), client("senior")
    asked = ask(admin).json()["id"]
    assert mails == [] and ask(admin).status_code == 409
    assert approve(admin, asked).status_code == 403  # the Admin asked for it
    assert approve(client("treasurer"), asked).status_code == 403
    done = approve(senior, asked).json()
    assert done["sent"] and len(done["code"]) == 6 and "link" not in done
    to, body = mails[0]
    assert to == "lena@example.com" and done["code"] not in body
    assert not client().post("/api/auth/login", json={"username": to, "password": PASSWORD}).is_success
    assert choose(link_in(mails[0]), done["code"]).is_success
    mine = client("LENA@example.com", PASSWORD).get("/api/auth/me").json()
    assert mine["role"] == "treasurer" and mine["name"] == "Lena Moss"
    assert not choose(link_in(mails[0]), done["code"]).is_success  # only once
    assert approve(senior, asked).status_code == 409


def test_a_refused_person_never_gets_in_and_can_be_asked_for_again(desk, mails):
    admin, senior = client("admin"), client("senior")
    assert approve(senior, ask(admin).json()["id"], yes=False).is_success
    assert mails == [] and all(p["name"] != "Lena Moss" for p in admin.get("/api/people").json()["people"])
    assert ask(admin).is_success


# 110
def test_five_wrong_codes_end_the_link_and_nothing_secret_is_saved(desk, mails):
    code = approve(client("senior"), ask(client("admin")).json()["id"]).json()["code"]
    link, wrong = link_in(mails[0]), "000000" if code != "000000" else "111111"
    for _ in range(5):
        assert not choose(link, wrong).is_success
    assert choose(link, code).json()["code"] == "dead_link"
    with session_scope() as session:
        saved = str([dict(r._mapping) for table in ("sign_in_link", "user_change", "sign_in_event", '"user"')
                     for r in session.execute(text(f"SELECT * FROM clem.{table}"))])
    assert link not in saved and code not in saved.replace(links._fingerprint(link), "").split("'")


def test_an_old_link_is_dead_and_a_weak_password_is_refused(desk, mails):
    code = approve(client("senior"), ask(client("admin")).json()["id"]).json()["code"]
    link = link_in(mails[0])
    for weak in ("short one", "password12345", "aaaaaaaaaaaaaaaa", "lena likes rivers"):
        assert choose(link, code, weak).json()["code"] == "weak", weak
    with session_scope() as session:
        session.scalars(session.query(SignInLink).statement).one().valid_until = real_now() - timedelta(minutes=1)
    assert choose(link, code).json()["code"] == "dead_link"


def test_a_lost_email_is_sent_again_and_the_admin_sees_the_link_only_when_no_email_can_leave(desk, mails, monkeypatch):
    admin = client("admin")
    made = approve(client("senior"), ask(admin).json()["id"]).json()
    lena = next(p["id"] for p in admin.get("/api/people").json()["people"] if p["email"] == "lena@example.com")
    assert admin.post(f"/api/people/{lena}/send").json() == {"sent": True, "link": None}
    assert not choose(link_in(mails[0]), made["code"]).is_success  # the first link ended
    monkeypatch.setattr(links, "send_mail", lambda *_: False)
    by_hand = admin.post(f"/api/people/{lena}/send").json()
    assert not by_hand["sent"] and choose(by_hand["link"].split("#")[1], made["code"]).is_success
    assert client("senior").post(f"/api/people/{lena}/send").status_code == 403


def test_the_daily_limit_of_emails_is_kept(desk, mails, monkeypatch):
    monkeypatch.setattr(get_settings(), "mail_daily_limit", 1)
    admin, senior = client("admin"), client("senior")
    assert approve(senior, ask(admin).json()["id"]).json()["sent"]
    assert not approve(senior, ask(admin, "Tom Reed", "tom@example.com").json()["id"]).json()["sent"]
    assert len(mails) == 1


# 111
def test_a_block_and_a_new_role_end_the_session_at_once(desk, mails):
    admin, senior = client("admin"), client("senior")
    email = new_person(mails)
    lena = client(email, PASSWORD)
    number = lena.get("/api/auth/me").json()["id"]
    role = admin.post(f"/api/people/{number}/role", json={"role": "analyst", "reason": "Moves to operations"}).json()
    assert lena.get("/api/auth/me").json()["role"] == "treasurer"  # nothing before the second person
    assert approve(senior, role["id"]).is_success and lena.get("/api/auth/me").status_code == 401
    lena = client(email, PASSWORD)
    assert lena.get("/api/auth/me").json()["role"] == "analyst"
    assert admin.post(f"/api/people/{number}/block", json={"reason": "Left the bank"}).is_success
    assert lena.get("/api/auth/me").status_code == 401
    assert not client().post("/api/auth/login", json={"username": email, "password": PASSWORD}).is_success
    back = admin.post(f"/api/people/{number}/unblock", json={"reason": "Came back"}).json()["id"]
    assert not client().post("/api/auth/login", json={"username": email, "password": PASSWORD}).is_success
    assert approve(senior, back).is_success
    client(email, PASSWORD)


# 112
def test_an_admin_only_manages_people(desk):
    desk.go("14:00")
    admin = client("admin")
    assert admin.get("/api/auth/me").json()["may"] == ["manage_people", "approve_people"]
    case = admin.get("/api/cases/1").json()
    assert not case["can"]["propose"]
    said = admin.post("/api/cases/1/propose", json={"card_version": case["card"]["version"], "option": "borrow"})
    assert said.status_code == 403
    assert client("treasurer").get("/api/people").status_code == 403


def test_nobody_answers_for_themselves_and_demo_people_never_change(desk, mails):
    admin = client("admin")
    email = new_person(mails, name="Rita Bell", email="rita@example.com", role="senior")
    rita = client(email, PASSWORD)
    number = rita.get("/api/auth/me").json()["id"]
    change = admin.post(f"/api/people/{number}/role", json={"role": "admin", "reason": "Second Admin"}).json()["id"]
    assert approve(rita, change).status_code == 403
    assert approve(client("senior"), change).is_success
    for path, body in (("block", {}), ("role", {"role": "analyst"}), ("link", {})):
        assert admin.post(f"/api/people/1/{path}", json={"reason": "Try", **body}).status_code == 403, path


def test_the_last_senior_cannot_be_blocked(desk, mails):
    admin = client("admin")
    number = client(new_person(mails, role="senior"), PASSWORD).get("/api/auth/me").json()["id"]
    with changing() as session:
        session.execute(text("UPDATE clem.\"user\" SET status = 'blocked' WHERE username = 'senior'"))
        reference_cache.changed(session)
    said = admin.post(f"/api/people/{number}/block", json={"reason": "Left"})
    assert said.status_code == 409 and said.json()["code"] == "last_one"


# 113
def test_new_work_goes_to_the_person_with_the_fewest_cases_and_moves_after_a_block(desk, mails):
    admin = client("admin")
    email = new_person(mails)
    number = client(email, PASSWORD).get("/api/auth/me").json()["id"]
    with changing() as session:  # so that the new treasurer is the only one
        session.execute(text("UPDATE clem.\"user\" SET status = 'blocked' WHERE username = 'treasurer'"))
        reference_cache.changed(session)
    desk.go("14:00")
    case = desk.case()
    assert case.owner_id == number
    assert admin.post(f"/api/people/{number}/block", json={"reason": "Left"}).is_success
    case = desk.rows(Case, Case.id == case.id)[0]
    assert case.owner_id == desk.users["senior"].id and "new_owner" in desk.moves(case)


# 114
def test_the_demo_list_shows_no_real_person_and_a_live_system_shows_nobody(desk, mails, monkeypatch):
    new_person(mails)
    assert {p["username"] for p in client().get("/api/auth/people").json()} == set(desk.users)
    monkeypatch.setattr(get_settings(), "clem_kind", "live")
    assert client().get("/api/auth/people").status_code == 404


def test_sign_ins_are_noted_and_the_answer_never_tells_who_works_here(desk, mails):
    email = new_person(mails)
    known = client().post("/api/auth/login", json={"username": email, "password": "wrong"}).json()
    unknown = client().post("/api/auth/login", json={"username": "nobody@example.com", "password": "wrong"}).json()
    assert known == unknown
    client(email, PASSWORD)
    kinds = [e.kind for e in desk.rows(SignInEvent)]
    assert kinds[-2:] == ["refused", "signed_in"]
    with pytest.raises(Exception, match="can only be added"), session_scope() as session:
        session.execute(text("DELETE FROM clem.sign_in_event"))
    with pytest.raises(Exception, match="can only be added"), session_scope() as session:
        session.execute(text('DELETE FROM clem."user"'))


def test_the_ai_never_sees_a_name_or_an_email(desk, mails):
    new_person(mails)
    with session_scope() as session:
        mask = full_mask(reference_cache.get(session), [])
    hidden = mask.hide("Lena Moss (lena@example.com) owns this case")
    assert "Lena" not in hidden and "lena@" not in hidden


# 115
def test_the_first_people_come_from_the_command_line_and_only_once(desk):
    people = [("Ada Nord", "ada@example.com", "admin"), ("Sam West", "sam@example.com", "senior")]
    with changing() as session, pytest.raises(ClemError):
        first_people(session, people)  # the demo has an Admin
    with changing() as session:
        session.execute(text("UPDATE clem.\"user\" SET status = 'blocked' WHERE username = 'admin'"))
        made = [(u.email, link, code) for u, link, code in first_people(session, people)]
        reference_cache.changed(session)
    for email, link, code in made:
        assert choose(link, code).is_success
        client(email, PASSWORD)
    with changing() as session, pytest.raises(ClemError):
        first_people(session, people)


def test_0011_stops_while_there_is_a_real_person_and_goes_back_without(desk, mails):
    config = Config("alembic.ini")
    ask(client("admin"))
    with pytest.raises(RuntimeError, match="not demo people"):
        command.downgrade(config, "0010")
    forget_people()
    try:
        command.downgrade(config, "0010")
    finally:
        command.upgrade(config, "head")
        with changing() as session:
            from app.api.v1.simulator.services.seed import add_new_people
            add_new_people(session)
            reference_cache.changed(session)
    assert [u.username for u in desk.rows(User)][-1] == "admin" and desk.rows(UserChange) == []
