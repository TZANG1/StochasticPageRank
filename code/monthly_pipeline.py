"""
monthly_pipeline.py — download each month's raw data, keep only the slice for our pages,
then move the raw file to _to_delete/ (TZ deletes it by hand). Resumable: run it again and
again (each run stops after --budget seconds) until it prints ALL DONE.

Per month M (default 2022-01 .. 2025-01):
  clickstream  raw:   clickstream-enwiki-M.tsv.gz (~0.5 GB)
               slice: data/slices/clickstream/cs_rows_cand_M.tsv.gz
                      every row whose prev OR curr is a candidate page (all types)
  pageviews    raw:   first ~55% of pageviews-YYYYMM-user.bz2 (the dump is sorted by wiki
                      and en.wikipedia ends at ~47% of the file, so the rest is never needed)
               slice: data/slices/pageviews/pv_cand_M.tsv  (title, views, status)
Pages kept = data/work/candidates.txt (38,685 pages before the traffic floor), so a
smaller final subset can be cut later without downloading again.

Checks: full clickstream size == server Content-Length and gzip -t OK before slicing;
the pageview extractor must reach the wiki AFTER en.wikipedia (else it downloads more).
"""
import argparse
import json
import os
import shutil
import subprocess
import time
import urllib.request

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
D = lambda *p: os.path.join(ROOT, *p)
CS_URL = "https://dumps.wikimedia.org/other/clickstream/{m}/clickstream-enwiki-{m}.tsv.gz"
PV_URL = ("https://dumps.wikimedia.org/other/pageview_complete/monthly/{y}/{m}/"
          "pageviews-{ym}-user.bz2")
CAND = D("data", "work", "candidates.txt")
STATE = D("data", "slices", "pipeline_state.json")
LOG = D("data", "slices", "pipeline_log.txt")


def months(a, b):
    y, m = map(int, a.split("-"))
    out = []
    while f"{y}-{m:02d}" <= b:
        out.append(f"{y}-{m:02d}")
        m += 1
        if m == 13:
            y, m = y + 1, 1
    return out


def log(msg):
    line = time.strftime("%Y-%m-%d %H:%M:%S ") + msg
    print(line)
    with open(LOG, "a", encoding="utf-8") as f:
        f.write(line + "\n")


# mawk is much faster; macOS only has awk unless `brew install mawk`
AWK = shutil.which("mawk") or "awk"
UA = "StochasticProject-coursework/0.1 (university course project)"


def remote_size(url):
    # Wikimedia refuses Python's default user agent (403), so send our own
    req = urllib.request.Request(url, method="HEAD", headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=30) as r:
        return int(r.headers["Content-Length"])


def size(p):
    return os.path.getsize(p) if os.path.exists(p) else 0


