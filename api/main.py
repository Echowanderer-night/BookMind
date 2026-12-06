"""Local single-service BookMind API. SQL state is keyed exclusively by server-issued cookies."""

import os

os.environ["OPENBLAS_NUM_THREADS"] = "1"
import hashlib
import json
import re
import sqlite3
import time
import uuid
from contextlib import contextmanager
from pathlib import Path
from typing import Literal

from fastapi import APIRouter, FastAPI, HTTPException, Query, Request, Response
from fastapi.responses import FileResponse, JSONResponse
from fastapi.exceptions import RequestValidationError
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from engine import A, Engine, ensure_matrix, np, top

from .names import ZH, authors
from . import accounts

ROOT = A.parent


def load(f):
    return json.loads((A / (f + ".json")).read_text(encoding="utf8"))


books = load("books")
extras = load("catalog") if (A / "catalog.json").exists() else {}
cover_sources = load("cover_sources")
(A / "covers").mkdir(exist_ok=True)
auth = authors(books)
norm = lambda s: re.sub(r"[\W_]+", "", s.casefold())
for b in books:
    extra = extras.get(str(b["id"]), {})
    cover = extra.get("cover", "")
    if cover.startswith("/covers/") and not (A / cover[1:]).is_file():
        cover = cover_sources.get(str(b["id"]), "")
    b.update(
        cover=cover,
        title=extra.get("title") or ZH.get(b["id"], b["original"].split(" (")[0]),
        writer=auth.get(b["author"], b["author"]),
    )
search = [
    norm(
        " ".join(
            [b[k] for k in ("title", "original", "writer", "author")]
            + b["tags"]
            + [extras.get(str(b["id"]), {}).get("alias", "")]
        )
    )
    for b in books
]
SHOWCASE = os.environ.get("BM_SHOWCASE") == "1"
COOKIE = "bm_demo" if SHOWCASE else "bm"
dbpath = Path(
    os.environ.get(
        "BM_DB", ROOT / "runtime" / ("showcase.db" if SHOWCASE else "state.db")
    )
)
dbpath.parent.mkdir(exist_ok=True)


@contextmanager
def db(write=False):
    con = sqlite3.connect(dbpath, timeout=10)
    try:
        if write:
            con.execute("BEGIN IMMEDIATE")
        yield con
        con.commit()
    finally:
        con.close()


with db() as c:
    c.executescript("""
    PRAGMA journal_mode=WAL;
    CREATE TABLE IF NOT EXISTS sessions(sid TEXT PRIMARY KEY,rev INTEGER,state TEXT);
    CREATE TABLE IF NOT EXISTS events(sid TEXT,eid TEXT,action TEXT,prev TEXT,PRIMARY KEY(sid,eid));
    CREATE TABLE IF NOT EXISTS runs(id TEXT PRIMARY KEY,sid TEXT,rev INTEGER,created INTEGER,payload TEXT);
    CREATE INDEX IF NOT EXISTS history ON runs(sid,created);
    """)
    if not SHOWCASE:
        c.executescript(accounts.SCHEMA)
features = np.load(A / "features.npz")
genres = features["genres"].tolist()
popular = features["pop"]
order = (np.argsort(-popular, kind="stable") + 1).tolist()
ensure_matrix()
e = (
    Engine()
    if all(
        (A / f).exists()
        for f in ("policy.json", "co.npy", "validation.json", "tuning.json")
    )
    else None
)
version = (
    "BM-"
    + hashlib.sha256(
        (A / "policy.json").read_bytes()
        + (A / "stats.json").read_bytes()
        + (A / "tuning.json").read_bytes()
        + (A / "validation.json").read_bytes()
    ).hexdigest()[:8]
    if e
    else "fallback"
)
choice = load("validation")["selected"] if e else "Pop"
app = FastAPI(title="知阅 BookMind", openapi_url="/openapi.json" if SHOWCASE else None)
presentation = APIRouter()


