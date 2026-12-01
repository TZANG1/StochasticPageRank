"""
compare_linkgraphs.py — how far is the clickstream-observed link graph (what U uses now)
from the true link graph (enwiki SQL dump)?

Edge sets are restricted to the pilot subset (32,339 pages):
  FULL   = links in the dump snapshot (2026-11-01)
  CS[m]  = clickstream 'link' rows with both ends in the subset, month m
Reported per month: sizes, overlap, share of true links the clickstream sees (recall),
share of clickstream links still present in 2026 (a time-drift indicator), and the
share of link CLICKS that travel over links present in 2026.

Model-side check (diagnostic only, not the fitted model): standard PageRank
(alpha=0.85, uniform teleport, dangling rows -> uniform) on the subset with
U from CS[2024-10] vs U from FULL, each compared with pi (Nov 2024 pageviews share).
"""
import argparse
import gzip
import json

import numpy as np
import pandas as pd
import scipy.sparse as sp
from scipy.stats import spearmanr

COLS = ["prev", "curr", "type", "n"]


def cs_links(path, S):
    df = pd.read_csv(path, sep="\t", names=COLS, quoting=3, keep_default_na=False,
                     dtype={"n": "int64"})
    df = df[(df["type"] == "link") & df["prev"].isin(S) & df["curr"].isin(S) & (df["prev"] != df["curr"])]
    return df.groupby(["prev", "curr"], as_index=False)["n"].sum()


def pagerank(edges, idx, alpha=0.85, tol=1e-12):
    n = len(idx)
    r = np.fromiter((idx[s] for s, _ in edges), int, len(edges))
    c = np.fromiter((idx[t] for _, t in edges), int, len(edges))
    A = sp.csr_matrix((np.ones(len(edges)), (r, c)), shape=(n, n))
    deg = np.asarray(A.sum(1)).ravel()
    dang = deg == 0
    P = sp.diags(np.where(dang, 0, 1 / np.maximum(deg, 1))) @ A   # row-stochastic on non-dangling
    x = np.full(n, 1 / n)
    for it in range(1000):
        x_new = alpha * (P.T @ x + x[dang].sum() / n) + (1 - alpha) / n
        if np.abs(x_new - x).sum() < tol:
            break
        x = x_new
    return x_new, int(dang.sum()), it


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--full", required=True)
    ap.add_argument("--subset", required=True)
    ap.add_argument("--pi", required=True)
    ap.add_argument("--cs", nargs="+", required=True, help="month=path pairs")
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    rep = {}

    sub = pd.read_csv(a.subset, keep_default_na=False)
    S = set(sub["title"])
    full = pd.read_csv(a.full, sep="\t", names=["prev", "curr"], quoting=3, keep_default_na=False)
    full = full[full["prev"].isin(S) & full["curr"].isin(S)]
    E_full = set(zip(full["prev"], full["curr"]))
    rep["subset_pages"] = len(S)
    rep["full_edges"] = len(E_full)
    deg_full = full.groupby("prev").size()

    rows = []
    cs_oct = None
    for item in a.cs:
        m, path = item.split("=")
        cs = cs_links(path, S)
        E = set(zip(cs["prev"], cs["curr"]))
        inter = E & E_full
        in_full = [(p, c) in E_full for p, c in zip(cs["prev"], cs["curr"])]
        clicks_in_full = cs.loc[in_full, "n"].sum() / cs["n"].sum()
        deg_cs = cs.groupby("prev").size()
        ratio = (deg_cs.reindex(deg_full.index).fillna(0) / deg_full)
        rows.append({"month": m, "cs_edges": len(E), "overlap": len(inter),
                     "recall_of_true_links": len(inter) / len(E_full),
                     "cs_links_still_in_2026": len(inter) / len(E),
                     "clicks_on_links_in_2026": clicks_in_full,
                     "median_outdeg_ratio_cs_over_full": ratio.median(),
                     "pages_with_no_cs_outlink": len(S) - cs["prev"].nunique()})
        if m == "2024-10":
            cs_oct = E
    tab = pd.DataFrame(rows)
    rep["by_month"] = tab.to_dict("records")
    rep["pages_with_no_full_outlink"] = len(S) - full["prev"].nunique()

    # degree view for the pilot month
    idx = {t: i for i, t in enumerate(sorted(S))}
    pi = pd.read_csv(a.pi, keep_default_na=False).set_index("title")["pi"].reindex(sorted(S)).fillna(0).values
    pr_full, d_full, it1 = pagerank(sorted(E_full), idx)
    pr_cs, d_cs, it2 = pagerank(sorted(cs_oct), idx)

    def cmp(x, y):
        top = lambda v, k: set(np.argsort(-v)[:k])
        return {"spearman": float(spearmanr(x, y).correlation),
                "L1": float(np.abs(x - y).sum()),
                "top100_overlap": len(top(x, 100) & top(y, 100)) / 100,
                "top1000_overlap": len(top(x, 1000) & top(y, 1000)) / 1000}
    rep["pagerank"] = {
        "dangling_full": d_full, "dangling_cs_oct": d_cs,
        "PR(U_cs_oct) vs PR(U_full)": cmp(pr_cs, pr_full),
        "PR(U_full) vs pi_nov": cmp(pr_full, pi),
        "PR(U_cs_oct) vs pi_nov": cmp(pr_cs, pi),
    }
    pd.DataFrame({"title": sorted(S), "pr_full": pr_full, "pr_cs_oct": pr_cs, "pi_nov": pi}) \
        .to_csv(a.out + ".pagerank.csv", index=False)
    tab.to_csv(a.out + ".by_month.csv", index=False)
    json.dump(rep, open(a.out + ".json", "w"), indent=1, default=float)
    print(tab.to_string(index=False))
    print(json.dumps(rep["pagerank"], indent=1, default=float))
    print("full edges:", len(E_full), " pages with no out-link in full graph:", rep["pages_with_no_full_outlink"])


if __name__ == "__main__":
    main()
