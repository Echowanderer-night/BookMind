"""Shared by the online service and the disjoint-user evaluation. Internal IDs start at 0."""

import gzip
import hashlib
import json
import tempfile
import sys
from pathlib import Path

import numpy as np

A = (
    Path(sys.executable) if getattr(sys, "frozen", False) else Path(__file__)
).resolve().parent / "artifacts"


def ensure_matrix():
    """Restore the reference matrix once. Never overwrite a retrained matrix."""
    target = A / "co.npy"
    archive = A / "co.npy.gz"
    if target.exists() or not archive.is_file():
        return target
    digest = hashlib.sha256()
    with tempfile.NamedTemporaryFile(dir=A, suffix=".next", delete=False) as sink:
        temp = Path(sink.name)
    try:
        with gzip.open(archive, "rb") as source, temp.open("wb") as sink:
            while chunk := source.read(1024 * 1024):
                digest.update(chunk)
                sink.write(chunk)
        if (
            digest.hexdigest()
            != "8e30a844e327b3f3a58d75a9f39a98c37ccc8de69b371effacfc49b651225045"
        ):
            raise ValueError(
                "Unexpected co.npy checksum. Restore artifacts/co.npy.gz from Git."
            )
        if not target.exists():
            try:
                temp.replace(target)
            except PermissionError:
                if not target.exists():
                    raise
    finally:
        temp.unlink(missing_ok=True)
    return target


def top(s, k=10):
    border = np.partition(s, -k)[-k]
    high = np.flatnonzero(s > border)
    items = np.r_[high, np.flatnonzero(s == border)[: k - len(high)]]
    return items[np.argsort(-s[items], kind="stable")]


def keys(n, h, j, cuts):
    a = "1" if n == 1 else "2-4" if n <= 4 else "5+"
    b = a + "/" + str(int(np.searchsorted(cuts, h)))
    return ["all", a, b, b + "/" + str(int(j >= 0.1))]


def weight(policy, keyset, level=3):
    for key in reversed(keyset[: level + 1]):
        if key in policy:
            return policy[key]["w"]
    return 1.0


