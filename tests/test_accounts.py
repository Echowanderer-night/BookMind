"""Two independent reader clients against a private database, including legacy guests."""

import importlib.util
import tempfile
from pathlib import Path

import pytest
from fastapi.testclient import TestClient


@pytest.fixture()
def reader(monkeypatch):
    tmp = tempfile.TemporaryDirectory()
    tmp_path = Path(tmp.name)
    monkeypatch.setenv("BM_DB", str(tmp_path / "reader.db"))
    monkeypatch.setenv("BM_SHOWCASE", "0")
    spec = importlib.util.spec_from_file_location(
        "api.reader_test", Path(__file__).parents[1] / "api" / "main.py"
    )
    instance = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(instance)
    yield instance
    tmp.cleanup()


def session(c):
    result = c.post("/api/sessions")
    data = result.json()
    c.headers["x-shelf-key"] = data["key"]
    c.headers["x-shelf-rev"] = str(data["rev"])
    return data


def write(c, action, book, rev):
    return c.post(
        "/api/feedback",
        json=dict(
            id=book, action=action, rev=rev, event_id=f"test-{rev}-{book}-{action}"
        ),
    )


def credentials(name="读者Test", merge=True, password="reader-test-4567"):
    return dict(username=name, password=password, merge_guest=merge)


def test_cross_browser(reader):
    a, b = TestClient(reader.app), TestClient(reader.app)
    old = session(a)
    guest_cookie = a.cookies["bm"]
    assert write(a, "read", 2676, 0).is_success
    assert a.post("/api/account/register", json=credentials()).is_success
    s = session(a)
    assert s["username"] == "读者Test" and s["marks"]["2676"]["status"] == "read"
    assert s["key"] != old["key"]
    impersonator = TestClient(reader.app)
    impersonator.cookies.set("bm", guest_cookie)
    assert not session(impersonator)["marks"]
    session(b)
    assert (
        b.post("/api/account/register", json=credentials("读者test")).status_code == 409
    )
    assert (
        b.post(
            "/api/account/login", json=credentials(password="wrong-password")
        ).status_code
        == 401
    )
    assert b.post("/api/account/login", json=credentials("读者TEST")).is_success
    assert session(b)["marks"] == s["marks"]
    assert write(b, "like", 94, s["rev"]).is_success
    assert write(a, "hide", 94, s["rev"]).status_code == 409
    assert session(a)["marks"]["94"]["liked"]
    with reader.db(True) as con:
        owner, salt, verifier = con.execute(
            "select owner,salt,verifier from readers"
        ).fetchone()
        assert len(salt) == 16 and len(verifier) == 32
        assert a.cookies["bm_reader"] not in str(
            con.execute("select * from logins").fetchall()
        )
    impersonator.cookies.clear()
    impersonator.cookies.set("bm", owner)
    assert not session(impersonator)["marks"]
    stale = a.cookies["bm_reader"]
    assert a.delete("/api/account/login").is_success
    a.cookies.set("bm_reader", stale)
    assert not session(a)["marks"]
    assert len(session(b)["marks"]) == 2
    assert b.post("/api/sessions?reset=true").is_success
    assert session(b)["username"] == "读者Test" and not session(b)["marks"]


def test_merge_and_isolation(reader):
    a, b = TestClient(reader.app), TestClient(reader.app)
    session(a)
    assert a.post("/api/account/register", json=credentials()).is_success
    session(a)
    assert write(a, "read", 7, 0).is_success
    session(b)
    write(b, "want", 7, 0)
    write(b, "like", 7, 1)
    write(b, "want", 8, 2)
    b.post("/api/account/login", json=credentials(merge=False)).raise_for_status()
    assert set(session(b)["marks"]) == {"7"}
    b.delete("/api/account/login").raise_for_status()
    assert set(session(b)["marks"]) == {"7", "8"}
    b.post("/api/account/login", json=credentials()).raise_for_status()
    marks = session(a)["marks"]
    assert (
        marks["7"]["status"] == "read"
        and marks["7"]["liked"]
        and marks["8"]["status"] == "want"
    )
    b.cookies.clear()
    session(b)
    b.post("/api/account/register", json=credentials("第二位读者")).raise_for_status()
    assert not session(b)["marks"]
    assert len(session(a)["marks"]) == 2
    with reader.db(True) as con:
        con.execute("update logins set expires=0")
    assert not session(a)["username"]


def test_input_and_protection(reader):
    c = TestClient(reader.app)
    session(c)
    assert (
        c.post("/api/account/register", json=credentials(password="short")).status_code
        == 400
    )
    assert (
        c.post("/api/account/register", json=credentials(name="<script>")).status_code
        == 400
    )
    assert (
        c.post(
            "/api/account/register",
            json=credentials(),
            headers={"origin": "https://wrong.example"},
        ).status_code
        == 403
    )
    assert (
        "secret-test"
        not in c.post("/api/account/register", json={"password": "secret-test"}).text
    )
    for _ in range(8):
        assert c.post("/api/account/login", json=credentials()).status_code == 401
    assert c.post("/api/account/login", json=credentials()).status_code == 429
