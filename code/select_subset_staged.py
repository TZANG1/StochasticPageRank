"""
select_subset_staged.py — same recipe as select_subset.py, run in stages so it fits
in ~3 GB RAM and short commands. Each stage reads small pre-filtered files made by
cs_tools.sh instead of whole months.

RECIPE (unchanged from select_subset.py v2)
  1. Election seeds (seeds.txt); control seeds = 1:1 nearest match from
     control_pool.txt on log10 mean pre-period views.
  2. Hop 1: each seed's top K1 in- and out-neighbours by link clicks summed over the
     window months. Hop 2: each hop-1 page's top K2 (same rule). Same rule for both groups.
  3. Pages reachable from both groups -> election. Main_Page dropped.
  4. Floor: >= FLOOR views in every FLOOR month. Per TZ (2026-11-17) the floor applies
     to the election window only, so FLOOR months = window months.
  "Views" = total clickstream n flowing into the page that month (all types).

STAGES (WORK = working dir; filtered files named <tag>_<YYYY-MM>.tsv)
  stage1  needs inflow_seedpool_<m>.tsv (all pre + window months),
                links_seedpool_<m>.tsv (window months)
          -> matches, hop1.txt
  stage2  needs links_hop1_<m>.tsv (window months)        -> candidates.txt
  stage3  needs inflow_cand_<m>.tsv (window months)       -> subset.txt (+ .csv, .log.txt)
"""

import argparse
import json
import os

import numpy as np
import pandas as pd

COLS = ["prev", "curr", "type", "n"]


def norm(t):
    t = t.strip().replace(" ", "_")
    return t[:1].upper() + t[1:]


def read_titles(path):
    return {norm(t) for t in open(path, encoding="utf-8") if t.strip()}


def write_titles(path, titles):
    with open(path, "w", encoding="utf-8") as f:
        f.write("\n".join(sorted(titles)) + "\n")


def read_rows(path):
    return pd.read_csv(path, sep="\t", names=COLS, dtype={"n": "int64"},
                       quoting=3, keep_default_na=False)


def read_inflow(path):
    s = pd.read_csv(path, sep="\t", names=["title", "views"], quoting=3,
                    keep_default_na=False, dtype={"views": "int64"})
    return s.set_index("title")["views"]


def window_edges(work, tag, months):
    """Link clicks per (prev, curr), summed over the window months."""
    parts = [read_rows(f"{work}/links_{tag}_{m}.tsv")[["prev", "curr", "n"]] for m in months]
    return pd.concat(parts).groupby(["prev", "curr"], as_index=False)["n"].sum()


def top_neighbours(edges, pages, k):
    out = edges[edges["prev"].isin(pages)]
    out = out.sort_values("n", ascending=False).groupby("prev").head(k)["curr"]
    inc = edges[edges["curr"].isin(pages)]
    inc = inc.sort_values("n", ascending=False).groupby("curr").head(k)["prev"]
    return set(out) | set(inc)


def match_controls(seeds, pool, pre_mean):
    logv = np.log10(pre_mean.clip(lower=1))
    available = [p for p in pool if p in logv.index and p not in seeds]
    chosen, pairs = set(), []
    for s in sorted(seeds, key=lambda t: -logv.get(t, 0)):  # match big seeds first
        cands = [p for p in available if p not in chosen]
        if not cands or s not in logv.index:
            continue
        best = min(cands, key=lambda p: abs(logv[p] - logv[s]))
        chosen.add(best)
        pairs.append((s, best, round(float(logv[s] - logv[best]), 3)))
    return chosen, pairs


class Log:
    def __init__(self, path):
        self.path = path

    def __call__(self, m):
        print(m)
        with open(self.path, "a", encoding="utf-8") as f:
            f.write(m + "\n")


def stage1(a, note):
    seeds, pool = read_titles(a.seeds), read_titles(a.control_pool)
    note(f"[stage1] election seeds: {len(seeds)}   control pool: {len(pool)}")
    edges = window_edges(a.work, "seedpool", a.window)
    known = set(edges["prev"]) | set(edges["curr"])
    for name, s in [("election seeds", seeds), ("control pool", pool)]:
        bad = sorted(s - known)
        if bad:
            note(f"{name} not found in window link clicks (check spelling): {bad}")
    seeds &= known
    pool &= known

    views = pd.DataFrame({m: read_inflow(f"{a.work}/inflow_seedpool_{m}.tsv")
                          for m in a.pre}).fillna(0)
    pre_mean = views.mean(axis=1)
    ctrl, pairs = match_controls(seeds, pool, pre_mean)
    note(f"control seeds matched: {len(ctrl)} (1:1 on log10 mean views {a.pre[0]}..{a.pre[-1]})")
    for s, c, d in pairs:
        note(f"  match: {s} <-> {c}   log10 gap {d:+}")
    big = [p for p in pairs if abs(p[2]) > 0.3]
    note(f"matches with |log10 gap| > 0.3 (i.e. >2x traffic difference): {len(big)}")

    e_hop1 = top_neighbours(edges, seeds, a.k1) - seeds
    c_hop1 = top_neighbours(edges, ctrl, a.k1) - ctrl
    note(f"hop1: election {len(e_hop1)}, control {len(c_hop1)}")
    state = {"seeds": sorted(seeds), "ctrl": sorted(ctrl), "e_hop1": sorted(e_hop1),
             "c_hop1": sorted(c_hop1), "pre_mean": pre_mean.round().to_dict()}
    json.dump(state, open(f"{a.work}/state1.json", "w"))
    write_titles(f"{a.work}/hop1.txt", e_hop1 | c_hop1)