def move_to_delete(path, kind):
    dst_dir = D("_to_delete", kind)
    os.makedirs(dst_dir, exist_ok=True)
    shutil.move(path, os.path.join(dst_dir, os.path.basename(path)))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--start", default="2022-01")
    ap.add_argument("--end", default="2025-01")
    ap.add_argument("--budget", type=float, default=160)
    ap.add_argument("--pv-fraction", type=float, default=0.55)
    ap.add_argument("--pv-streams", type=int, default=2)
    a = ap.parse_args()
    t0 = time.time()
    left = lambda: a.budget - (time.time() - t0)
    for d in [("data", "slices", "clickstream"), ("data", "slices", "pageviews"),
              ("data", "raw", "clickstream"), ("data", "raw", "pageviews")]:
        os.makedirs(D(*d), exist_ok=True)
    st = json.load(open(STATE)) if os.path.exists(STATE) else {}
    save = lambda: json.dump(st, open(STATE, "w"), indent=1)
    ms = months(a.start, a.end)
    for m in ms:
        st.setdefault(m, {"cs": "todo", "pv": "todo"})
        # raw files already on disk (e.g. the 2024 pilot downloads): look up expected sizes
        y, mm = m.split("-")
        if st[m]["cs"] == "todo" and "cs_size" not in st[m] and \
                os.path.exists(D("data", "raw", "clickstream", f"clickstream-enwiki-{m}.tsv.gz")):
            st[m]["cs_size"] = remote_size(CS_URL.format(m=m))
        if st[m]["pv"] == "todo" and "pv_size" not in st[m] and \
                os.path.exists(D("data", "raw", "pageviews", f"pageviews-{y}{mm}-user.bz2.part")):
            st[m]["pv_size"] = remote_size(PV_URL.format(y=y, m=m, ym=y + mm))
            st[m]["pv_target"] = int(st[m]["pv_size"] * a.pv_fraction)

    # ---------- downloads: one clickstream + --pv-streams pageview downloads at a time ----------
    # (Wikimedia answers 429 when one client opens more than ~3 connections)
    procs = []

    def running(kind):
        return {m for k, m, p in procs if k == kind and p.poll() is None}

    def start_downloads():
        """Keep 1 clickstream + --pv-streams pageview downloads going: whenever one
        finishes, start the next month (so clickstream doesn't sit idle while the
        bigger pageview files download)."""
        if left() < 90:
            return
        busy_cs, busy_pv = running("cs"), running("pv")
        if not busy_cs:
            cs_m = next((m for m in ms if st[m]["cs"] == "todo"
                         and size(D("data", "raw", "clickstream", f"clickstream-enwiki-{m}.tsv.gz"))
                         < st[m].get("cs_size", 1)), None)
            if cs_m:
                url = CS_URL.format(m=cs_m)
                raw = D("data", "raw", "clickstream", f"clickstream-enwiki-{cs_m}.tsv.gz")
                st[cs_m].setdefault("cs_size", remote_size(url))
                if size(raw) < st[cs_m]["cs_size"]:
                    procs.append(("cs", cs_m, subprocess.Popen(
                        ["curl", "-sS", "-f", "-C", "-", "--max-time", str(int(left() - 10)),
                         "-o", raw, url])))
        free = a.pv_streams - len(busy_pv)
        pv_todo = [m for m in ms if st[m]["pv"] == "todo" and m not in busy_pv
                   and size(D("data", "raw", "pageviews", f"pageviews-{m.replace('-', '')}-user.bz2.part"))
                   < st[m].get("pv_target", 1)][:max(free, 0)]
        for pv_m in pv_todo:
            y, mm = pv_m.split("-")
            url = PV_URL.format(y=y, m=pv_m, ym=y + mm)
            raw = D("data", "raw", "pageviews", f"pageviews-{y}{mm}-user.bz2.part")
            st[pv_m].setdefault("pv_size", remote_size(url))
            st[pv_m].setdefault("pv_target", int(st[pv_m]["pv_size"] * a.pv_fraction))
            have = size(raw)
            if have < st[pv_m]["pv_target"]:
                out = open(raw, "ab")
                procs.append(("pv", pv_m, subprocess.Popen(
                    ["curl", "-sS", "-f", "--max-time", str(int(left() - 10)),
                     "-r", f"{have}-{st[pv_m]['pv_target'] - 1}", url], stdout=out)))
        save()

    start_downloads()

    # ---------- processing: while downloads run, process anything that is ready ----------
    def process_ready():
        for m in ms:
            if left() < 70:
                return
            s = st[m]
            # clickstream slice
            raw = D("data", "raw", "clickstream", f"clickstream-enwiki-{m}.tsv.gz")
            busy = any(k == "cs" and mm == m and p.poll() is None for k, mm, p in procs)
            if s["cs"] == "todo" and not busy and "cs_size" in s and size(raw) == s["cs_size"]:
                if subprocess.run(["gzip", "-t", raw]).returncode != 0:  # integrity check
                    log(f"{m} clickstream gzip -t FAILED; re-downloading")
                    move_to_delete(raw, "clickstream_corrupt")
                    continue
                # same filter as `cs_tools.sh rows`, written straight to .gz (the sandbox
                # can't delete files, so no uncompressed temp file)
                gz = D("data", "slices", "clickstream", f"cs_rows_cand_{m}.tsv.gz")
                cmd = ("gzip -dc \"$1\" | $AWK -F'\\t' 'NR==FNR{s[$0];next} ($1 in s)||($2 in s)' \"$2\" - "
                       "| tee >(wc -l > \"$3.n\") | gzip -c > \"$3\"")
                subprocess.run(["bash", "-c", cmd, "_", raw, CAND, gz], check=True,
                               env={**os.environ, "AWK": AWK})
                time.sleep(1)
                n = int(open(gz + ".n").read().strip())
                move_to_delete(raw, "clickstream")
                s["cs"], s["cs_rows"] = "done", n
                log(f"{m} clickstream: {s['cs_size']/1e6:.0f} MB checked -> slice {n} rows; raw moved to _to_delete")
                save()
            # pageviews slice
            praw = D("data", "raw", "pageviews", f"pageviews-{m.replace('-', '')}-user.bz2.part")
            busy = any(k == "pv" and mm == m and p.poll() is None for k, mm, p in procs)
            if s["pv"] == "todo" and not busy and "pv_target" in s and size(praw) >= s["pv_target"]:
                out = D("data", "slices", "pageviews", f"pv_cand_{m}")
                r = subprocess.run(["python3", D("code", "pv_dump_extract.py"), "--dump", praw,
                                    "--titles", CAND, "--out", out + ".raw.tsv",
                                    "--budget", str(int(left() - 15))],
                                   capture_output=True, text=True)
                msg = (r.stdout + r.stderr).strip().splitlines()
                last = msg[-1] if msg else ""
                if "REASON past_en" in r.stdout:
                    shutil.move(out + ".raw.tsv.pageviews.tsv", out + ".tsv")
                    found = sum(1 for l in open(out + ".tsv", encoding="utf-8") if l.rstrip().endswith("\tok"))
                    move_to_delete(praw, "pageviews")
                    s["pv"], s["pv_found"] = "done", found
                    log(f"{m} pageviews: {s['pv_target']/1e9:.2f} of {s['pv_size']/1e9:.2f} GB downloaded -> "
                        f"{found} pages found; raw moved to _to_delete")
                elif "REASON eof" in r.stdout:
                    s["pv_target"] = min(s["pv_size"], int(s["pv_target"] + 0.1 * s["pv_size"]))
                    # restart extraction from scratch after more download (old index is stale)
                    for ext in [".state.json", ".bz2index"]:
                        if os.path.exists(out + ".raw.tsv" + ext):
                            move_to_delete(out + ".raw.tsv" + ext, "pageviews_tmp")
                    if os.path.exists(out + ".raw.tsv"):
                        move_to_delete(out + ".raw.tsv", "pageviews_tmp")
                    log(f"{m} pageviews: en.wikipedia not finished inside download -> target raised to "
                        f"{s['pv_target']/1e9:.2f} GB")
                else:
                    log(f"{m} pageviews extract partial: {last}")
                save()

    while any(p.poll() is None for _, _, p in procs) and left() > 75:
        process_ready()
        start_downloads()
        time.sleep(3)
    for k, m, p in procs:
        if p.poll() is None:
            p.wait()
    process_ready()
    save()

    done_cs = sum(st[m]["cs"] == "done" for m in ms)
    done_pv = sum(st[m]["pv"] == "done" for m in ms)
    print(f"progress: clickstream {done_cs}/{len(ms)}, pageviews {done_pv}/{len(ms)}"
          + ("  ALL DONE" if done_cs == done_pv == len(ms) else ""))


if __name__ == "__main__":
    main()
