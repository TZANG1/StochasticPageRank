"""
build_month_inputs.py — cleaned model inputs for one evaluation month t.

  P(theta) = alpha[(1-beta) U + beta C_{t-1}] + (1-alpha) 1 v(gamma)^T

Anti-circularity: U, C and v come from month t-1's clickstream; pi comes from month t.

INPUTS
  --subset     subset csv from select_subset_staged.py (title, role, group, ...)
  --rows-prev  clickstream rows for month t-1 touching the subset (cs_tools.sh rows)
  --pageviews  fetch_pageviews.py output for month t
  --inflow     clickstream inflow per subset page for month t (cs_tools.sh inflow), cross-check

OUTPUTS (in --out), indices refer to pages.csv
  pages.csv      idx, title, group, role
  U.csv          src, dst, prob       uniform over within-subset out-links seen as 'link' rows in t-1
  C.csv          src, dst, clicks, prob   counted link clicks in t-1, row-normalized within subset
  rows.csv       per page: out-degree in U, link clicks out (all targets), clicks out within subset,
                 leakage share, dangling flags
  v.csv          per page: entry counts by referrer (search / external / empty / internal / other),
                 nonlink_article (type 'other'), entry_total, v = entry_total share
  pi.csv         per page: API views month t, pi (share within subset), clickstream inflow, ratio
  validation.txt every check with its result

DEFINITIONS (pilot; flagged OPEN in LOG.md)
  - U: pilot uses link edges observed in clickstream (>10 clicks/month threshold), not the
    true link graph -> lower bound on out-links.
  - v (gamma=1 end): entries from outside Wikipedia articles = rows with type 'external'
    (prev in other-search/-external/-empty/-internal/-other). Type 'other' (article ->
    article with no link) is recorded but NOT counted in v.
  - Dangling: a page with no within-subset out-links (U) or no within-subset clicks (C).
    Rows left empty here; the model step decides the fix (usual: replace by v).
"""
import argparse
import os

import numpy as np
import pandas as pd

