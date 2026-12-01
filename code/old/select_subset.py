"""
select_subset.py — pick the subgraph (set of articles) for the project.

SUPERSEDED by code/select_subset_staged.py (same recipe, run in stages so it fits in
little memory). Kept for reference.

RECIPE (all numbers are flags you can change)
  1. Election seeds: hand-picked election pages (seeds.txt).
  2. Control seeds: from a hand-picked pool of stable, non-political pages
     (control_pool.txt), pick one control per election seed, matched 1:1 on
     pre-election traffic (log10 mean views over --pre-months).
  3. Hop 1: for each seed (both groups), its top K1 neighbours by clicks, in AND
     out, using clickstream 'link' rows from the event-window months.
  4. Hop 2: for each hop-1 page, its top K2 neighbours (same rule).
     -> both groups get the SAME neighbourhood structure, so surge propagation
        can be compared seed-to-seed, hop-1-to-hop-1, hop-2-to-hop-2.
  5. Pages reachable from both groups are assigned to the election group.
  6. Floor: keep only pages with >= FLOOR views in EVERY month of the full study
     period, so the state space is identical in every month.
  Main_Page is always dropped (a portal, not an article people browse from).

  "Views" here = sum of all clickstream n flowing INTO a page that month
  (link + search + external + empty referrer). The pageviews API is pulled later,
  only for the final subset, as a cross-check.

USAGE
  python select_subset.py --seeds seeds.txt --control-pool control_pool.txt \
      --window clickstream-enwiki-2024-09.tsv.gz clickstream-enwiki-2024-10.tsv.gz ... \
      --pre-months clickstream-enwiki-2024-01.tsv.gz ... clickstream-enwiki-2024-08.tsv.gz \
      --all-months clickstream-enwiki-2023-01.tsv.gz ... clickstream-enwiki-2025-01.tsv.gz \
      --out subset.txt

  Clickstream files: https://dumps.wikimedia.org/other/clickstream/<YYYY-MM>/
  Format: tab-separated, no header: prev, curr, type, n

OUTPUT
  subset.txt           one title per line (feed to subgraph_links.py)
  subset.txt.csv       title, role, group, min/pre-period views, out-degree
  (log also prints the seed matches and an election-vs-control balance table)
  subset.txt.log.txt   counts at every step (for LOG.md / the report)
"""

import argparse
from collections import defaultdict

import numpy as np
import pandas as pd

COLS = ["prev", "curr", "type", "n"]
CHUNK = 5_000_000


def norm(t):
    t = t.strip().replace(" ", "_")
    return t[:1].upper() + t[1:]


def read_chunks(path):
    return pd.read_csv(path, sep="\t", names=COLS, dtype={"n": "int64"},
                       quoting=3, chunksize=CHUNK, keep_default_na=False)


def link_edges(paths):
    """Sum of link clicks per (prev, curr) over the given months."""
    parts = []
    for p in paths:
        for c in read_chunks(p):
            parts.append(c.loc[c["type"] == "link", ["prev", "curr", "n"]])
    df = pd.concat(parts)
    return df.groupby(["prev", "curr"], as_index=False)["n"].sum()


def monthly_views(path):
    """Total incoming clicks per page for one month."""
    total = defaultdict(int)
    for c in read_chunks(path):
        for k, v in c.groupby("curr")["n"].sum().items():
            total[k] += v
    return pd.Series(total)


def top_neighbours(edges, pages, k):
    """Top-k out-neighbours and top-k in-neighbours (by clicks) of each page."""
    out = edges[edges["prev"].isin(pages)]
    out = out.sort_values("n", ascending=False).groupby("prev").head(k)["curr"]
    inc = edges[edges["curr"].isin(pages)]
    inc = inc.sort_values("n", ascending=False).groupby("curr").head(k)["prev"]
    return set(out) | set(inc)


def expand(edges, seeds, k1, k2):
    """Seeds -> hop1 -> hop2, identical rule for election and control groups."""
    hop1 = top_neighbours(edges, seeds, k1) - seeds
    hop2 = top_neighbours(edges, hop1, k2) - seeds - hop1
    return hop1, hop2