@app.exception_handler(RequestValidationError)
async def bad_input(req, exc):
    return JSONResponse({"detail": "请检查输入是否完整"}, status_code=422)


def empty():
    return dict(marks={}, genres=[])


def normalize(state):
    """Read legacy single-action shelves and undo snapshots without a migration."""
    for m in state["marks"].values():
        action = m.get("action")
        m.setdefault("status", action if action in ("read", "want") else "")
        m.setdefault("rating", 0)
        m.setdefault("hidden", action == "hide")
        m.setdefault("favorite", True if action == "like" else None)
        m["liked"] = not m["hidden"] and (
            m["rating"] >= 4 if m["favorite"] is None else m["favorite"]
        )
    return state


def mark(state, key, action, rating=0):
    m = state["marks"].setdefault(key, {})
    normalize({"marks": {key: m}})
    if action in ("want", "read", "unstatus"):
        m["status"] = "" if action == "unstatus" else action
    elif action in ("like", "unlike"):
        m["favorite"] = action == "like"
    elif action in ("rate", "unrate"):
        m["rating"] = rating if action == "rate" else 0
        # A new high rating re-enables implicit likes after opting out.
        if m["favorite"] is False:
            m["favorite"] = None
    m["hidden"] = action == "hide"
    m["action"] = action
    normalize({"marks": {key: m}})
    if not any(m[k] for k in ("status", "liked", "rating", "hidden")):
        state["marks"].pop(key)


def read(con, req):
    user = None if SHOWCASE else accounts.identity(con, req)
    sid = user[0] if user else accounts.guest(req, COOKIE)
    row = con.execute("select rev,state from sessions where sid=?", (sid,)).fetchone()
    if not row:
        raise HTTPException(401, "会话已失效，请刷新")
    return sid, row[0], normalize(json.loads(row[1]))


def profile(rev, state):
    return dict(rev=rev, **state, books=[books[int(k) - 1] for k in state["marks"]])


def liked(state):
    return sorted(int(k) - 1 for k, v in state["marks"].items() if v["liked"])


@app.post("/api/sessions")
def session(req: Request, res: Response, reset: bool = False):
    accounts.check_origin(req)
    res.headers["Cache-Control"] = "no-store"
    with db(True) as c:
        user = None if SHOWCASE else accounts.identity(c, req)
        try:
            sid, rev, state = read(c, req)
        except HTTPException:
            if user:
                raise
            sid = None
        if reset and sid:
            accounts.guard(req, sid, rev if user else None)
            for t in ("events", "runs"):
                c.execute(f"delete from {t} where sid=?", (sid,))
            if user:
                state, rev = empty(), rev + 1
                c.execute(
                    "UPDATE sessions SET state=?,rev=? WHERE sid=?",
                    (json.dumps(state), rev, sid),
                )
            else:
                c.execute("DELETE FROM sessions WHERE sid=?", (sid,))
                sid = None
        if not sid:
            sid = uuid.uuid4().hex
            state, rev = empty(), 0
            c.execute(
                "insert into sessions values(?,?,?)", (sid, rev, json.dumps(state))
            )
        if not user:
            res.set_cookie(
                COOKIE,
                sid,
                httponly=True,
                secure=req.url.scheme == "https",
                samesite="strict",
                max_age=2592000,
            )
            if not SHOWCASE and accounts.LOGIN in req.cookies:
                res.delete_cookie(accounts.LOGIN)
    return dict(
        **profile(rev, state),
        genresAll=genres,
        available=e is not None,
        **(
            {"version": version}
            if SHOWCASE
            else {"username": user[1] if user else "", "key": accounts.key(sid)}
        ),
    )


