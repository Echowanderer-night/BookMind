"""Reader-only accounts. A login token is never a shelf ID."""

import hashlib
import hmac
import json
import re
import secrets
import time
import unicodedata
from urllib.parse import urlsplit

from fastapi import APIRouter, HTTPException, Request, Response
from pydantic import BaseModel, SecretStr

LOGIN = "bm_reader"
TTL = 30 * 86400
SCHEMA = """
CREATE TABLE IF NOT EXISTS readers(
    name_key TEXT PRIMARY KEY, name TEXT NOT NULL, owner TEXT UNIQUE NOT NULL,
    salt BLOB NOT NULL, verifier BLOB NOT NULL);
CREATE TABLE IF NOT EXISTS logins(
    token TEXT PRIMARY KEY, owner TEXT NOT NULL, expires INTEGER NOT NULL);
CREATE INDEX IF NOT EXISTS login_owner ON logins(owner);
CREATE TABLE IF NOT EXISTS attempts(
    name_key TEXT PRIMARY KEY, since INTEGER NOT NULL, failures INTEGER NOT NULL);
"""


def digest(value):
    return hashlib.sha256(value.encode()).hexdigest()


def verifier(password, salt):
    return hashlib.scrypt(
        password.encode(), salt=salt, n=32768, r=8, p=2, maxmem=67108864, dklen=32
    )


def identity(con, req):
    token = req.cookies.get(LOGIN)
    if not token:
        return None
    return con.execute(
        "SELECT owner,name FROM readers JOIN logins USING(owner) WHERE token=? AND expires>?",
        (digest(token), time.time()),
    ).fetchone()


def guest(req, cookie):
    sid = req.cookies.get(cookie, "")
    return sid if re.fullmatch(r"[0-9a-f]{32}", sid) else ""


def key(sid):
    return digest("shelf:" + sid)[:24]


def guard(req, sid, rev=None):
    if req.headers.get("x-shelf-key") not in (None, key(sid)) or (
        sid.startswith("user:") and req.headers.get("x-shelf-key") != key(sid)
    ):
        raise HTTPException(409, "书架已切换，请刷新后重试")
    if rev is not None and req.headers.get("x-shelf-rev") != str(rev):
        raise HTTPException(409, "书架有新变化，请刷新后重试")


def check_origin(req):
    origin = req.headers.get("origin")
    if origin and urlsplit(origin).netloc != req.headers.get("host"):
        raise HTTPException(403, "请求来源不匹配")
    if req.headers.get("sec-fetch-site") == "cross-site":
        raise HTTPException(403, "请从知阅页面操作")


def merge(con, owner, visitor, normalize):
    """Keep account choices on conflicts. Consume guest data only after opt-in."""
    row = con.execute("SELECT state FROM sessions WHERE sid=?", (visitor,)).fetchone()
    if not row:
        return
    incoming = normalize(json.loads(row[0]))
    state = normalize(
        json.loads(
            con.execute("SELECT state FROM sessions WHERE sid=?", (owner,)).fetchone()[
                0
            ]
        )
    )
    for k, m in incoming["marks"].items():
        if k not in state["marks"]:
            state["marks"][k] = m
        else:
            old = state["marks"][k]
            if not old["status"]:
                old["status"] = m["status"]
            if not old["rating"]:
                old["rating"] = m["rating"]
            if old["favorite"] is None and not old["liked"] and m["favorite"] is True:
                old["favorite"] = True
    state["genres"] = list(dict.fromkeys(state["genres"] + incoming["genres"]))[:10]
    if incoming["marks"] or incoming["genres"]:
        con.execute(
            "UPDATE sessions SET state=?,rev=rev+1 WHERE sid=?",
            (json.dumps(normalize(state)), owner),
        )
        con.execute("DELETE FROM events WHERE sid=?", (owner,))
    for table in ("sessions", "events", "runs"):
        con.execute(f"DELETE FROM {table} WHERE sid=?", (visitor,))


