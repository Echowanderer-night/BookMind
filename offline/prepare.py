"""Build the cold-start corpus and exact co-likes from the base users only."""

import csv
import hashlib
import json
from pathlib import Path

import numpy as np
import torch
from scipy.sparse import csr_matrix

D = Path("data")
A = Path("artifacts")


def read(f):
    with (D / (f + ".csv")).open(encoding="utf-8-sig", newline="") as src:
        yield from csv.DictReader(src)


def save(f, obj):
    (A / f).write_text(json.dumps(obj, ensure_ascii=False), encoding="utf8")


genres = "fantasy romance mystery adventure young-adult drama thriller horror classics crime history biography memoir poetry nonfiction dystopia science-fiction historical-fiction philosophy psychology children humor suspense paranormal contemporary religion science comics graphic-novels manga travel politics short-stories business self-help mythology war".split()
zh = "奇幻 爱情 推理 冒险 青春 戏剧 惊悚 恐怖 经典 犯罪 历史 传记 回忆录 诗歌 非虚构 反乌托邦 科幻 历史小说 哲学 心理 儿童 幽默 悬疑 超自然 当代 宗教 科学 漫画 图像小说 日漫 旅行 政治 短篇 商业 成长 神话 战争".split()


def main():
    A.mkdir(exist_ok=True)
    books = sorted(read("books"), key=lambda b: int(b["book_id"]))
    N = len(books)
    assert [int(b["book_id"]) for b in books] == list(range(1, N + 1))
    gid = {b["goodreads_book_id"]: i for i, b in enumerate(books)}
    tags = {t["tag_id"]: t["tag_name"] for t in read("tags")}
    aliases = {
        "sci-fi": "science-fiction",
        "scifi": "science-fiction",
        "sf": "science-fiction",
        "ya": "young-adult",
        "non-fiction": "nonfiction",
    }
    features = np.zeros((N, len(genres)), np.float32)
    for row in read("book_tags"):
        name = tags[row["tag_id"]]
        name = aliases.get(name, name)
        if name in genres:
            features[gid[row["goodreads_book_id"]], genres.index(name)] += max(
                0, int(row["count"])
            )
    features = np.log1p(features)
    features /= np.maximum(np.linalg.norm(features, axis=1, keepdims=True), 1e-8)
    authors = np.unique(
        [b["authors"].split(",")[0].strip().lower() for b in books], return_inverse=True
    )[1]
    out = []
    for i, b in enumerate(books):
        out.append(
            dict(
                id=i + 1,
                original=b["title"],
                author=b["authors"].split(",")[0],
                year=b["original_publication_year"].split(".")[0],
                rating=float(b["average_rating"]),
                tags=[
                    zh[j] for j in np.argsort(-features[i])[:5] if features[i, j] > 0
                ],
            )
        )
    save("books.json", out)
    u, i, r = np.loadtxt(
        D / "ratings.csv", delimiter=",", skiprows=1, dtype=np.int32, unpack=True
    )
    assert len(np.unique(u * N + i)) == len(u)
    users = np.unique(u)
    order = np.random.default_rng(42).permutation(users)
    tr, valid, test = np.split(order, [int(len(order) * 0.8), int(len(order) * 0.9)])
    base, learn = np.split(
        np.random.default_rng(2026).permutation(tr), [int(len(tr) * 0.85)]
    )
    assert len(set(np.concatenate([base, learn, valid, test]))) == len(users)
    pos = r >= 4
    mat = csr_matrix(
        (np.ones(pos.sum(), dtype="f"), (u[pos], i[pos] - 1)),
        shape=(int(users.max() + 1), N),
    )
    X = mat[base]
    pop = X.sum(0).A1
    np.savez(
        A / "matrix.npz",
        indices=mat.indices,
        indptr=mat.indptr,
        base=base,
        learn=learn,
        valid=valid,
        test=test,
        tr=tr,
    )
    np.savez(A / "features.npz", features=features, authors=authors, pop=pop, genres=zh)
    stats = dict(
        n=N,
        users=len(users),
        ratings=len(u),
        hist=np.bincount(r).tolist()[1:],
        positive=int(pos.sum()),
        base=len(base),
        learn=len(learn),
        valid=len(valid),
        test=len(test),
        basePos=X.nnz,
        files={
            p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in D.glob("*.csv")
        },
        splitHash=hashlib.sha256(
            np.concatenate([base, learn, valid, test]).tobytes()
        ).hexdigest(),
    )
    save("stats.json", stats)
    print(stats, flush=True)
    co = np.lib.format.open_memmap(
        A / "co.npy", mode="w+", dtype="uint16", shape=(N, N)
    )
    # TF32 rounds the binary inputs exactly and accumulates in float32.
    if torch.cuda.is_available():
        torch.backends.cuda.matmul.allow_tf32 = True
        tx = torch.from_numpy(X.toarray()).cuda()
        for l in range(0, N, 512):
            co[l : l + 512] = (tx[:, l : l + 512].T @ tx).cpu().numpy().astype("uint16")
    else:
        for l in range(0, N, 256):
            co[l : l + 256] = (X[:, l : l + 256].T @ X).toarray().astype("uint16")
    assert np.array_equal(np.diag(co), pop)
    co.flush()
    print("co-occurrence complete")


if __name__ == "__main__":
    main()
