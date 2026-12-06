"""Learn the popularity correction, shrinkage and content mix from disjoint users."""

import os

os.environ["OPENBLAS_NUM_THREADS"] = "1"
import json
import time
from collections import defaultdict
from itertools import product

import numpy as np
import torch

from engine import A, Engine, keys, top

M = np.load(A / "matrix.npz")
ptr, idx = M["indptr"], M["indices"]
DISC = 1 / np.log2(np.arange(2, 12))
SHRINKS = [0, 2, 10, 50]
BETAS = [0.0, 0.05, 0.1, 0.15, 0.25, 0.35, 0.45, 0.5, 0.55, 0.65]
ALPHAS = [0.25, 0.5, 0.75, 1.0]
WEIGHTS = [1.0, 0.98, 0.95, 0.9, 0.8, 0.65]
GRID = list(product(SHRINKS, BETAS, ALPHAS, WEIGHTS))
DEVICE = "cuda" if torch.cuda.is_available() else "cpu"
START = time.time()


def log(*args):
    print(round(time.time() - START, 1), *args, flush=True)


def records(users, seed=42, sparse=False):
    rng = np.random.default_rng(seed)
    for u in users:
        books = rng.permutation(idx[ptr[u] : ptr[u + 1]])
        if 2 <= len(books) < 15 if sparse else len(books) >= 15:
            yield books


def fit(e):
    # GPU proposes weights only. Final selection and test use the exact serving scorer.
    rows = list(records(M["learn"]))
    tensor = lambda a: torch.as_tensor(a, device=DEVICE)
    disc = tensor(DISC)
    f = tensor(e.features)
    authors = tensor(e.authors)
    pop = tensor(e.pop).clamp(min=1)
    sums = defaultdict(lambda: np.zeros(len(GRID)))
    sizes = defaultdict(int)
    co = tensor(np.asarray(e.co, dtype=np.int32))
    for k in [1, 3, 10]:
        for start in range(0, len(rows), 256):
            batch = rows[start : start + 256]
            pool = np.stack([r[:10] for r in batch])
            seen = tensor(pool[:, :k].astype(np.int64))
            rel = np.zeros((len(batch), len(e.pop)), bool)
            for i, r in enumerate(batch):
                rel[i, r[10:]] = True
            ideal = tensor(DISC.cumsum()[np.minimum(rel.sum(1), 10) - 1])
            truth = tensor(rel)
            mask = tensor(pool.astype(np.int64))
            c = co[seen].float()
            b = (0.75 * (f[seen] @ f.T) + 0.25 * (authors[seen, None] == authors)).sum(
                1
            )

            def norm(v, seen=seen, mask=mask):
                v.scatter_(1, seen, 0.0)
                return (v / v.amax(1, keepdim=True).clamp(min=1e-8)).scatter_(
                    1, mask, -1.0
                )

            b = norm(b)
            values = []
            for shrink in SHRINKS:
                base = c if not shrink else c * (c / (c + shrink))
                for beta in BETAS:
                    den = pop.pow(beta)
                    for alpha in ALPHAS:
                        a = norm((base / pop[seen, None].pow(alpha)).sum(1) / den)
                        for w in WEIGHTS:
                            rank = torch.topk(w * a + (1 - w) * b, 10, dim=1).indices
                            values.append((truth.gather(1, rank) * disc).sum(1) / ideal)
            scores = torch.stack(values, 1).cpu().numpy()
            for row, v in zip(pool, scores):
                h = np.log1p(e.pop[row[:k]]).mean()
                for group in keys(k, h, 0, e.cuts)[:3]:
                    sums[group] += v
                    sizes[group] += 1
        log("learn", k, len(rows), len(GRID))
    policy = {}
    for name, x in sums.items():
        if sizes[name] < 100:
            continue
        best = int(x.argmax())
        lam, beta, alpha, w = GRID[best]
        policy[name] = {
            "shrink": lam,
            "beta": beta,
            "alpha": alpha,
            "w": w,
            "samples": sizes[name],
            "ndcg": float(x[best] / sizes[name]),
        }
    return policy


def remove_holdout(e):
    from scipy.sparse import csr_matrix

    ids = np.random.default_rng(91206).permutation(M["base"])[:3000]
    x = csr_matrix(
        (np.ones(len(idx), dtype="f"), idx, ptr), shape=(len(ptr) - 1, len(e.pop))
    )[ids]
    reduced = np.array(e.co)
    for i in range(0, len(e.pop), 256):
        reduced[i : i + 256] -= (x[:, i : i + 256].T @ x).toarray().astype("uint16")
    e.co = reduced
    e.pop = np.diag(reduced).astype("f")
    e.cuts = np.quantile(np.log1p(e.pop), [0.5, 0.8]).tolist()
    e.head[:] = False
    e.head[top(e.pop, len(e.pop) // 5)] = True
    return ids


def save(path, data):
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf8")


if __name__ == "__main__":
    e = Engine()
    log("device", DEVICE)
    save(A / "tuning.json", fit(e))
    remove_holdout(e)
    save(A / "replica.json", fit(e))
    log("done")