class Credentials(BaseModel):
    username: str
    password: SecretStr
    merge_guest: bool = False


def router(db, cookie, normalize):
    routes = APIRouter(prefix="/api/account")

    @routes.post("/{mode}")
    def authenticate(mode: str, form: Credentials, req: Request, res: Response):
        check_origin(req)
        if mode not in ("register", "login"):
            raise HTTPException(404)
        name = unicodedata.normalize("NFKC", form.username).strip()
        password = form.password.get_secret_value()
        if not re.fullmatch(r"[\u3400-\u9fffA-Za-z0-9_-]{2,24}", name):
            raise HTTPException(
                400, "用户名需为 2 至 24 个汉字、字母、数字、下划线或短横线"
            )
        if not 8 <= len(password) <= 128 or not password.strip():
            raise HTTPException(400, "密码需为 8 至 128 个字符，不能全是空格")
        now = int(time.time())
        name_key = name.casefold()
        with db(True) as c:
            if identity(c, req):
                raise HTTPException(409, "请先退出当前账号")
            c.execute("DELETE FROM attempts WHERE since<=?", (now - 300,))
            c.execute("DELETE FROM logins WHERE expires<=?", (now,))
            limit = c.execute(
                "SELECT failures FROM attempts WHERE name_key=?", (name_key,)
            ).fetchone()
            if limit and limit[0] >= 8:
                raise HTTPException(429, "尝试次数过多，请 5 分钟后重试")
            row = c.execute(
                "SELECT owner,salt,verifier FROM readers WHERE name_key=?", (name_key,)
            ).fetchone()
            if mode == "register":
                if row:
                    raise HTTPException(409, "该用户名已被使用，请换一个或直接登录")
                owner = "user:" + secrets.token_hex(24)
                salt = secrets.token_bytes(16)
                c.execute(
                    "INSERT INTO readers VALUES(?,?,?,?,?)",
                    (name_key, name, owner, salt, verifier(password, salt)),
                )
                c.execute(
                    "INSERT INTO sessions VALUES(?,0,?)",
                    (owner, '{"marks":{},"genres":[]}'),
                )
            else:
                computed = verifier(password, row[1] if row else bytes(16))
                if not row or not hmac.compare_digest(computed, row[2]):
                    c.execute(
                        "INSERT INTO attempts VALUES(?,?,1) ON CONFLICT(name_key) DO UPDATE SET failures=failures+1",
                        (name_key, now),
                    )
                    c.commit()
                    raise HTTPException(401, "用户名或密码不正确")
                owner = row[0]
            c.execute("DELETE FROM attempts WHERE name_key=?", (name_key,))
            if form.merge_guest:
                sid = guest(req, cookie)
                if sid:
                    guard(req, sid)
                    merge(c, owner, sid, normalize)
                    res.delete_cookie(cookie)
            token = secrets.token_urlsafe(32)
            c.execute(
                "INSERT INTO logins VALUES(?,?,?)", (digest(token), owner, now + TTL)
            )
            res.set_cookie(
                LOGIN,
                token,
                httponly=True,
                samesite="strict",
                secure=req.url.scheme == "https",
                max_age=TTL,
            )
        return {"ok": True}

    @routes.delete("/login")
    def logout(req: Request, res: Response):
        check_origin(req)
        with db(True) as c:
            current = identity(c, req)
            if current:
                guard(req, current[0])
            c.execute(
                "DELETE FROM logins WHERE token=?",
                (digest(req.cookies.get(LOGIN, "")),),
            )
        res.delete_cookie(LOGIN)
        return {"ok": True}

    @routes.get("/status")
    def status(req: Request, res: Response):
        res.headers["Cache-Control"] = "no-store"
        with db() as c:
            current = identity(c, req)
            sid = current[0] if current else guest(req, cookie)
            row = c.execute("SELECT rev FROM sessions WHERE sid=?", (sid,)).fetchone()
        return {"key": key(sid), "rev": row[0] if row else -1}

    return routes
