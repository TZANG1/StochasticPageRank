"""
subgraph_links.py — build the link edge list for a chosen subset of Wikipedia articles.

SUPERSEDED by code/linkgraph_extract.py. This version only reads rows on the
"INSERT INTO" line, so it finds nothing in 2025-26 dumps (one row per line), and it
does not follow pages renamed after the subset was chosen. Kept for reference.

WHAT IT DOES
  Given a list of article titles (your subgraph), it reads four files from the SAME
  enwiki dump date (https://dumps.wikimedia.org/enwiki/<date>/) and writes every
  link A -> B where both A and B are in your subset, using article NAMES, not IDs.

  Why four files? Since 2024 the pagelinks table no longer stores the target's title:
    pagelinks.pl_from      -> page.page_id        (source page ID)
    pagelinks.pl_target_id -> linktarget.lt_id    (target ID -> title)
  and links that point at a redirect (e.g. "USA") must be mapped to the real
  article ("United_States") via the redirect table.

USAGE
  python subgraph_links.py --titles subset.txt --dump-dir ./enwiki-20241101 --out edges.csv

  subset.txt: one article title per line, spaces or underscores both fine.
  dump-dir must contain:
    *-page.sql.gz  *-linktarget.sql.gz  *-redirect.sql.gz  *-pagelinks.sql.gz

OUTPUT
  edges.csv            columns: source,target   (deduplicated, no self-links)
  edges.csv.log.txt    row counts at every step (paste into LOG.md / report)

NOTES
  - Streams the .gz files; never loads a whole table. Memory stays small because
    only rows touching the subset are kept.
  - Article namespace only (namespace 0).
  - The pagelinks pass is the slow one (enwiki: expect tens of minutes to ~hours).
"""

import argparse
import csv
import glob
import gzip
import os
import re

# A row starts like (123,0,'Some_Title',...  -> captures id, namespace, title.
# Used for page, linktarget and redirect, whose first 3 columns are id, namespace, title
# (checked against the CREATE TABLE statement before parsing, see check_columns()).
ID_NS_TITLE = re.compile(r"\((\d+),(-?\d+),'((?:[^'\\]|\\.)*)'")
INT_TRIPLE = re.compile(r"\((\d+),(\d+),(\d+)\)")  # pagelinks rows: three integers
UNESCAPE = re.compile(r"\\(.)")


def norm(title):
    """Canonical title form used everywhere: underscores, first letter upper-case."""
    t = title.strip().replace(" ", "_")
    return t[:1].upper() + t[1:]


def find_file(dump_dir, table):
    hits = glob.glob(os.path.join(dump_dir, f"*-{table}.sql.gz"))
    if len(hits) != 1:
        raise SystemExit(f"Expected exactly one *-{table}.sql.gz in {dump_dir}, found {hits}")
    return hits[0]


def read_lines(path):
    """Yield (columns, insert_line). columns = column names from CREATE TABLE."""
    columns = []
    in_create = False
    with gzip.open(path, "rt", encoding="utf-8", errors="replace") as f:
        for line in f:
            if line.startswith("CREATE TABLE"):
                in_create = True
                continue
            if in_create:
                m = re.match(r"\s+`(\w+)`", line)
                if m:
                    columns.append(m.group(1))
                elif line.startswith(")"):
                    in_create = False
                continue
            if line.startswith("INSERT INTO"):
                yield columns, line


def check_columns(columns, expected, path):
    if columns[: len(expected)] != expected:
        raise SystemExit(f"{path}: expected leading columns {expected}, got {columns[:5]}")


def rows_id_ns_title(path, expected_cols):
    for cols, line in read_lines(path):
        check_columns(cols, expected_cols, path)
        for m in ID_NS_TITLE.finditer(line):
            yield int(m.group(1)), int(m.group(2)), UNESCAPE.sub(r"\1", m.group(3))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--titles", required=True)
    ap.add_argument("--dump-dir", required=True)
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    log = []

    def note(msg):
        print(msg)
        log.append(msg)

    with open(a.titles, encoding="utf-8") as f:
        subset = {norm(t) for t in f if t.strip()}
    note(f"subset titles: {len(subset)}")

    # 1. redirect: redirect page ID -> target title (keep only targets in subset)
    redirect_target = {}
    for rd_from, ns, title in rows_id_ns_title(
        find_file(a.dump_dir, "redirect"), ["rd_from", "rd_namespace", "rd_title"]
    ):
        if ns == 0 and title in subset:
            redirect_target[rd_from] = title
    note(f"redirects pointing into subset: {len(redirect_target)}")

    # 2. page: subset title -> page ID; redirect page ID -> its own title
    title_to_id = {}
    alias_to_title = {}  # any title that should resolve to a subset article
    for pid, ns, title in rows_id_ns_title(
        find_file(a.dump_dir, "page"), ["page_id", "page_namespace", "page_title"]
    ):
        if ns != 0:
            continue
        if title in subset:
            title_to_id[title] = pid
        elif pid in redirect_target:
            alias_to_title[title] = redirect_target[pid]
    for t in title_to_id:
        alias_to_title[t] = t
    missing = sorted(subset - set(title_to_id))
    note(f"subset titles found in page table: {len(title_to_id)} (missing: {len(missing)})")
    if missing:
        note("  first missing: " + ", ".join(missing[:20]))
    id_to_title = {pid: t for t, pid in title_to_id.items()}

    # 3. linktarget: target ID -> subset title (direct or via redirect)
    target_to_title = {}
    for lt_id, ns, title in rows_id_ns_title(
        find_file(a.dump_dir, "linktarget"), ["lt_id", "lt_namespace", "lt_title"]
    ):
        if ns == 0 and title in alias_to_title:
            target_to_title[lt_id] = alias_to_title[title]
    note(f"linktarget IDs resolving into subset: {len(target_to_title)}")

    # 4. pagelinks: keep links whose source and target are both in the subset
    path = find_file(a.dump_dir, "pagelinks")
    edges = set()
    scanned = 0
    pos = None
    for cols, line in read_lines(path):
        if pos is None:
            pos = (cols.index("pl_from"), cols.index("pl_target_id"))
        for m in INT_TRIPLE.finditer(line):
            scanned += 1
            src = int(m.group(pos[0] + 1))
            tgt = int(m.group(pos[1] + 1))
            if src in id_to_title and tgt in target_to_title:
                s, t = id_to_title[src], target_to_title[tgt]
                if s != t:
                    edges.add((s, t))
    note(f"pagelinks rows scanned: {scanned}")
    note(f"edges inside subset (deduped, no self-links): {len(edges)}")
    no_out = len(title_to_id) - len({s for s, _ in edges})
    note(f"subset pages with no out-links inside subset (dangling): {no_out}")

    with open(a.out, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["source", "target"])
        w.writerows(sorted(edges))
    with open(a.out + ".log.txt", "w", encoding="utf-8") as f:
        f.write("\n".join(log) + "\n")
    note(f"wrote {a.out}")


if __name__ == "__main__":
    main()
