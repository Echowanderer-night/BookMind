"""Local loopback latency with distinct sessions and 3 liked books each."""

import json
import os
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import httpx
import numpy as np

base = os.environ.get("BM_BASE", "http://127.0.0.1:8619")


def worker(n):
    times = []
    with httpx.Client(base_url=base, trust_env=False, timeout=15) as c:
        c.post("/api/sessions").raise_for_status()
        c.post(
            "/api/feedback",
            json={
                "action": "seeds",
                "ids": [2676, 126, 141],
                "event_id": uuid.uuid4().hex,
                "rev": 0,
            },
        ).raise_for_status()
        for j in range(10):
            c.get("/api/recommendations").raise_for_status()
        for j in range(n):
            start = time.perf_counter()
            try:
                resp = c.get("/api/recommendations")
                resp.raise_for_status()
                assert len(resp.json()["results"][0]["items"]) == 10
                times.append(1000 * (time.perf_counter() - start))
            except (httpx.HTTPError, AssertionError):
                pass
        c.post("/api/sessions?reset=true")
    return times


result = []
for concurrency in (1, 5):
    with ThreadPoolExecutor(concurrency) as pool:
        samples = [
            elapsed
            for group in pool.map(worker, [200 // concurrency] * concurrency)
            for elapsed in group
        ]
    result.append(
        {
            "concurrency": concurrency,
            "requests": 200,
            "errors": 200 - len(samples),
            "p50": round(float(np.median(samples)), 2),
            "p95": round(float(np.percentile(samples, 95)), 2),
        }
    )
print(result)
Path("artifacts/performance.json").write_text(json.dumps(result, indent=2))
