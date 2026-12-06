"""Run as python -m offline.cold. No test labels are used for fitting or selection."""

import os

os.environ["OPENBLAS_NUM_THREADS"] = "1"
os.environ["MKL_NUM_THREADS"] = "1"
import json
import time
from collections import defaultdict

import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer

from engine import A, Engine, top, weight

start = time.time()
e = Engine()
M = np.load(A / "matrix.npz")
ptr, idx = M["indptr"], M["indices"]
grid = [0, 0.25, 0.5, 0.65, 0.75, 0.8, 0.85, 0.9, 0.95, 1]
disc = 1 / np.log2(np.arange(2, 12))
seeds = [42, 2026, 3407]


def dump(f, obj):
    (A / f).write_text(json.dumps(obj, ensure_ascii=False, indent=2), encoding="utf8")


def examples(part, seed, sparse=False):
    rng = np.random.default_rng(seed)
    for u in M[part]:
        books = rng.permutation(idx[ptr[u] : ptr[u + 1]])
        if sparse:
            if not 2 <= len(books) < 15:
                continue
        elif len(books) < 15:
            continue
        for n in [1, 3] if sparse else [1, 3, 10]:
            if n >= len(books):
                continue
            pool = books[: n if sparse else 10]
            truth = books[len(pool) :]
            visible = books[:n]
            a, b, ks, j, _, __, plain = e.signals(visible)
            # Seal scores first. Mask all ten pool members only for final evaluation.
            a[pool] = b[pool] = plain[pool] = -1
            rel = np.zeros(len(e.pop), bool)
            rel[truth] = True
            yield n, visible, pool, a, b, ks, plain, rel, len(truth)


def learn():
    sums = defaultdict(lambda: np.zeros((len(grid), 3)))
    for n, vis, pool, a, b, ks, _, rel, nrel in examples("learn", 42):
        ideal = disc[:nrel].sum()
        arr = []
        for w in grid:
            rank = top(a * w + b * (1 - w))
            arr.append([1, rel[rank] @ disc / ideal, 1 - e.head[rank].mean()])
        for key in ks:
            sums[key] += arr
    policy = {}
    for key, x in sums.items():
        if x[0, 0] < 100:
            continue
        pick = max(
            (v for v in range(len(grid)) if x[v, 1] >= 0.97 * x[-1, 1]),
            key=lambda v: (x[v, 2], x[v, 1], grid[v]),
        )
        policy[key] = dict(
            w=grid[pick],
            samples=int(x[0, 0]),
            ndcg=float(x[pick, 1] / x[0, 0]),
            tail=float(x[pick, 2] / x[0, 0]),
        )
    return policy


def stats(rows):
    result = []
    for (n, name), x in rows.items():
        a = np.array(x, dtype=float)
        result.append(
            dict(
                k=n,
                model=name,
                users=len(x),
                ndcg=a[:, 0].mean(),
                recall=a[:, 1].mean(),
                tail=a[:, 2].mean(),
                diversity=a[:, 3].mean(),
                coverage=np.unique(a[:, 4:]).size / len(e.pop),
            )
        )
    return result


def evaluate(part, seed, policy, sparse=False):
    rows = defaultdict(list)
    for n, vis, pool, a, b, ks, plain, rel, nrel in examples(part, seed, sparse):
        ideal = disc[:nrel].sum()
        pop = e.pop.copy()
        pop[pool] = -1
        picks = {"Pop": pop, "Content": b, "ItemCF": a, "NoShrink": plain}
        weights = {
            "Fixed": weight(policy, ks, 0),
            "Count": n / (n + 3),
            "N": weight(policy, ks, 1),
            "NH": weight(policy, ks, 2),
            "Adaptive": weight(policy, ks),
        }
        if part == "test":
            title = np.asarray(titles[vis].sum(0)).ravel()
            alt = titles @ title
            alt[vis] = 0
            alt /= max(1e-9, alt.max())
            alt[pool] = -1
            w = weights["Adaptive"]
            picks["TitleAuthor"] = a * w + alt * (1 - w)
        for name, w in weights.items():
            picks[name] = a * w + b * (1 - w)
        for name, s in picks.items():
            rank = top(s)
            hits = rel[rank]
            # For unit vectors, sum of pairwise inner products follows from the norm of their sum.
            total = e.features[rank].sum(0)
            div = 1 - (total @ total - 10) / 90
            rows[n, name].append(
                [
                    hits @ disc / ideal,
                    hits.sum() / nrel,
                    1 - e.head[rank].mean(),
                    div,
                    *rank,
                ]
            )
    print(part, seed, sparse, round(time.time() - start, 2), flush=True)
    return rows


