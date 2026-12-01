"""
wikitext_drift_fetch.py — how much did our pages' links change between the middle of the
study window and the 2026 link-graph snapshot?

No enwiki link-table dump exists for mid-2022..2025 (checked: Wikimedia, 6 mirrors,
Internet Archive). Instead, for a random sample of subset pages, fetch from the MediaWiki
API (a) the revision live on --at (default 2023-07-01, middle of Jan 2022–Jan 2025) and
(b) the revision live on --now (default 2026-11-01, date of the full snapshot), and
extract the [[wiki links]] from each.

Caveat: wikitext links only. Links that come from templates (navboxes, infoboxes) are in
the dump's pagelinks table but not in wikitext — both dates are measured the same way,
so the CHANGE between dates is comparable, not the absolute counts.

Run on your own Mac (Wikimedia rate-limits Claude's shared sandbox IP):
  cd ~/"Stochastic Project" && python3 code/wikitext_drift_fetch.py
Resumable: re-run to continue; finished pages are skipped. Standard library only.
Output: data/linkgraph/drift_sample.jsonl  (one line per page)

v2 (2026-11-18): Wikimedia allows only ~10 unauthenticated API requests per ~45 s, so:
  - stratified sample, --n pages per group (default 200 election + 200 control)
  - current versions fetched 50 per request (latest revision ≈ --now; the 2026-11-01
    snapshot is 2–3 weeks earlier — small effect, noted); 2023 versions one per request.
"""
import argparse
import json
import os
import random
import re
import time
import urllib.error
import urllib.parse
import urllib.request

API = "https://en.wikipedia.org/w/api.php"
UA = "StochasticProject-coursework/0.1 (university course project; PageRank vs clickstream)"
LINK = re.compile(r"\[\[([^\[\]\|#\n]+)(?:#[^\]\|\n]*)?(?:\|[^\]\n]*)?\]\]")
SKIP_NS = {"file", "image", "category", "template", "wikipedia", "wp", "help", "portal",
           "draft", "module", "user", "talk", "special", "media", "mediawiki", "wikt",
           "wiktionary", "w", "s", "q", "b", "n", "v", "c", "d", "m", "commons", "meta",
           "species", "wikisource", "wikiquote", "wikinews", "wikiversity", "wikivoyage",
           "wikidata", "foundation", "mw", "phab", "doi", "arxiv", "iarchive", "rfc"}


def norm(t):
    t = t.strip().replace(" ", "_")
    t = re.sub(r"_+", "_", t).strip("_")
    return t[:1].upper() + t[1:]


def links(text):
    out = set()
    for m in LINK.finditer(text or ""):
        t = m.group(1).strip()
        if t.startswith(":"):
            t = t[1:]
        if ":" in t:
            pre = t.split(":", 1)[0].strip().lower()
            if pre in SKIP_NS or re.fullmatch(r"[a-z]{2,3}(-[a-z]+)?", pre):
                continue
        if t:
            out.add(norm(t))
    return out


def api_title(t):  # clickstream escapes titles containing '"'
    if len(t) > 1 and t[0] == '"' and t[-1] == '"':
        t = t[1:-1].replace('\\"', '"')
    return t


def call(params):
    params = {**params, "format": "json", "formatversion": "2", "maxlag": "5"}
    url = API + "?" + urllib.parse.urlencode(params)
    for attempt in range(8):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA})
            with urllib.request.urlopen(req, timeout=60) as r:
                j = json.load(r)
            if "error" in j and j["error"].get("code") == "maxlag":
                time.sleep(5)
                continue
            return j
        except urllib.error.HTTPError as e:
            wait = int(e.headers.get("Retry-After", "0") or 0) or 2 * (attempt + 1)
            print(f"  HTTP {e.code}, waiting {wait}s")
            time.sleep(wait)
        except Exception as e:
            print(f"  {type(e).__name__}, retrying")
            time.sleep(2 * (attempt + 1))
    raise SystemExit("API keeps failing — stop and try again later")


def rev_at(title, ts):
    j = call({"action": "query", "prop": "revisions", "titles": title, "redirects": "1",
              "rvprop": "ids|timestamp|content", "rvslots": "main", "rvlimit": "1",
              "rvstart": ts, "rvdir": "older"})
    p = j["query"]["pages"][0]
    if p.get("missing") or not p.get("revisions"):
        return None
    r = p["revisions"][0]
    return {"revid": r["revid"], "ts": r["timestamp"], "title": p["title"],
            "links": sorted(links(r["slots"]["main"].get("content", "")))}


def current_batch(titles):
    """Latest revision for up to 50 titles in one request (redirects followed)."""
    real = {api_title(t): t for t in titles}
    j = call({"action": "query", "prop": "revisions", "titles": "|".join(real),
              "redirects": "1", "rvprop": "ids|timestamp|content", "rvslots": "main"})
    q = j["query"]
    back = {}
    for kind in ("normalized", "redirects"):
        for m in q.get(kind, []):
            back[m["to"]] = back.get(m["from"], m["from"])
    out = {}
    for p in q["pages"]:
        src = back.get(p["title"], p["title"])
        src = real.get(src) or real.get(src.replace(" ", "_"))
        if src is None or p.get("missing") or not p.get("revisions"):
            continue
        r = p["revisions"][0]
        out[src] = {"revid": r["revid"], "ts": r["timestamp"], "title": p["title"],
                    "links": sorted(links(r["slots"]["main"].get("content", "")))}
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--subset", default="data/subset_pilot.txt.csv")
    ap.add_argument("--n", type=int, default=200, help="pages PER GROUP (election, control)")
    ap.add_argument("--seed", type=int, default=20261118)
    ap.add_argument("--at", default="2023-07-01T00:00:00Z")
    ap.add_argument("--now", default="2026-11-01T00:00:00Z")
    ap.add_argument("--out", default="data/linkgraph/drift_sample.jsonl")
    a = ap.parse_args()
    import csv
    groups = {}
    for row in csv.DictReader(open(a.subset, encoding="utf-8")):
        groups.setdefault(row["group"], []).append(row["title"])
    rng = random.Random(a.seed)
    sample = []
    for g in sorted(groups):
        sample += rng.sample(sorted(groups[g]), min(a.n, len(groups[g])))
    group_of = {t: g for g, ts in groups.items() for t in ts}
    done = set()
    if os.path.exists(a.out):
        done = {json.loads(l)["page"] for l in open(a.out, encoding="utf-8")}
    todo = [t for t in sample if t not in done]
    print(f"sample {len(sample)}, already done {len(done)}, to fetch {len(todo)} (2 calls each)")
    t0 = time.time()
    # current versions: 50 pages per request (the API can't batch "revision at a date")
    new_of = {}
    for k in range(0, len(todo), 50):
        new_of.update(current_batch(todo[k:k + 50]))
        print(f"current versions: {min(k + 50, len(todo))}/{len(todo)}")
    with open(a.out, "a", encoding="utf-8") as f:
        for i, t in enumerate(todo, 1):
            # following the title's redirects handles pages renamed since 2023
            old = rev_at(api_title(t), a.at)
            f.write(json.dumps({"page": t, "group": group_of.get(t), "old": old,
                                "new": new_of.get(t)}, ensure_ascii=False) + "\n")
            f.flush()
            if i % 50 == 0 or i == len(todo):
                rate = i / (time.time() - t0)
                print(f"{len(done) + i}/{len(sample)} pages  ({rate:.1f} pages/s, "
                      f"~{(len(todo) - i) / max(rate, 1e-9) / 60:.0f} min left)")
    print("DONE")


if __name__ == "__main__":
    main()