COLS = ["prev", "curr", "type", "n"]
ENTRY = ["other-search", "other-external", "other-empty", "other-internal", "other-other"]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--subset", required=True)
    ap.add_argument("--rows-prev", required=True)
    ap.add_argument("--pageviews", required=True)
    ap.add_argument("--inflow", required=True)
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)
    checks = []

    def check(name, ok, detail=""):
        line = f"[{'PASS' if ok else 'FAIL'}] {name}" + (f" — {detail}" if detail else "")
        print(line)
        checks.append(line)

    def info(line):
        print(line)
        checks.append("       " + line)

    # pages
    pages = pd.read_csv(a.subset, keep_default_na=False)[["title", "group", "role"]]
    pages = pages.sort_values("title").reset_index(drop=True)
    pages.insert(0, "idx", range(len(pages)))
    pages.to_csv(f"{a.out}/pages.csv", index=False)
    idx = dict(zip(pages["title"], pages["idx"]))
    S = set(idx)
    check("titles unique", pages["title"].is_unique, f"{len(pages)} pages")

    rows = pd.read_csv(a.rows_prev, sep="\t", names=COLS, dtype={"n": "int64"},
                       quoting=3, keep_default_na=False)
    info(f"t-1 clickstream rows touching subset: {len(rows)}; types {rows['type'].value_counts().to_dict()}")
    check("no negative or zero counts", (rows["n"] > 0).all())
    # Data shows n = 10 rows exist, so the published threshold is effectively "n >= 10"
    # (docs say pairs with "10 or fewer" are removed; logged as a discrepancy).
    check("all counts >= 10 (clickstream privacy threshold)", (rows["n"] >= 10).all(),
          f"min n = {rows['n'].min()}")

    # --- link rows: U and C
    link = rows[rows["type"] == "link"]
    selfloops = (link["prev"] == link["curr"]).sum()
    info(f"self-loop link rows (prev == curr), dropped: {selfloops}")
    link = link[link["prev"] != link["curr"]]
    out_all = link[link["prev"].isin(S)].groupby("prev")["n"].sum()      # clicks out, any target
    inS = link[link["prev"].isin(S) & link["curr"].isin(S)]
    inS = inS.groupby(["prev", "curr"], as_index=False)["n"].sum()
    check("no duplicate (src,dst) pairs after merge", not inS.duplicated(["prev", "curr"]).any())

    src = inS["prev"].map(idx).values
    dst = inS["curr"].map(idx).values
    deg = inS.groupby("prev")["curr"].size()
    U = pd.DataFrame({"src": src, "dst": dst, "prob": 1.0 / inS["prev"].map(deg).values})
    rowsum_in = inS.groupby("prev")["n"].sum()
    C = pd.DataFrame({"src": src, "dst": dst, "clicks": inS["n"].values,
                      "prob": inS["n"].values / inS["prev"].map(rowsum_in).values})
    U.sort_values(["src", "dst"]).to_csv(f"{a.out}/U.csv", index=False)
    C.sort_values(["src", "dst"]).to_csv(f"{a.out}/C.csv", index=False)
    for name, M in [("U", U), ("C", C)]:
        rs = M.groupby("src")["prob"].sum()
        check(f"{name} rows sum to 1 (non-dangling rows)", np.allclose(rs.values, 1.0),
              f"{len(rs)} non-empty rows, max |sum-1| = {np.abs(rs.values - 1).max():.2e}")
        check(f"{name} probabilities in (0,1]", ((M["prob"] > 0) & (M["prob"] <= 1)).all())
    info(f"U/C edges within subset: {len(inS)}")

    r = pages[["idx", "title"]].copy()
    r["out_degree_U"] = r["title"].map(deg).fillna(0).astype(int)
    r["link_clicks_out_all"] = r["title"].map(out_all).fillna(0).astype(int)
    r["link_clicks_out_in_subset"] = r["title"].map(rowsum_in).fillna(0).astype(int)
    r["leakage_share"] = np.where(r["link_clicks_out_all"] > 0,
                                  1 - r["link_clicks_out_in_subset"] / r["link_clicks_out_all"].clip(lower=1),
                                  np.nan)
    r["dangling"] = r["out_degree_U"] == 0
    r.to_csv(f"{a.out}/rows.csv", index=False)
    n_d = int(r["dangling"].sum())
    info(f"dangling pages (no within-subset out-link in t-1): {n_d} ({n_d / len(r):.1%})")
    info(f"pages with no outgoing link clicks at all in t-1: {(r['link_clicks_out_all'] == 0).sum()}")
    tot_all, tot_in = r["link_clicks_out_all"].sum(), r["link_clicks_out_in_subset"].sum()
    info(f"leakage: {1 - tot_in / tot_all:.1%} of all link clicks leaving subset pages go outside "
         f"the subset (click-weighted); median per page {r['leakage_share'].median():.1%}")

    # --- entries: v
    ext = rows[(rows["type"] == "external") & rows["curr"].isin(S)]
    check("external rows all have other-* referrers", ext["prev"].isin(ENTRY).all(),
          str(sorted(set(ext["prev"]) - set(ENTRY))))
    piv = ext.pivot_table(index="curr", columns="prev", values="n", aggfunc="sum").reindex(
        columns=ENTRY).fillna(0)
    v = pages[["idx", "title"]].copy()
    for c in ENTRY:
        v["entry_" + c.split("-")[1]] = v["title"].map(piv[c]).fillna(0).astype(int)
    other = rows[(rows["type"] == "other") & rows["curr"].isin(S)].groupby("curr")["n"].sum()
    v["nonlink_article"] = v["title"].map(other).fillna(0).astype(int)
    ecols = ["entry_" + c.split("-")[1] for c in ENTRY]
    v["entry_total"] = v[ecols].sum(axis=1)
    v["v"] = v["entry_total"] / v["entry_total"].sum()
    v.to_csv(f"{a.out}/v.csv", index=False)
    check("v sums to 1", np.isclose(v["v"].sum(), 1.0))
    info(f"pages with zero recorded entries in t-1: {(v['entry_total'] == 0).sum()}")
    shares = v[ecols].sum() / v["entry_total"].sum()
    info("entry mix: " + ", ".join(f"{k[6:]} {s:.1%}" for k, s in shares.items()))

    # --- ground truth: pi
    pv = pd.read_csv(a.pageviews, sep="\t", names=["title", "views", "status"],
                     quoting=3, keep_default_na=False)
    pv = pv.drop_duplicates("title", keep="last").set_index("title")
    cs = pd.read_csv(a.inflow, sep="\t", names=["title", "inflow"], quoting=3,
                     keep_default_na=False).set_index("title")["inflow"]
    p = pages[["idx", "title"]].copy()
    p["status"] = p["title"].map(pv["status"]).fillna("not_fetched")
    p["views_api"] = p["title"].map(pv["views"]).fillna(0).astype(int)
    p["pi"] = p["views_api"] / p["views_api"].sum()
    p["clickstream_inflow"] = p["title"].map(cs).fillna(0).astype(int)
    p["ratio_inflow_to_api"] = np.where(p["views_api"] > 0,
                                        p["clickstream_inflow"] / p["views_api"].clip(lower=1), np.nan)
    p.to_csv(f"{a.out}/pi.csv", index=False)
    st = p["status"].value_counts().to_dict()
    check("every page fetched from the API", st.get("not_fetched", 0) == 0, str(st))
    check("pi sums to 1", np.isclose(p["pi"].sum(), 1.0))
    q = p["ratio_inflow_to_api"].quantile([0.05, 0.25, 0.5, 0.75, 0.95])
    info("clickstream inflow / API views, quantiles 5/25/50/75/95%: "
         + ", ".join(f"{x:.2f}" for x in q.values))
    odd = p[(p["ratio_inflow_to_api"] > 1.5) | (p["ratio_inflow_to_api"] < 0.2)]
    info(f"pages with ratio > 1.5 or < 0.2 (check: redirects, renames, bot traffic): {len(odd)}")
    odd.sort_values("views_api", ascending=False).head(50).to_csv(f"{a.out}/pi_ratio_outliers.csv", index=False)

    with open(f"{a.out}/validation.txt", "w", encoding="utf-8") as f:
        f.write("\n".join(checks) + "\n")


if __name__ == "__main__":
    main()
