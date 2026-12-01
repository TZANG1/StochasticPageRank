"""
linkgraph_extract.py — true link graph among our candidate pages from one enwiki SQL dump
(page, redirect, linktarget, pagelinks of the SAME date), written in 2024 clickstream titles.

Why not subgraph_links.py as-is: (1) titles that were renamed after 2024 are redirects in a
2026 dump — we follow them to the current page and map links back to the 2024 title;
(2) the pagelinks table (~7 GB gz, billions of rows) is filtered with mawk, not Python.

Steps
  1 redirect   rd_from -> target title (namespace 0)
  2 page       candidate title -> page id; candidates that are now redirects = renamed
  3 page again ids/titles of renamed pages' new titles and of every redirect into our pages
  4 linktarget lt_id whose title resolves (directly or via redirect) to a candidate
  5 pagelinks  keep rows with source id = a candidate page and target id from step 4
Output: edges_<date>.tsv  (source, target in clickstream spelling; deduped; no self-links)
        <out>.log.txt     counts at every step
"""
import argparse
import re
import subprocess
import time

ROW = re.compile(rb"\((\d+),(-?\d+),'((?:[^'\\]|\\.)*)'(?:,(\d))?")
UNESC = re.compile(rb"\\(.)")
t0 = time.time()


def clickstream_to_real(t):
    # clickstream/pageview dumps write titles containing '"' as "A_\"B\"_C"
    if len(t) > 1 and t[0] == '"' and t[-1] == '"':
        t = t[1:-1].replace('\\"', '"')
    return t


