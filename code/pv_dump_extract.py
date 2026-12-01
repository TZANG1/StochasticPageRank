"""
pv_dump_extract.py — monthly pageviews for a set of titles from the Wikimedia
"pageview_complete" monthly dump (pageviews-YYYYMM-user.bz2, ~3.5 GB, agent=user).

Why the dump: the pageviews API throttles hard (from Claude's sandbox ~0.3 req/s; from a
laptop browser ~5-11 req/s with many 429s), so 32k pages would take hours. The dump is
one download per month.

How: decompress with indexed_bzip2 (parallel, seekable). Resumable: it saves the block
index and the decompressed offset after each run, so it can be re-run in short commands
until it prints DONE. Lines are sorted by wiki, so it skips everything before
"en.wikipedia" quickly and stops after it.

Dump line format (space-separated):
  wiki_code  page_title  page_id  access_method  monthly_total  hourly_counts
  e.g. "en.wikipedia Earth 9228 desktop 123456 A1B2..."
Output (tsv): title, access_method, views   (one row per access method)
Also writes <out>.pageviews.tsv when DONE: title, views (all access methods summed),
status (ok | missing), in the format build_month_inputs.py --pageviews expects.

USAGE
  python pv_dump_extract.py --dump pageviews-202411-user.bz2 --titles subset.txt \
      --out pv_202411_raw.tsv --budget 150
"""
import argparse
import json
import os
import subprocess
import time

import shutil

import indexed_bzip2 as ibz2

WIKI = b"en.wikipedia"
CHUNK = 64 << 20  # 64 MB of decompressed text per read


# Note: titles containing '"' are written as "A_\"B\"_C" in BOTH the clickstream and this
# dump (checked 2026-11-17), so titles are matched exactly as they appear in the subset.
# (The pageviews API, by contrast, needs them unescaped — see fetch_pageviews.py.)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dump", required=True)
    ap.add_argument("--titles", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--budget", type=float, default=150)
    ap.add_argument("--threads", type=int, default=4)
    a = ap.parse_args()
    state_path, index_path = a.out + ".state.json", a.out + ".bz2index"
    st = json.load(open(state_path)) if os.path.exists(state_path) else {"offset": 0, "done": False}
    if st["done"]:
        print("DONE (already)")
        print("REASON past_en")
        return

    # title list in the dump's spelling, for mawk
    tfile = a.out + ".titles"
    if not os.path.exists(tfile):
        with open(tfile, "w", encoding="utf-8") as f:
            for t in open(a.titles, encoding="utf-8"):
                if t.strip():
                    f.write(t.rstrip("\n") + "\n")

    t0 = time.time()
    f = ibz2.open(a.dump, parallelization=a.threads)
    # The block index is only a speed-up. On macOS export_index can leave an empty file,
    # and an index from an earlier, shorter download doesn't match the file any more —
    # importing either crashes ("May not clear offsets"), so skip it in those cases.
    if os.path.exists(index_path) and os.path.getsize(index_path) > 0 and st["offset"] > 0:
        try:
            f.import_index(index_path)
        except Exception as e:
            print("index import skipped:", e)
            f.close()
            f = ibz2.open(a.dump, parallelization=a.threads)
    f.seek(st["offset"])
    awk = subprocess.Popen(
        [shutil.which("mawk") or "awk", "NR==FNR{s[$0];next} $1==\"en.wikipedia\" && ($2 in s){print $2\"\\t\"$4\"\\t\"$5}",
         tfile, "-"], stdin=subprocess.PIPE, stdout=open(a.out, "ab"))
    offset, leftover, seen_en, done = st["offset"], b"", st.get("seen_en", False), False
    reason = "budget"
    while time.time() - t0 < a.budget:
        try:
            buf = f.read(CHUNK)
        except Exception as e:  # truncated download: ran past the end of what we have
            print("read stopped:", type(e).__name__, e)
            buf = b""
        if not buf:
            reason = "eof"   # end of (possibly partial) file before leaving en.wikipedia
            break
        buf = leftover + buf
        cut = buf.rfind(b"\n") + 1
        lines, leftover = buf[:cut], buf[cut:]
        first_wiki = lines[:lines.find(b" ")]
        last_line = lines[lines.rfind(b"\n", 0, len(lines) - 1) + 1:]
        last_wiki = last_line[:last_line.find(b" ")]
        if last_wiki < WIKI:                 # whole chunk before en.wikipedia: skip
            offset += cut
            continue
        if first_wiki > WIKI:                # whole chunk after en.wikipedia: finished
            done = True
            reason = "past_en"
            break
        seen_en = True
        awk.stdin.write(lines)
        offset += cut
    awk.stdin.close()
    awk.wait()
    try:
        f.export_index(index_path)
    except Exception as e:  # index is only a speed-up
        print("index export failed:", e)
    f.close()
    json.dump({"offset": offset, "done": done, "seen_en": seen_en}, open(state_path, "w"))
    if done:
        tot = {}
        for line in open(a.out, encoding="utf-8"):
            t, _, v = line.rstrip("\n").split("\t")
            tot[t] = tot.get(t, 0) + int(v)
        n_ok = 0
        with open(a.out + ".pageviews.tsv", "w", encoding="utf-8") as g:
            for t in open(a.titles, encoding="utf-8"):
                t = t.rstrip("\n")
                if t:
                    ok = t in tot
                    n_ok += ok
                    g.write(f"{t}\t{tot.get(t, 0)}\t{'ok' if ok else 'missing'}\n")
        print(f"wrote {a.out}.pageviews.tsv: {n_ok} titles found")
    gb = offset / 1e9
    print(f"{'DONE' if done else 'PARTIAL'}: decompressed offset {gb:.2f} GB, "
          f"{time.time() - t0:.0f}s this run, in en.wikipedia region: {seen_en}")
    print(f"REASON {reason}")  # past_en = finished; eof = need more of the file; budget = re-run


if __name__ == "__main__":
    main()
