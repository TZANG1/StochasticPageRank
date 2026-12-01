"""
fetch_pageviews.py — monthly pageviews (agent=user) for every title in a subset,
from the Wikimedia pageviews REST API. Ground truth pi_t.

Resumable: results are appended to OUT as they arrive; titles already in OUT are
skipped. Stops after --budget seconds so it fits short commands; re-run until the
log says "remaining: 0".

USAGE
  python fetch_pageviews.py --titles subset.txt --month 2024-11 --out pageviews_2024-11.tsv

OUT columns (tsv): title, views, status
  status = ok | missing (API 404: no views recorded for that exact title) | error:<code>
Notes
  - Counts are for the exact title only; views of redirects to it are NOT included.
  - agent=user excludes spiders and known automated traffic.
"""
import argparse
import calendar
import os
import time
import urllib.error
import urllib.parse
import urllib.request
import json
from concurrent.futures import ThreadPoolExecutor, as_completed

API = ("https://wikimedia.org/api/rest_v1/metrics/pageviews/per-article/"
       "en.wikipedia/all-access/user/{t}/monthly/{start}00/{end}00")
UA = "StochasticProject-coursework/0.1 (university course project; PageRank vs clickstream)"


def api_title(t):
    """Clickstream writes titles containing a double quote as "A_\\"B\\"_C" (wrapped in
    quotes, inner quotes backslash-escaped). Undo that for the API; keep the raw form as key."""
    if len(t) > 1 and t[0] == '"' and t[-1] == '"':
        t = t[1:-1].replace('\\"', '"')
    return t


def fetch(title, start, end):
    url = API.format(t=urllib.parse.quote(api_title(title), safe=""), start=start, end=end)
    err = "retries"
    for attempt in range(4):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA})
            with urllib.request.urlopen(req, timeout=20) as r:
                items = json.load(r).get("items", [])
                return title, sum(i["views"] for i in items), "ok"
        except urllib.error.HTTPError as e:
            if e.code == 404:
                return title, 0, "missing"
            if e.code == 429:
                err = "429"
                time.sleep(2 * (attempt + 1))
                continue
            return title, 0, f"error:{e.code}"
        except Exception as e:  # network hiccup: retry
            time.sleep(1 + attempt)
            err = type(e).__name__
    return title, 0, f"error:{err}"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--titles", required=True)
    ap.add_argument("--month", required=True, help="YYYY-MM")
    ap.add_argument("--out", required=True)
    ap.add_argument("--threads", type=int, default=20)
    ap.add_argument("--budget", type=float, default=150, help="seconds before stopping")
    ap.add_argument("--retry-errors", action="store_true")
    a = ap.parse_args()

    y, m = map(int, a.month.split("-"))
    start = f"{y}{m:02d}01"
    end = f"{y}{m:02d}{calendar.monthrange(y, m)[1]}"
    titles = [t.strip() for t in open(a.titles, encoding="utf-8") if t.strip()]
    done = {}
    if os.path.exists(a.out):
        for line in open(a.out, encoding="utf-8"):
            t, v, s = line.rstrip("\n").split("\t")
            done[t] = s
    todo = [t for t in titles if t not in done or (a.retry_errors and done[t].startswith("error"))]
    t0 = time.time()
    n = 0
    with open(a.out, "a", encoding="utf-8") as f, ThreadPoolExecutor(a.threads) as ex:
        it = iter(todo)
        running = set()
        while True:
            while len(running) < a.threads * 2 and time.time() - t0 < a.budget:
                t = next(it, None)
                if t is None:
                    break
                running.add(ex.submit(fetch, t, start, end))
            if not running:
                break
            fut = next(as_completed(running))
            running.discard(fut)
            t, v, s = fut.result()
            f.write(f"{t}\t{v}\t{s}\n")
            n += 1
    remaining = len(todo) - n
    print(f"fetched {n} in {time.time() - t0:.0f}s; remaining: {remaining}")


if __name__ == "__main__":
    main()