def rows(path):
    """Yield (id, ns, title, flag) from an SQL dump whose first columns are id, ns, title."""
    p = subprocess.Popen(["zcat", path], stdout=subprocess.PIPE, bufsize=1 << 24)
    # Two dump layouts: older dumps put all rows on the INSERT line; 2025-26 dumps put
    # "INSERT INTO ... VALUES" alone and then one "(row)," per line. Handle both.
    for line in p.stdout:
        if not (line.startswith(b"(") or line.startswith(b"INSERT INTO")):
            continue
        for m in ROW.finditer(line):
            yield (int(m.group(1)), int(m.group(2)),
                   UNESC.sub(rb"\1", m.group(3)).decode("utf-8", "replace"),
                   m.group(4))
    p.wait()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dump-dir", required=True)
    ap.add_argument("--date", required=True)
    ap.add_argument("--titles", required=True)
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    f = lambda t: f"{a.dump_dir}/enwiki-{a.date}-{t}.sql.gz"
    logf = open(a.out + ".log.txt", "w")

    def note(m):
        m = f"[{time.time() - t0:6.0f}s] {m}"
        print(m, flush=True)
        logf.write(m + "\n")
        logf.flush()

    raw = [t.rstrip("\n") for t in open(a.titles, encoding="utf-8") if t.strip()]
    real2raw = {clickstream_to_real(t): t for t in raw}
    note(f"candidate titles: {len(raw)}")

    # 1 redirects (all of namespace 0)
    rd = {}
    for rid, ns, title, _ in rows(f("redirect")):
        if ns == 0:
            rd[rid] = title
    note(f"redirects (ns0) in dump: {len(rd)}")

    # 2 page pass: find our titles
    cid, renamed = {}, {}
    for pid, ns, title, isr in rows(f("page")):
        if ns == 0 and title in real2raw:
            cid[title] = pid
            if isr == b"1":
                renamed[title] = rd.get(pid)
    missing = sorted(set(real2raw) - set(cid))
    note(f"candidates found in page table: {len(cid)}; missing (deleted?): {len(missing)}; "
         f"now redirects (renamed/merged): {len(renamed)}")
    note("  missing e.g.: " + ", ".join(missing[:15]))

    # canonical 2026 title -> 2024 candidate (raw clickstream spelling)
    canon = {}
    merged = 0
    for real, raw_t in real2raw.items():
        if real not in cid:
            continue
        if real in renamed:
            new = renamed[real]
            if new is None:
                continue
            if new in real2raw:          # merged into another candidate: that one keeps it
                merged += 1
                continue
            canon.setdefault(new, raw_t)
        else:
            canon[real] = raw_t
    note(f"renamed candidates merged into another candidate (dropped as separate page): {merged}")

    # 3 page pass 2: ids of new titles + titles of every redirect pointing at a canonical title
    alias_ids = {rid: t for rid, t in rd.items() if t in canon}
    del rd
    src = {cid[r]: canon[r] for r in canon if r in cid and r not in renamed}
    resolve = dict(canon)
    need_new = {t for t in canon if t not in cid}
    for pid, ns, title, isr in rows(f("page")):
        if ns != 0:
            continue
        if pid in alias_ids:
            resolve.setdefault(title, canon[alias_ids[pid]])
        if title in need_new and isr != b"1":
            src[pid] = canon[title]
    note(f"source page ids: {len(src)}; titles resolving to candidates (incl. redirects): {len(resolve)}")

    # 4 linktarget
    tgt = {}
    for lt, ns, title, _ in rows(f("linktarget")):
        if ns == 0 and title in resolve:
            tgt[lt] = resolve[title]
    note(f"linktarget ids resolving to candidates: {len(tgt)}")

    # 5 pagelinks via mawk: rows (pl_from, pl_from_namespace, pl_target_id)
    # (set WAIT_MD5=1 to wait for a parallel download + md5 check that writes
    #  <pagelinks file>.md5ok — how the 2026-11 run was chained; not needed otherwise)
    import os
    while os.environ.get("WAIT_MD5") and not os.path.exists(f("pagelinks") + ".md5ok"):
        time.sleep(20)
    with open(a.out + ".src_ids", "w") as g:
        g.write("\n".join(map(str, src)) + "\n")
    with open(a.out + ".tgt_ids", "w") as g:
        g.write("\n".join(map(str, tgt)) + "\n")
    awk = r'''
    FILENAME==ARGV[1] {s[$1]; next}
    FILENAME==ARGV[2] {t[$1]; next}
    /^\(/ {   # 2025-26 layout: one "(from,ns,target)," per line
        x = $0; gsub(/[()\r;]/, "", x); sub(/,$/, "", x); split(x, c, ","); scanned++
        if ((c[1] in s) && (c[3] in t)) print c[1] "\t" c[3]
        next
    }
    /^INSERT INTO/ {   # older layout: all rows on the INSERT line
        sub(/^INSERT INTO `pagelinks` VALUES ?\(?/, ""); sub(/\);[ \r]*$/, "")
        if ($0 == "") next
        n = split($0, r, /\),\(/)
        for (i = 1; i <= n; i++) { split(r[i], c, ","); scanned++
            if ((c[1] in s) && (c[3] in t)) print c[1] "\t" c[3] }
    }
    END { print scanned > "/dev/stderr" }'''
    cmd = f"zcat {f('pagelinks')} | mawk '{awk}' {a.out}.src_ids {a.out}.tgt_ids - > {a.out}.pairs"
    r = subprocess.run(["bash", "-c", cmd], capture_output=True, text=True)
    note(f"pagelinks rows scanned: {r.stderr.strip()}")
    edges = set()
    for line in open(a.out + ".pairs"):
        s, t = line.split()
        a_, b_ = src[int(s)], tgt[int(t)]
        if a_ != b_:
            edges.add((a_, b_))
    with open(a.out, "w", encoding="utf-8") as g:
        for s, t in sorted(edges):
            g.write(f"{s}\t{t}\n")
    note(f"edges among candidates (deduped, no self-links): {len(edges)}")
    note(f"candidates with >=1 out-link inside the candidate set: {len({s for s, _ in edges})}")


if __name__ == "__main__":
    main()