def stage2(a, note):
    st = json.load(open(f"{a.work}/state1.json"))
    seeds, ctrl = set(st["seeds"]), set(st["ctrl"])
    e_hop1, c_hop1 = set(st["e_hop1"]), set(st["c_hop1"])
    edges = window_edges(a.work, "hop1", a.window)
    note(f"[stage2] link edges touching hop1 pages (window): {len(edges)}")
    e_hop2 = top_neighbours(edges, e_hop1, a.k2) - seeds - e_hop1
    c_hop2 = top_neighbours(edges, c_hop1, a.k2) - ctrl - c_hop1
    note(f"hop2: election {len(e_hop2)}, control {len(c_hop2)}")
    role = {}
    for name, group in [("control-hop2", c_hop2), ("control-hop1", c_hop1),
                        ("control-seed", ctrl), ("election-hop2", e_hop2),
                        ("election-hop1", e_hop1), ("election-seed", seeds)]:
        for t in group:
            role[t] = name
    overlap = (c_hop1 | c_hop2 | ctrl) & (e_hop1 | e_hop2 | seeds)
    note(f"pages reachable from both groups (assigned to election): {len(overlap)}")
    role.pop("Main_Page", None)
    note(f"candidates before floor: {len(role)}")
    # out-degree over window link clicks, for the balance table
    outdeg = edges.groupby("prev")["curr"].nunique()
    st["role"] = role
    st["outdeg"] = {t: int(outdeg.get(t, 0)) for t in role}
    json.dump(st, open(f"{a.work}/state2.json", "w"))
    write_titles(f"{a.work}/candidates.txt", set(role))


def stage3(a, note):
    st = json.load(open(f"{a.work}/state2.json"))
    role = st["role"]
    views = pd.DataFrame({m: read_inflow(f"{a.work}/inflow_cand_{m}.tsv")
                          for m in a.window}).reindex(list(role)).fillna(0)
    min_views = views.min(axis=1)
    keep = min_views[min_views >= a.floor]
    note(f"[stage3] kept after floor (>= {a.floor} views every month {a.window[0]}..{a.window[-1]}): {len(keep)}")
    pre = pd.Series(st["pre_mean"])
    final = pd.DataFrame({"title": keep.index,
                          "role": [role[t] for t in keep.index],
                          "group": [role[t].split("-")[0] for t in keep.index],
                          "min_window_views": keep.values.astype(int),
                          "pre_mean_views": pre.reindex(keep.index).values,
                          "window_out_degree": [st["outdeg"].get(t, 0) for t in keep.index]})
    note("by role: " + str(final["role"].value_counts().to_dict()))
    bal = final.groupby("group").agg(pages=("title", "size"),
                                     median_min_window_views=("min_window_views", "median"),
                                     median_out_degree=("window_out_degree", "median"))
    note("balance check (election vs control):\n" + bal.to_string())
    note("(pre_mean_views is filled for seeds only; hop pages were not pulled for pre-months)")
    for name, s in [("election seeds", st["seeds"]), ("control seeds", st["ctrl"])]:
        lost = sorted(set(s) - set(keep.index))
        if lost:
            note(f"{name} dropped by floor: {lost}")
    final.sort_values(["role", "title"]).to_csv(a.out + ".csv", index=False)
    write_titles(a.out, set(keep.index))
    note(f"wrote {a.out} ({len(keep)} titles)")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("stage", choices=["stage1", "stage2", "stage3"])
    ap.add_argument("--work", required=True)
    ap.add_argument("--seeds")
    ap.add_argument("--control-pool")
    ap.add_argument("--window", nargs="+", required=True, help="YYYY-MM months")
    ap.add_argument("--pre", nargs="+", help="YYYY-MM pre-period months (stage1)")
    ap.add_argument("--k1", type=int, default=50)
    ap.add_argument("--k2", type=int, default=10)
    ap.add_argument("--floor", type=int, default=1000)
    ap.add_argument("--out")
    a = ap.parse_args()
    note = Log(os.path.join(a.work, "subset.log.txt"))
    {"stage1": stage1, "stage2": stage2, "stage3": stage3}[a.stage](a, note)


if __name__ == "__main__":
    main()
