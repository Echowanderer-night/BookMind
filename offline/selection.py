"""Compare frozen policies with common held-out pools. Store exact serving rankings."""

from collections import defaultdict

from offline.optimize import (
    DISC,
    GRID,
    A,
    Engine,
    M,
    json,
    log,
    np,
    records,
    remove_holdout,
    save,
    top,
)

variants = ["Global", "ByCount", "BySupport"]
baselines = [
    "Pop",
    "Content",
    "ItemCF",
    "NoShrink",
    "Fixed",
    "Count",
    "N",
    "NH",
    "Adaptive",
]


def read(f):
    return json.loads((A / (f + ".json")).read_text(encoding="utf8"))


def evaluate(e, users, seed, models, sparse=False):
    data = defaultdict(list)
    rel = np.zeros(len(e.pop), bool)
    for books in records(users, seed, sparse):
        for k in [1, 3] if sparse else [1, 3, 10]:
            if k >= len(books):
                continue
            pool = books[: k if sparse else 10]
            ids = books[:k]
            truth = books[len(pool) :]
            rel.fill(False)
            rel[truth] = True
            ideal = DISC[: len(truth)].sum()
            raw = e.features[ids] @ e.features.T
            b = (
                0.75 * raw + 0.25 * (e.authors[ids, None] == e.authors).astype("f")
            ).sum(0)
            b[ids] = 0
            b /= max(b.max(), 1e-8)
            cache = {}
            for m in models:
                if m in variants:
                    p = e.params(ids, m)
                    key = (p["alpha"], p["beta"], p["shrink"], p["w"])
                    if key not in cache:
                        a = e.adjusted(ids, None, p)[0]
                        s = p["w"] * a + (1 - p["w"]) * b
                        s[pool] = -1
                        cache[key] = top(s)
                    rank = cache[key]
                elif m in ["NoShrink", "ItemCF"]:
                    c = e.co[ids].astype("f")
                    cf = c / np.sqrt(np.maximum(e.pop[ids, None] * e.pop, 1))
                    if m == "ItemCF":
                        cf *= c / (c + 10)
                    s = cf.sum(0)
                    s[ids] = 0
                    s /= max(s.max(), 1e-8)
                    s[pool] = -1
                    rank = top(s)
                else:
                    raise ValueError(m)
                hits = rel[rank]
                feat = e.features[rank].sum(0)
                data[k, m].append(
                    [
                        hits @ DISC / ideal,
                        hits.sum() / len(truth),
                        1 - e.head[rank].mean(),
                        1 - (feat @ feat - 10) / 90,
                        *rank,
                    ]
                )
    log("scored", len(users), seed, sparse)
    return {key: np.array(v) for key, v in data.items()}


def stats(runs):
    result = []
    for k, m in runs[0]:
        x = np.stack([r[k, m] for r in runs])
        values = x[:, :, :4].mean(axis=(0, 1)).tolist()
        coverage = float(np.mean([np.unique(v[:, 4:]).size / 10000 for v in x]))
        result.append(
            dict(
                model=m,
                k=k,
                users=x.shape[1],
                coverage=coverage,
                **dict(zip(["ndcg", "recall", "tail", "diversity"], values)),
            )
        )
    return result


def summary(rows, names):
    result = []
    for m in names:
        group = [r for r in rows if r["model"] == m]
        assert sorted(x["k"] for x in group) == [1, 3, 10]
        result.append(
            dict(
                model=m,
                **{
                    key: float(np.mean([r[key] for r in group]))
                    for key in ["ndcg", "recall", "coverage", "tail", "diversity"]
                },
            )
        )
    return sorted(result, key=lambda v: (-v["ndcg"], -v["recall"], -v["coverage"]))


def add(rows, extra):
    return [r for r in rows if r["model"] not in variants] + [
        r for r in extra if r["model"] in variants
    ]


def main():
    e = Engine()
    valid = read("validation")
    valid["valid"] = add(valid["valid"], stats([evaluate(e, M["valid"], 42, variants)]))
    board = summary(valid["valid"], baselines + variants)
    winner = board[0]["model"]
    floor = 0.97 * next(x["ndcg"] for x in board if x["model"] == "ItemCF")
    spread = max((x for x in board if x["ndcg"] >= floor), key=lambda v: v["coverage"])[
        "model"
    ]
    valid.update(selected=winner, explore=spread, leaderboard=board, gridSize=len(GRID))
    log("VALID", winner, spread, board[:3])
    save(A / "validation.json", valid)
    cold = read("cold")
    runs = [evaluate(e, M["test"], s, variants + ["NoShrink"]) for s in cold["seeds"]]
    sparse = [evaluate(e, M["test"], s, variants, True) for s in cold["seeds"]]
    cold["results"] = add(cold["results"], stats(runs))
    cold["sparse"] = add(cold["sparse"], stats(sparse))
    cold["selected"] = winner
    cold["leaderboard"] = summary(cold["results"], baselines + variants)
    log("TEST", cold["leaderboard"][:3])
    raw = dict(np.load(A / "paired.npz"))
    for i, (seed, run) in enumerate(zip(cold["seeds"], runs)):
        cold["bySeed"][i] = add(cold["bySeed"][i], stats([run]))
        for (k, m), x in run.items():
            raw[f"{seed}_{k}_{m}"] = x.astype("f")
    np.savez_compressed(A / "paired.npz", **raw)
    save(A / "cold.json", cold)
    # A second split removes all co-likes of the holdout before fitting and scoring.
    ids = remove_holdout(e)
    e.denominators.clear()
    e.tuning = read("replica")
    names = ["ItemCF", "NoShrink"] + variants
    replica_valid = summary(stats([evaluate(e, M["valid"], 42, names)]), names)
    replica_winner = replica_valid[0]["model"]
    replica_rows = stats([evaluate(e, ids, 7861, names)])
    cold["replication"] = {
        "seed": 7861,
        "removed": len(ids),
        "users": replica_rows[0]["users"],
        "selected": replica_winner,
        "valid": replica_valid,
        "results": replica_rows,
        "leaderboard": summary(replica_rows, names),
    }
    save(A / "cold.json", cold)
    log("REPLICA", replica_winner, cold["replication"]["leaderboard"])


if __name__ == "__main__":
    main()
