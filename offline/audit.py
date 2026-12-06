"""Replay the saved cold-start rankings against held-out positives. No training."""

import json

import numpy as np

from api.names import ZH
from engine import A, Engine, top, weight

ROOT = A.parent
winner = json.loads((A / "validation.json").read_text())["selected"]
models = list(dict.fromkeys(["ItemCF", "NoShrink", "Fixed", "Adaptive", winner]))
ks = [1, 3, 10]


def check(ok, msg):
    if not ok:
        raise ValueError(msg)


def run():
    matrix = np.load(A / "matrix.npz")
    ranks = np.load(A / "paired.npz")
    report = json.loads((A / "cold.json").read_text())
    books = json.loads((A / "books.json").read_text(encoding="utf8"))
    engine = Engine()
    discount = 1 / np.log2(np.arange(2, 12))
    ptr, idx = matrix["indptr"], matrix["indices"]
    splits = np.concatenate([matrix[x] for x in ["base", "learn", "valid", "test"]])
    check(np.array_equal(np.sort(splits), np.arange(1, len(ptr) - 1)), "user split")
    scores = {m: [] for m in models}
    cov = {m: [] for m in models}
    cases = {}
    total = 0

    def book(i):
        return {"id": int(i) + 1, "title": ZH.get(int(i) + 1, books[i]["original"])}

    for seed in report["seeds"]:
        rng = np.random.default_rng(seed)
        rows = [rng.permutation(idx[ptr[u] : ptr[u + 1]]) for u in matrix["test"]]
        rows = [r for r in rows if len(r) >= 15]
        pool = np.stack([v[:10] for v in rows])
        n = len(rows)
        truth = np.zeros((n, len(books)), dtype=bool)
        for i, v in enumerate(rows):
            truth[i, v[10:]] = True
        counts = truth.sum(1)
        ideal = discount.cumsum()[np.minimum(10, counts) - 1]
        for k in ks:
            lists = {}
            for m in models:
                key = f"{seed}_{k}_{m}"
                raw = ranks[key]
                ids = raw[:, 4:].astype(int)
                check(ids.shape == (n, 10) and np.array_equal(ids, raw[:, 4:]), key)
                check(ids.min() >= 0 and ids.max() < len(books), key)
                check(
                    (np.diff(np.sort(ids, axis=1), axis=1) > 0).all(),
                    key + " duplicate",
                )
                check(
                    not (ids[:, :, None] == pool[:, None, :]).any(),
                    key + " leaked pool",
                )
                hit = truth[np.arange(n)[:, None], ids]
                ndcg = (hit @ discount) / ideal
                recall = hit.sum(1) / counts
                np.testing.assert_allclose(raw[:, :2], np.c_[ndcg, recall], atol=1e-7)
                coverage = np.unique(ids).size / len(books)
                ref = next(
                    v
                    for v in report["bySeed"][report["seeds"].index(seed)]
                    if v["model"] == m and v["k"] == k
                )
                np.testing.assert_allclose(
                    [ndcg.mean(), recall.mean(), coverage],
                    [ref[x] for x in ("ndcg", "recall", "coverage")],
                    atol=1e-7,
                )
                scores[m].append(ndcg)
                cov[m].append(coverage)
                lists[m] = ids
                total += n
            if seed != 42:
                continue
            delta = scores[winner][-1] - scores["Adaptive"][-1]
            cases[k] = []
            for sign in [1, -1]:
                candidates = np.flatnonzero(sign * delta >= 0.05)
                # Prefer readable examples with translated titles, then the first row.
                i = int(
                    max(
                        candidates,
                        key=lambda j: sum(
                            int(b) + 1 in ZH
                            for b in np.r_[
                                pool[j, :k], lists[winner][j], lists["Adaptive"][j]
                            ]
                        ),
                    )
                )
                visible = pool[i, :k]
                a, b, groups, *_ = engine.signals(visible)
                a[pool[i]] = b[pool[i]] = -1
                example = {
                    "row": i + 1,
                    "likes": list(map(book, visible)),
                    "hidden": int(counts[i]),
                    "methods": [],
                }
                for m in ["Adaptive", winner]:
                    if m == "Adaptive":
                        w = weight(engine.policy, groups)
                    elif m in ("Global", "ByCount", "BySupport"):
                        par = engine.params(visible, m)
                        w = par["w"]
                        a = engine.adjusted(visible, None, par)[0]
                        a[pool[i]] = -1
                    else:
                        raise ValueError(
                            "Adapt case comparison to newly selected baseline"
                        )
                    items = lists[m][i]
                    np.testing.assert_array_equal(top(a * w + b * (1 - w)), items)
                    example["methods"].append(
                        {
                            "weight": w,
                            "ndcg": float(scores[m][-1][i]),
                            "items": [
                                dict(**book(j), hit=bool(truth[i, j])) for j in items
                            ],
                        }
                    )
                cases[k].append(example)
    summary = {}
    avg = {m: np.mean(scores[m], axis=0) for m in models}
    for m in models:
        summary[m] = {"ndcg": float(avg[m].mean()), "coverage": float(np.mean(cov[m]))}
        if m == winner:
            continue
        diff = avg[winner] - avg[m]
        rng = np.random.default_rng(290)
        reps = [rng.choice(diff, n).mean() for _ in range(1000)]
        summary[m].update(
            delta=float(diff.mean()),
            ci=np.quantile(reps, [0.025, 0.975]).tolist(),
            better=int((diff > 1e-12).sum()),
            worse=int((diff < -1e-12).sum()),
            equal=int((np.abs(diff) <= 1e-12).sum()),
        )
    payload = {
        "users": n,
        "total": total,
        "seeds": report["seeds"],
        "summary": summary,
        "selected": winner,
        "cases": cases,
    }
    out = json.dumps(payload, ensure_ascii=False, indent=2)
    (A / "audit.json").write_text(out, encoding="utf8")
    print(n, total, summary)


if __name__ == "__main__":
    run()
