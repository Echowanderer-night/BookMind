"""Run python launch.py for readers or add --showcase for the experiment dashboard."""

import json
import os
import sys
import threading
import time
import urllib.request
import webbrowser

import uvicorn

if "--showcase" in sys.argv:
    os.environ["BM_SHOWCASE"] = "1"
from api.main import app, SHOWCASE


def serving(port):
    try:
        with urllib.request.build_opener(urllib.request.ProxyHandler({})).open(
            "http://127.0.0.1:%d/api/health" % port, timeout=0.5
        ) as r:
            status = json.load(r)
            return status.get("books") == 10000 and ("selected" in status) == SHOWCASE
    except Exception:
        return False


if __name__ == "__main__":
    port = int(os.environ.get("BM_PORT", "8619" if SHOWCASE else "8618"))
    url = f"http://127.0.0.1:{port}/"
    auto = "--no-browser" not in sys.argv
    if serving(port):
        if auto:
            webbrowser.open(url)
        print("BookMind is running at", url)
    else:
        print("BookMind", url, "  |  Ctrl+C to stop", flush=True)

        def visit():
            for _ in range(60):
                if serving(port):
                    webbrowser.open(url)
                    return
                time.sleep(0.25)

        if auto:
            threading.Thread(target=visit, daemon=True).start()
        uvicorn.run(
            app,
            host="127.0.0.1",
            port=port,
            access_log=False,
            loop="asyncio",
            http="h11",
            ws="none",
        )
