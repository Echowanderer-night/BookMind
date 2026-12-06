import os
import tempfile
from pathlib import Path
from unittest.mock import patch
from uuid import uuid4

import numpy as np
from fastapi.testclient import TestClient

from engine import A, top, weight

tmp = tempfile.TemporaryDirectory()
os.environ["BM_SHOWCASE"] = "1"
os.environ["BM_DB"] = str(Path(tmp.name) / "test.db")
from api.main import app, e, load


def client():
    c = TestClient(app)
    assert c.post("/api/sessions").status_code == 200
    return c


def event(c, action, rev, **kwargs):
    return c.post(
        "/api/feedback",
        json=dict(action=action, rev=rev, event_id=uuid4().hex, **kwargs),
    )


def test_splits():
    m = np.load(A / "matrix.npz")
    u = np.concatenate([m[k] for k in ["base", "learn", "valid", "test"]])
    assert len(set(u)) == len(u) == 53424
    assert np.array_equal(np.diag(e.co), e.pop)
    assert (e.pop > 0).all() and len(e.head) == 10000


def test_manual():
    m = np.load(A / "matrix.npz")
    p, i = m["indptr"], m["indices"]
    c = sum({2675, 7119}.issubset(set(i[p[u] : p[u + 1]])) for u in m["base"])
    assert c == int(e.co[2675, 7119]) == 76
    a, b, keys, j, cf, raw, _ = e.signals([2675])
    assert (
        abs(cf[0, 7119] - c / np.sqrt(e.pop[2675] * e.pop[7119]) * c / (c + 10)) < 1e-6
    )
    assert 0 <= j <= 1 and 0 <= weight(e.policy, keys) <= 1


def test_ties():
    assert top(np.array([2, 2, 2, 6, 1]), 3).tolist() == [3, 0, 1]
    assert weight({"all": {"w": 0.5}}, ["all", "absent"]) == 0.5


def test_empty_and_genre():
    c = client()
    assert c.get("/api/recommendations").json()["results"][0]["mode"] == "popular"
    event(c, "seeds", 0, genres=["科幻"])
    assert c.get("/api/recommendations").json()["results"][0]["mode"] == "genre"
    assert e.rank([1], list(range(10000)), [])["items"] == []


def test_isolated_snapshot_and_reset():
    c, d = client(), client()
    event(c, "like", 0, id=2676)
    r = c.post("/api/compare").json()
    assert r["results"][2]["items"][0]["id"] == 141 and r["seedIds"] == [2676]
    path = "/api/snapshots/" + r["requestId"]
    assert c.get(path).json() == r
    assert d.get(path).status_code == 404
    assert d.post("/api/compare").json()["seedIds"] == []
    assert c.post("/api/sessions?reset=true").json()["rev"] == 0
    assert c.get(path).status_code == 404


def test_idempotent_and_conflict():
    c = client()
    ev = dict(action="like", id=7, event_id="repeat", rev=0)
    assert (
        c.post("/api/feedback", json=ev).json()
        == c.post("/api/feedback", json=ev).json()
    )
    assert event(c, "read", 0, id=4).status_code == 409
    assert event(c, "seeds", 1, ids=[0]).status_code == 422
    assert event(c, "rate", 1, id=7, rating=6).status_code == 422
    assert event(c, "seeds", 1, genres=["unknown"]).status_code == 422


def test_search():
    c = client()
    for q in ["三体", "刘慈欣", "Three Body Problem"]:
        assert 2676 in [
            b["id"] for b in c.get("/api/books", params={"q": q}).json()["items"]
        ]
    assert c.get("/api/books/2676").json()["title"] == "三体"
    assert c.get("/api/books/10001").status_code == 404


def test_rating_and_undo():
    c = client()
    event(c, "rate", 0, id=2676, rating=5)
    x = c.post("/api/compare").json()
    event(c, "hide", 1, id=7120)
    assert 7120 not in [
        r["id"] for r in c.get("/api/recommendations").json()["results"][0]["items"]
    ]
    event(c, "undo", 2)
    assert x["results"] == c.post("/api/compare").json()["results"]
    event(c, "rate", 3, id=2676, rating=1)
    assert not c.get("/api/recommendations").json()["seedIds"]


def test_parity_20_snapshots():
    rng = np.random.default_rng(2026)
    for n in range(1, 21):
        c = client()
        ids = sorted(rng.choice(10000, n, replace=False).tolist())
        event(c, "seeds", 0, ids=[i + 1 for i in ids])
        data = c.post("/api/compare").json()
        a, b, keys, _, _, _, plain = e.signals(ids)
        assert [v["mode"] for v in data["results"]] == [
            "NoShrink",
            "adaptive",
            "ByCount",
        ]
        group = "1" if n == 1 else "2-4" if n <= 4 else "5+"
        p = e.tuning[group]
        c = e.co[ids].astype("f")
        if p["shrink"]:
            c *= c / (c + p["shrink"])
        adjusted = (c / np.maximum(e.pop[ids, None], 1) ** p["alpha"]).sum(
            0
        ) / np.maximum(e.pop, 1) ** p["beta"]
        adjusted[ids] = 0
        adjusted /= adjusted.max()
        for r, signal, w in zip(
            data["results"], [plain, a, adjusted], [1, weight(e.policy, keys), p["w"]]
        ):
            scores = signal * w + b * (1 - w)
            scores[ids] = -np.inf
            expected = np.argsort(-scores, kind="stable")[:10] + 1
            assert expected.tolist() == [x["id"] for x in r["items"]]
            assert all(
                abs(x["cf"] + x["content"] - x["score"]) < 0.00003 for x in r["items"]
            )