class Engine:
    def __init__(self):
        x = np.load(A / "features.npz")
        self.pop = x["pop"]
        self.features = x["features"]
        self.authors = x["authors"]
        self.genres = x["genres"].tolist()
        self.cuts = np.quantile(np.log1p(self.pop), [0.5, 0.8]).tolist()
        self.head = np.zeros(len(self.pop), bool)
        self.head[top(self.pop, len(self.pop) // 5)] = True
        self.co = np.load(ensure_matrix(), mmap_mode="r")
        self.policy = (
            json.loads((A / "policy.json").read_text())
            if (A / "policy.json").exists()
            else {}
        )

        self.tuning = (
            json.loads((A / "tuning.json").read_text())
            if (A / "tuning.json").exists()
            else {}
        )
        self.denominators = {}

    def params(self, ids, model):
        h = float(np.log1p(self.pop[ids]).mean())
        routes = keys(len(ids), h, 0, self.cuts)
        depth = {"Global": 0, "ByCount": 1, "BySupport": 2}[model]
        group = next(g for g in reversed(routes[: depth + 1]) if g in self.tuning)
        return dict(self.tuning[group], group=group)

    def adjusted(self, ids, exclude, p):
        # Asymmetric normalization assigns different roles to input and candidate books.
        ids = np.asarray(ids, dtype=int)
        c = self.co[ids].astype("f")
        if p["shrink"]:
            c *= c / (c + p["shrink"])
        beta = p["beta"]
        if beta not in self.denominators:
            self.denominators[beta] = np.maximum(self.pop, 1) ** beta
        cf = c / (np.maximum(self.pop[ids, None], 1) ** p["alpha"])
        a = cf.sum(0) / self.denominators[beta]
        a[ids] = 0
        if exclude is not None:
            a[exclude] = 0
        a /= max(a.max(), 1e-8)
        return a, cf

    def signals(self, ids, exclude=None, shrink=10):
        ids = np.asarray(ids, dtype=int)
        c = self.co[ids].astype("f")
        cf = c / np.sqrt(np.maximum(self.pop[ids, None] * self.pop, 1))
        plain = cf.sum(0)
        cf *= c / np.maximum(c + shrink, 1)
        a = cf.sum(0)
        raw = 0.75 * (self.features[ids] @ self.features.T) + 0.25 * (
            self.authors[ids, None] == self.authors
        ).astype("f")
        b = raw.sum(0)
        for v in (a, b, plain):
            v[ids] = 0
            if exclude is not None:
                v[exclude] = 0
            v /= max(v.max(), 1e-8)
        pa, pb = top(a, 20), top(b, 20)
        sa, sb = set(pa[a[pa] > 0]), set(pb[b[pb] > 0])
        j = len(sa & sb) / max(1, len(sa | sb))
        h = float(np.log1p(self.pop[ids]).mean())
        return a, b, keys(len(ids), h, j, self.cuts), j, cf, raw, plain

    def rank(self, ids, exclude, genres, mode="adaptive", count=10):
        exclude = list(set(exclude) | set(ids))
        param = None
        if ids:
            a, b, ks, j, cf, raw, _ = self.signals(
                ids, exclude, 0 if mode == "NoShrink" else 10
            )
            if mode in ("ByCount", "BySupport", "Global"):
                param = self.params(ids, mode)
                a, cf = self.adjusted(ids, exclude, param)
                w = param["w"]
                ks = [param["group"]]
                pa, pb = top(a, 20), top(b, 20)
                sa, sb = set(pa[a[pa] > 0]), set(pb[b[pb] > 0])
                j = len(sa & sb) / max(1, len(sa | sb))
            else:
                w = {
                    "NoShrink": 1.0,
                    "Count": len(ids) / (len(ids) + 3),
                    "adaptive": weight(self.policy, ks),
                    "n": weight(self.policy, ks, 1),
                    "nh": weight(self.policy, ks, 2),
                    "fixed": weight(self.policy, ks, 0),
                    "cf": 1.0,
                    "content": 0.0,
                }[mode]
            if not a.any():
                w = 0.0
            if not b.any():
                w = 1.0
            s = w * a + (1 - w) * b
        else:
            w, j, ks = 0.0, 0.0, []
            s = (
                self.features[:, [self.genres.index(g) for g in genres]].sum(1)
                if genres
                else self.pop.copy()
            )
            mode = "genre" if genres else "popular"
        s[exclude] = -np.inf
        items = []
        for i in top(s, count):
            if s[i] <= 0:
                break
            item = dict(id=int(i) + 1, score=round(float(s[i]), 5), source=mode)
            if ids:
                isc = w * a[i] >= (1 - w) * b[i]
                src = ids[int(np.argmax((cf if isc else raw)[:, i]))]
                shared = self.features[src] * self.features[i]
                item.update(
                    source="cf" if isc else "content",
                    seed=src + 1,
                    common=int(self.co[src, i]),
                    genre=self.genres[int(shared.argmax())] if shared.max() > 0 else "",
                    sameAuthor=bool(self.authors[src] == self.authors[i]),
                    cf=round(float(w * a[i]), 5),
                    content=round(float((1 - w) * b[i]), 5),
                )
            items.append(item)
        if len(items) < count:
            pop = self.pop.copy()
            pop[exclude + [x["id"] - 1 for x in items]] = -np.inf
            items.extend(
                dict(id=int(i) + 1, source="popular", score=float(pop[i]))
                for i in top(pop, count - len(items))
                if np.isfinite(pop[i])
            )
        return dict(
            mode=mode,
            parameters=param,
            weight=w,
            agreement=round(j, 4),
            group=ks[-1] if ks else "",
            items=items,
        )