class Event(BaseModel):
    action: Literal[
        "like",
        "want",
        "read",
        "hide",
        "remove",
        "rate",
        "seeds",
        "undo",
        "unlike",
        "unstatus",
        "unrate",
        "unhide",
    ]
    id: int = Field(default=1, ge=1, le=10000)
    rating: int = Field(default=3, ge=1, le=5)
    ids: list[int] = Field(default_factory=list, max_length=20)
    genres: list[str] = Field(default_factory=list, max_length=10)
    event_id: str = Field(min_length=1, max_length=80)
    rev: int


@app.post("/api/feedback")
def feedback(ev: Event, req: Request):
    accounts.check_origin(req)
    with db(True) as c:
        sid, rev, state = read(c, req)
        accounts.guard(req, sid)
        if c.execute(
            "select 1 from events where sid=? and eid=?", (sid, ev.event_id)
        ).fetchone():
            return profile(rev, state)
        if rev != ev.rev:
            raise HTTPException(409, "书架已更新，请刷新后重试")
        old = json.dumps(state)
        k = str(ev.id)
        if ev.action == "undo":
            row = c.execute(
                "select prev,action from events where sid=? order by rowid desc limit 1",
                (sid,),
            ).fetchone()
            if not row or row[1] == "undo":
                raise HTTPException(400, "没有可撤销的操作")
            state = normalize(json.loads(row[0]))
        elif ev.action == "seeds":
            if not all(1 <= i <= 10000 for i in ev.ids) or not set(ev.genres) <= set(
                genres
            ):
                raise HTTPException(422, "无效的书目或题材")
            state["genres"] = list(dict.fromkeys(ev.genres))
            for i in ev.ids:
                mark(state, str(i), "like")
        elif ev.action == "remove":
            state["marks"].pop(k, None)
        else:
            mark(state, k, ev.action, ev.rating)
        c.execute(
            "insert into events values(?,?,?,?)", (sid, ev.event_id, ev.action, old)
        )
        c.execute(
            "update sessions set rev=?,state=? where sid=?",
            (rev + 1, json.dumps(state), sid),
        )
        return profile(rev + 1, state)


@app.get("/api/books")
def library(
    q: str = Query("", max_length=120),
    genre: str = Query("", max_length=40),
    sort: Literal["popular", "rating", "year"] = "popular",
    page: int = Query(1, ge=1),
    size: int = Query(24, ge=1, le=60),
    ids: str = Query("", max_length=300),
):
    term = norm(q)
    pool = (
        [int(i) for i in ids.split(",") if i.isdecimal() and 1 <= int(i) <= 10000]
        if ids
        else order
    )
    found = [
        i
        for i in pool
        if (not genre or genre in books[i - 1]["tags"])
        and (not term or term in search[i - 1])
    ]
    if sort == "rating":
        found.sort(key=lambda i: books[i - 1]["rating"], reverse=True)
    elif sort == "year":
        found.sort(key=lambda i: int(books[i - 1]["year"] or -10000), reverse=True)
    elif term:
        found.sort(key=lambda i: norm(books[i - 1]["title"]) != term)
    return dict(
        total=len(found),
        items=[books[i - 1] for i in found[(page - 1) * size : page * size]],
    )


@app.get("/api/books/{book_id}")
def detail(book_id: int):
    if not 1 <= book_id <= 10000:
        raise HTTPException(404)
    sim = e.features @ e.features[book_id - 1] if e else popular.copy()
    sim[book_id - 1] = -1
    return dict(
        **books[book_id - 1],
        **{
            k: v
            for k, v in extras.get(str(book_id), {}).items()
            if k in ("alias", "intro", "summary", "pages")
        },
        **({"likes": int(popular[book_id - 1])} if SHOWCASE else {}),
        similar=[books[i] for i in top(sim, 4)],
    )


