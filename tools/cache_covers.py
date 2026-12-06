"""Prepare a bounded local thumbnail set, skipping placeholders and invalid images."""

import csv
import hashlib
import json
import re
import time
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from io import BytesIO
import httpx
import numpy as np
from PIL import Image

root = Path(__file__).resolve().parents[1]
cache = root / "artifacts" / "covers"
cache.mkdir(exist_ok=True)
with (root / "data" / "books.csv").open(encoding="utf8") as f:
    rows = list(csv.DictReader(f))
books = json.loads((root / "artifacts" / "books.json").read_text("utf8"))
data = np.load(root / "artifacts" / "features.npz")
order = (np.argsort(-data["pop"], kind="stable") + 1).tolist()
priority = [
    2676,
    7120,
    8107,
    2205,
    162,
    380,
    276,
    141,
    126,
    130,
    213,
    2218,
    1729,
    4621,
    729,
    7511,
    5901,
    2693,
    1519,
    1263,
    2140,
    1484,
    2102,
    2084,
    1105,
    442,
]
for g in data["genres"].tolist():
    priority.extend([i for i in order if g in books[i - 1]["tags"]][:18])
priority = list(
    dict.fromkeys(priority[:26] + list(range(1, 501)) + priority + order[:500])
)


def cache_one(i):
    file = cache / f"{i}.jpg"
    if file.exists():
        return 1
    row = rows[i - 1]
    url = row["image_url"]
    refs = (
        json.loads((root / "artifacts" / "cover_sources.json").read_text("utf8"))
        if (root / "artifacts" / "cover_sources.json").exists()
        else {}
    )
    urls = [refs[str(i)]] if str(i) in refs else []
    if re.fullmatch(r"https://images\.gr-assets\.com/books/\d+m/\d+\.jpg", url):
        urls.extend([re.sub(r"(\d)m/", r"\1l/", url), url])
    isbn = row["isbn"].strip().zfill(10)
    if (
        re.fullmatch(r"\d{9}[\dX]", isbn)
        and int(isbn[:9])
        and sum((10 - k) * (10 if ch == "X" else int(ch)) for k, ch in enumerate(isbn))
        % 11
        == 0
    ):
        urls.append(f"https://images-na.ssl-images-amazon.com/images/P/{isbn}.01.M.jpg")
    for link in urls:
        try:
            time.sleep(0.28)
            res = client.get(link)
            if res.status_code == 429:
                time.sleep(12)
                break
            if res.status_code != 200 or len(res.content) < 2200:
                continue
            if (
                hashlib.sha256(res.content).hexdigest()
                == "3fb34af65ffb6259882c1deb4f13957d8408d9f39d8334e1cb0b8bc59ea43015"
            ):
                continue
            with Image.open(BytesIO(res.content)) as im:
                if (
                    im.format != "JPEG"
                    or im.width < 85
                    or im.height < 115
                    or not 0.38 < im.width / im.height < 1.45
                ):
                    continue
                im.verify()
            file.write_bytes(res.content)
            file.with_suffix(".source.txt").write_text(link, encoding="utf8")
            return 1
        except (httpx.HTTPError, ValueError, OSError):
            pass
    return 0


if __name__ == "__main__":
    import sys

    sys.path.insert(0, str(root))
    from engine import Engine

    engine = Engine()
    for seed in priority[:26]:
        for strategy in ("ByCount", "NoShrink"):
            priority.extend(
                b["id"] for b in engine.rank([seed - 1], [], [], strategy, 36)["items"]
            )
    priority = list(dict.fromkeys(priority + list(range(501, 1101))))
    print(len(priority), "priority titles", flush=True)
    with (
        httpx.Client(timeout=7, follow_redirects=True) as client,
        ThreadPoolExecutor(5) as pool,
    ):
        count = 0
        for n, ok in enumerate(pool.map(cache_one, priority), 1):
            count += ok
            if n % 50 == 0:
                print(n, count, flush=True)
    print("done", count, flush=True)