def test_fallback():
    with patch("api.main.e", None):
        c = client()
        assert not c.get("/api/health").json()["ready"]
        assert len(c.get("/api/recommendations").json()["results"][0]["items"]) == 10


def test_independent_metric_audit():
    d = load("cold")
    raw = np.load(A / "paired.npz")
    for row in d["results"]:
        if row["model"] not in [
            "Fixed",
            "ItemCF",
            "Adaptive",
            "Global",
            "ByCount",
            "BySupport",
            "NoShrink",
        ]:
            continue
        mats = [raw[f"{s}_{row['k']}_{row['model']}"] for s in d["seeds"]]
        assert abs(np.mean([m[:, 0].mean() for m in mats]) - row["ndcg"]) < 1e-6
        assert (
            abs(
                np.mean([len(np.unique(m[:, 4:])) / 10000 for m in mats])
                - row["coverage"]
            )
            < 1e-6
        )
    runs = load("warm")["runs"]
    assert len(runs) == 8
    for r in runs[2:]:
        assert r["bestEpoch"] == np.argmax([v["valid"] for v in r["curve"]]) + 1
        assert r["curve"][-1]["loss"] < r["curve"][0]["loss"]


def test_validation_winner_and_live_goals():
    v = load("validation")
    board = v["leaderboard"]
    assert len(board) == 12 and len(set(r["model"] for r in board)) == 12
    for row in board:
        assert (
            abs(
                row["ndcg"]
                - np.mean([x["ndcg"] for x in v["valid"] if x["model"] == row["model"]])
            )
            < 1e-9
        )
    assert (
        v["selected"]
        == max(board, key=lambda x: x["ndcg"])["model"]
        == load("cold")["selected"]
    )
    floor = 0.97 * next(x["ndcg"] for x in board if x["model"] == "ItemCF")
    assert (
        v["explore"]
        == max((x for x in board if x["ndcg"] >= floor), key=lambda x: x["coverage"])[
            "model"
        ]
    )
    c = client()
    for rev, item in enumerate([2676, 126, 141, 8, 9]):
        event(c, "like", rev, id=item)
        comparison = c.post("/api/compare").json()["results"]
        assert c.get("/api/recommendations").json()["results"][0] == comparison[2]
        assert (
            c.get("/api/recommendations?goal=explore").json()["results"][0]
            == comparison[0]
        )
    assert c.get("/api/recommendations?goal=invalid").status_code == 422


def test_frozen_ranks_match_engine():
    m = np.load(A / "matrix.npz")
    ranks = np.load(A / "paired.npz")
    rng = np.random.default_rng(42)
    row = 0
    for user in m["test"]:
        books = rng.permutation(m["indices"][m["indptr"][user] : m["indptr"][user + 1]])
        if len(books) < 15:
            continue
        for k in [1, 3, 10]:
            # Apply the offline evaluation mask to the ranking only after scoring.
            ranked = e.rank(
                books[:k].tolist(), [], [], load("validation")["selected"], 20
            )
            actual = [
                item["id"] - 1
                for item in ranked["items"]
                if item["id"] - 1 not in books[:10]
            ][:10]
            assert actual == ranks[f"42_{k}_ByCount"][row, 4:].tolist()
        row += 1
        if row == 40:
            break
    assert row == 40


def test_reader_independent_marks():
    c = client()

    def step(action, rev, **args):
        resp = event(c, action, rev, id=2676, **args)
        assert resp.status_code == 200
        return resp.json()["marks"].get("2676")

    step("rate", 0, rating=5)
    step("want", 1)
    m = step("read", 2)
    assert m["rating"] == 5 and m["liked"] and m["status"] == "read"
    assert not step("unlike", 3)["liked"]
    assert not c.get("/api/recommendations").json()["seedIds"]
    m = step("seeds", 4, ids=[2676])
    assert m["rating"] == 5 and m["liked"] and m["status"] == "read"
    assert step("hide", 5)["hidden"]
    assert not c.get("/api/recommendations").json()["seedIds"]
    assert step("unhide", 6)["liked"]
    assert step("undo", 7)["hidden"]
    step("unhide", 8)
    assert step("unrate", 9)["liked"]
    assert step("unstatus", 10)["status"] == ""
    assert step("unlike", 11) is None


def test_legacy_marks():
    from api.main import normalize

    m = normalize(
        {
            "marks": {
                "1": {"action": "like"},
                "2": {"action": "read"},
                "3": {"action": "rate", "rating": 5},
                "4": {"action": "hide"},
            }
        }
    )["marks"]
    assert (
        m["1"]["liked"]
        and m["2"]["status"] == "read"
        and m["3"]["liked"]
        and m["4"]["hidden"]
    )


def test_sorted_catalog():
    c = client()
    for key in ["rating", "year"]:
        items = [
            b
            for page in (1, 2)
            for b in c.get(
                "/api/books", params=dict(genre="科幻", sort=key, page=page)
            ).json()["items"]
        ]
        assert len({b["id"] for b in items}) == 48
        assert all("科幻" in b["tags"] for b in items)
        vals = [float(b[key]) for b in items]
        assert vals == sorted(vals, reverse=True)
    assert c.get("/api/books?sort=invalid").status_code == 422