def average(runs):
    sets = [stats(r) for r in runs]
    for s in sets[1:]:
        assert [(r["k"], r["model"], r["users"]) for r in s] == [
            (r["k"], r["model"], r["users"]) for r in sets[0]
        ]
    return [
        dict(
            a,
            **{
                key: float(np.mean([s[i][key] for s in sets]))
                for key in ["ndcg", "coverage", "diversity", "recall", "tail"]
            },
        )
        for i, a in enumerate(sets[0])
    ]


def paired(runs, k, ref):
    rng = np.random.default_rng(290)

    def arr(model):
        return np.array([r[k, model] for r in runs])

    a, b = arr("Adaptive"), arr(ref)
    diff = (a[:, :, 0] - b[:, :, 0]).mean(0)
    ix = rng.integers(0, len(diff), size=(1000, len(diff)))
    result = dict(
        k=k,
        ref=ref,
        delta=diff.mean(),
        ci=np.quantile(diff[ix].mean(1), [0.025, 0.975]).tolist(),
    )
    if ref == "Fixed":

        def cov(z, j):
            return np.mean(
                [
                    np.count_nonzero(np.bincount(t[j].ravel(), minlength=10000)) / 10000
                    for t in z
                ]
            )

        x, y = a[:, :, 4:].astype(int), b[:, :, 4:].astype(int)
        result["coverageCI"] = np.quantile(
            [cov(x, j) - cov(y, j) for j in ix], [0.025, 0.975]
        ).tolist()
    return result


if __name__ == "__main__":
    policy = learn()
    print("Learning complete", policy, flush=True)
    valid = stats(evaluate("valid", 42, policy))

    # Baseline stage only. offline.selection ranks the full set after joint fitting.
    candidates = {r["model"] for r in valid}
    chosen = max(
        sorted(candidates),
        key=lambda name: np.mean([r["ndcg"] for r in valid if r["model"] == name]),
    )
    dump("policy.json", policy)
    dump("validation.json", dict(valid=valid, selected=chosen, cuts=e.cuts))
    titles = TfidfVectorizer(dtype=np.float32, strip_accents="unicode").fit_transform(
        [
            x["original"] + " " + x["author"]
            for x in json.loads((A / "books.json").read_text(encoding="utf8"))
        ]
    )
    runs = [evaluate("test", s, policy) for s in seeds]
    small = [evaluate("test", s, policy, True) for s in seeds]
    dump(
        "cold.json",
        dict(
            seeds=seeds,
            selected=chosen,
            results=average(runs),
            sparse=average(small),
            bySeed=[stats(r) for r in runs],
            bootstrap=[
                paired(runs, k, ref) for k in [1, 3, 10] for ref in ["Fixed", "ItemCF"]
            ],
            seconds=time.time() - start,
        ),
    )
    np.savez_compressed(
        A / "paired.npz",
        **{
            f"{s}_{k}_{m}": np.array(x, dtype="f")
            for s, r in zip(seeds, runs)
            for (k, m), x in r.items()
            if m in ["Adaptive", "Fixed", "ItemCF"]
        },
    )
    print("Finished", chosen, flush=True)