def match_controls(seeds, pool, pre_mean):
    """For each election seed, pick the unused pool page with the closest
    log mean pre-period views (1:1 nearest-neighbour matching, no replacement)."""
    logv = np.log10(pre_mean.clip(lower=1))
    available = [p for p in pool if p in logv.index and p not in seeds]
    chosen, pairs = set(), []
    for s in sorted(seeds, key=lambda t: -logv.get(t, 0)):  # match big seeds first
        cands = [p for p in available if p not in chosen]
        if not cands or s not in logv.index:
            continue
        best = min(cands, key=lambda p: abs(logv[p] - logv[s]))
        chosen.add(best)
        pairs.append((s, best, round(logv[s] - logv[best], 3)))
    return chosen, pairs


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--seeds", required=True, help="election seed titles")
    ap.add_argument("--control-pool", required=True,
                    help="candidate control titles from stable, non-political topics")
    ap.add_argument("--window", nargs="+", required=True, help="event-window months for expansion")
    ap.add_argument("--pre-months", nargs="+", required=True,
                    help="pre-election months used to match controls on traffic (e.g. 2024-01..08)")
    ap.add_argument("--all-months", nargs="+", required=True, help="every month in the study")
    ap.add_argument("--k1", type=int, default=50)
    ap.add_argument("--k2", type=int, default=10)
    ap.add_argument("--floor", type=int, default=1000)
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    log = []

    def note(m):
        print(m)
        log.append(m)

    def read_titles(path):
        return {norm(t) for t in open(path, encoding="utf-8") if t.strip()}

    seeds, pool = read_titles(a.seeds), read_titles(a.control_pool)
    note(f"election seeds: {len(seeds)}   control pool: {len(pool)}")

    edges = link_edges(a.window)
    note(f"link edges in window months: {len(edges)}")
    known = set(edges["prev"]) | set(edges["curr"])
    for name, s in [("election seeds", seeds), ("control pool", pool)]:
        bad = sorted(s - known)
        if bad:
            note(f"{name} not found in clickstream (check spelling): {bad}")
    seeds &= known
    pool &= known

    views = pd.DataFrame({p: monthly_views(p) for p in a.all_months}).fillna(0)
    note(f"pages with any views across {len(a.all_months)} months: {len(views)}")
    pre_mean = views[a.pre_months].mean(axis=1)

    ctrl_seeds, pairs = match_controls(seeds, pool, pre_mean)
    note(f"control seeds matched: {len(ctrl_seeds)} (1:1 on log10 pre-period views)")
    for s, c, d in pairs:
        note(f"  match: {s} <-> {c}   log10 gap {d:+}")

    e_hop1, e_hop2 = expand(edges, seeds, a.k1, a.k2)
    c_hop1, c_hop2 = expand(edges, ctrl_seeds, a.k1, a.k2)

    role = {}
    # control first, election overwrites: a page reachable from both counts as election
    for name, group in [("control-hop2", c_hop2), ("control-hop1", c_hop1),
                        ("control-seed", ctrl_seeds), ("election-hop2", e_hop2),
                        ("election-hop1", e_hop1), ("election-seed", seeds)]:
        for t in group:
            role[t] = name
    overlap = (c_hop1 | c_hop2 | ctrl_seeds) & (e_hop1 | e_hop2 | seeds)
    note(f"pages reachable from both groups (assigned to election): {len(overlap)}")
    role.pop("Main_Page", None)
    note(f"candidates before floor: {len(role)}")

    min_views = views.reindex(list(role)).fillna(0).min(axis=1)
    keep = min_views[min_views >= a.floor]
    note(f"kept after floor (>= {a.floor} views every month): {len(keep)}")
    final = pd.DataFrame({"title": keep.index,
                          "role": [role[t] for t in keep.index],
                          "group": [role[t].split("-")[0] for t in keep.index],
                          "min_monthly_views": keep.values.astype(int),
                          "pre_mean_views": pre_mean.reindex(keep.index).values.round()})
    outdeg = edges.groupby("prev")["curr"].nunique()
    final["window_out_degree"] = outdeg.reindex(final["title"]).fillna(0).astype(int).values
    note("by role: " + str(final["role"].value_counts().to_dict()))

    # balance check: are the two groups comparable?
    bal = final.groupby("group").agg(pages=("title", "size"),
                                     median_pre_views=("pre_mean_views", "median"),
                                     median_out_degree=("window_out_degree", "median"))
    note("balance check (election vs control):\n" + bal.to_string())
    for name, s in [("election seeds", seeds), ("control seeds", ctrl_seeds)]:
        lost = sorted(s - set(keep.index))
        if lost:
            note(f"{name} dropped by floor: {lost}")

    final.sort_values(["role", "title"]).to_csv(a.out + ".csv", index=False)
    with open(a.out, "w", encoding="utf-8") as f:
        f.write("\n".join(sorted(keep.index)) + "\n")
    with open(a.out + ".log.txt", "w", encoding="utf-8") as f:
        f.write("\n".join(log) + "\n")
    note(f"wrote {a.out}")


if __name__ == "__main__":
    main()
