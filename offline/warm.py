"""Warm-user benchmark. RecBole models, common split, sampler and full ranking."""

import copy
import hashlib
import json
import time
from pathlib import Path

import numpy as np
import scipy.sparse as sp
import torch
from recbole.model.general_recommender.bpr import BPR
from recbole.model.general_recommender.lightgcn import LightGCN

A = Path("artifacts")
device = "cuda" if torch.cuda.is_available() else "cpu"


class Graph(LightGCN):
    # Equivalent symmetric D^-1/2 A D^-1/2, without SciPy's removed DOK._update.
    def get_norm_adj_mat(self):
        x = self.interaction_matrix
        g = sp.bmat([[None, x], [x.T, None]], format="csr")
        d = sp.diags((g.sum(1).A1 + 1e-7) ** (-0.5))
        v = (d @ g @ d).tocoo()
        return torch.sparse_coo_tensor(
            torch.tensor(np.stack([v.row, v.col]), dtype=torch.long),
            torch.tensor(v.data, dtype=torch.float32),
            v.shape,
        ).coalesce()


class Data:
    def __init__(self, x):
        self.x = x

    def num(self, f):
        return self.x.shape[int(f == "item")]

    def inter_matrix(self, form):
        return self.x.asformat(form)


def main():
    rng = np.random.default_rng(700)
    m = np.load(A / "matrix.npz")
    ptr, idx = m["indptr"], m["indices"]
    users = rng.permutation(m["tr"][np.diff(ptr)[m["tr"]] >= 10])[:6000]
    N = 10000
    U = len(users)
    tr, va, te = [np.zeros((U, N), dtype=bool) for _ in range(3)]
    for j, u in enumerate(users):
        keys = rng.permutation(idx[ptr[u] : ptr[u + 1]])
        k = max(1, len(keys) // 10)
        tr[j, keys[2 * k :]] = True
        va[j, keys[:k]] = True
        te[j, keys[k : 2 * k]] = True
    active = tr.any(0)
    train = sp.csr_matrix(tr, dtype="f")
    data = Data(train)
    cfg = dict(
        USER_ID_FIELD="user",
        ITEM_ID_FIELD="item",
        NEG_PREFIX="neg_",
        embedding_size=32,
        device=device,
        n_layers=2,
        reg_weight=1e-5,
        require_pow=False,
    )
    result = dict(
        config=cfg,
        users=U,
        books=int(active.sum()),
        train=train.nnz,
        valid=int(va.sum()),
        test=int(te.sum()),
        dropped=int(te[:, ~active].sum()),
        sha256=hashlib.sha256(
            users.tobytes() + tr.tobytes() + te.tobytes()
        ).hexdigest(),
        runs=[],
    )

    def tensor(a):
        return torch.as_tensor(a, device=device)

    pop = tensor(tr.sum(0).astype("f"))
    x = tensor(tr)
    known = x | (~tensor(active))
    testmask = known | tensor(va)
    yv, yt = tensor(va & active), tensor(te & active)
    disc = 1 / torch.log2(torch.arange(2, 12, device=device).float())

    @torch.no_grad()
    def evaluate(score, test=True):
        y, mask = (yt, testmask) if test else (yv, known)
        hits = []
        ranks = []
        for l in range(0, U, 512):
            sl = slice(l, min(l + 512, U))
            s = score(sl).masked_fill(mask[sl], -torch.inf)
            # Stable exact tie breaking for the heavily tied non-neural baselines.
            top = torch.argsort(s, dim=1, descending=True, stable=True)[:, :10]
            hits.append(y[sl].gather(1, top))
            ranks.append(top)
        h = torch.cat(hits).float()
        n = y.sum(1)
        use = n > 0
        ndcg = (h @ disc) / disc.cumsum(0)[n.clamp(1, 10) - 1]
        return dict(
            ndcg=ndcg[use].mean().item(),
            recall=(h.sum(1)[use] / n[use]).mean().item(),
            coverage=torch.cat(ranks)[use].unique().numel() / int(active.sum()),
            evaluated=int(use.sum()),
        )

    result["runs"].append(
        dict(name="Pop", **evaluate(lambda sl: pop.expand(sl.stop - sl.start, -1)))
    )
    xf = x.float()
    co = xf.T @ xf
    sim = co / torch.sqrt((pop[:, None] * pop[None, :]).clamp_min(1)) * co / (co + 10)
    sim.fill_diagonal_(0)
    result["runs"].append(dict(name="ItemCF", **evaluate(lambda sl, xmat=xf, similarity=sim: xmat[sl] @ similarity)))
    del xf, sim, co
    print(result, flush=True)
    ui, ii = x.nonzero(as_tuple=True)
    ids = torch.arange(U, device=device)
    act = tensor(np.where(active)[0])
    for seed in [42, 2026, 3407]:
        for name, cls, batch, lr in [
            ("BPR", BPR, 2048, 0.003),
            ("LightGCN", Graph, 8192, 0.003),
        ]:
            torch.manual_seed(seed)
            np.random.seed(seed)
            model = cls(cfg, data).to(device)
            optim = torch.optim.Adam(model.parameters(), lr=lr)
            best = -1
            start = time.perf_counter()
            curve = []

            def score(sl):
                return model.full_sort_predict({"user": ids[sl]}).reshape(-1, N)

            for epoch in range(1, 51):
                model.train()
                perm = torch.randperm(len(ui), device=device)
                neg = act[torch.randint(len(act), ui.shape, device=device)]
                bad = x[ui, neg]
                while bad.any():
                    neg[bad] = act[
                        torch.randint(len(act), (int(bad.sum()),), device=device)
                    ]
                    bad = x[ui, neg]
                losses = []
                for b in perm.split(batch):
                    optim.zero_grad(set_to_none=True)
                    loss = model.calculate_loss(
                        {"user": ui[b], "item": ii[b], "neg_item": neg[b]}
                    )
                    loss.backward()
                    optim.step()
                    losses.append(loss.detach())
                model.eval()
                val = evaluate(score, False)["ndcg"]
                curve.append(
                    dict(epoch=epoch, loss=torch.stack(losses).mean().item(), valid=val)
                )
                print(name, seed, curve[-1], flush=True)
                if val > best:
                    best = val
                    at = epoch
                    state = copy.deepcopy(model.state_dict())
                if epoch - at >= 5:
                    break
            model.load_state_dict(state)
            model.restore_user_e = model.restore_item_e = None
            metrics = evaluate(score)
            if seed == 42:
                torch.save(
                    dict(weights=state, config=cfg, user_ids=torch.tensor(users)),
                    A / (name + ".pt"),
                )
            result["runs"].append(
                dict(
                    name=name,
                    seed=seed,
                    lr=lr,
                    batch=batch,
                    bestEpoch=at,
                    curve=curve,
                    seconds=round(time.perf_counter() - start, 2),
                    **metrics,
                )
            )
            (A / "warm.next").write_text(json.dumps(result, indent=2), encoding="utf8")
            print(name, metrics, flush=True)
    (A / "warm.next").replace(A / "warm.json")


if __name__ == "__main__":
    main()