def recommend(req, modes, count):
    start = time.perf_counter()
    with db() as c:
        sid, rev, state = read(c, req)
    seeds = liked(state)
    exclude = [int(k) - 1 for k in state["marks"]]
    results = []
    for mode in modes:
        if e:
            result = e.rank(seeds, exclude, state["genres"], mode, count)
        else:
            result = dict(
                mode="popular",
                weight=0,
                agreement=0,
                group="",
                items=[
                    dict(id=i, source="popular") for i in order if i - 1 not in exclude
                ][:count],
            )
        for item in result["items"]:
            item.update(books[item["id"] - 1])
            if item.get("seed"):
                item["seedName"] = books[item["seed"] - 1]["title"]
        results.append(result)
    if not SHOWCASE:
        # Readers need the books and a human explanation, not scoring internals.
        public = []
        for result in results:
            items = []
            for item in result["items"]:
                fields = (
                    "id",
                    "title",
                    "writer",
                    "author",
                    "original",
                    "cover",
                    "year",
                    "tags",
                    "rating",
                    "source",
                    "seedName",
                    "sameAuthor",
                    "genre",
                )
                items.append({key: item[key] for key in fields if key in item})
            public.append({"items": items})
        return {"rev": rev, "results": public}
    rid = uuid.uuid4().hex
    payload = dict(
        requestId=rid,
        rev=rev,
        version=version,
        results=results,
        seedIds=[i + 1 for i in seeds],
        excluded=[i + 1 for i in exclude],
        genres=state["genres"],
        ms=round((time.perf_counter() - start) * 1000, 2),
    )
    with db(True) as c:
        c.execute(
            "insert into runs values(?,?,?,?,?)",
            (rid, sid, rev, time.time_ns(), json.dumps(payload, ensure_ascii=False)),
        )
        c.execute(
            "delete from runs where sid=? and id not in (select id from runs where sid=? order by created desc limit 50)",
            (sid, sid),
        )
    return payload


MODES = {
    "ItemCF": "cf",
    "Fixed": "fixed",
    "N": "n",
    "NH": "nh",
    "Adaptive": "adaptive",
    "Content": "content",
    "NoShrink": "NoShrink",
    "Count": "Count",
    "Global": "Global",
    "ByCount": "ByCount",
    "BySupport": "BySupport",
}
explore = load("validation").get("explore", "NoShrink") if e else "Pop"


def mode_for(name):
    if not e:
        return "cf"
    return MODES[name]


@app.get("/api/recommendations")
def rec(
    req: Request,
    k: int = Query(10, ge=1, le=40),
    goal: Literal["precision", "explore"] = "precision",
):
    return recommend(req, [mode_for(choice if goal == "precision" else explore)], k)


@presentation.post("/api/compare")
def compare(req: Request):
    return recommend(req, [mode_for(explore), "adaptive", mode_for(choice)], 10)


@presentation.get("/api/snapshots/{rid}")
def snapshot(rid: str, req: Request):
    with db() as c:
        sid, *_ = read(c, req)
        row = c.execute(
            "select payload from runs where id=? and sid=?", (rid, sid)
        ).fetchone()
        if not row:
            raise HTTPException(404)
        return json.loads(row[0])


@app.get("/api/health")
def health():
    if not SHOWCASE:
        return {"books": len(books), "ready": e is not None}
    return dict(
        books=len(books),
        version=version,
        selected=choice,
        explore=explore,
        ready=e is not None,
    )


@presentation.get("/api/experiments")
def experiments():
    return {
        f: load(f)
        for f in [
            "stats",
            "cold",
            "warm",
            "validation",
            "policy",
            "performance",
            "tuning",
        ]
        if (A / (f + ".json")).is_file()
    }


@presentation.get("/audit.json")
def audit():
    return FileResponse(A / "audit.json", media_type="application/json")


if SHOWCASE:
    app.include_router(presentation)
else:
    app.include_router(accounts.router(db, COOKIE, normalize))

app.mount(
    "/covers", StaticFiles(directory=A / "covers", check_dir=False), name="covers"
)

app.mount(
    "/",
    StaticFiles(
        directory=ROOT / "web" / ("showcase" if SHOWCASE else "dist"),
        html=True,
        check_dir=False,
    ),
    name="web",
)
