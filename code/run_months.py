"""
run_months.py — fit the model for a few months and compare KL.

For each evaluation month t (inputs from the month before, p):
  U, C  = in-subset link rows of month p's clickstream
  nu    = outside entries ('external' rows) into each page, month p
  pi    = month t pageview shares (what we score against)
Prints KL for: standard PageRank, the model refit to month t, Nov 2024's
fitted parameters carried over unchanged, and last month's traffic shares.

Usage: python run_months.py
"""
import numpy as np
import pandas as pd
from pagerank_model import Month, fit

DATA = "data"   # run from the repo root
PAGES = pd.read_csv(f"{DATA}/pilot/2024-11/pages.csv", keep_default_na=False)
IDX = dict(zip(PAGES.title, PAGES.idx))
N = len(PAGES)
THETA_NOV24 = (0.247, 0.891, 0.933)        # fitted on Nov 2024 (run_pilot.py)


def pageview_shares(month):
    pv = pd.read_csv(f"{DATA}/slices/pageviews/pv_cand_{month}.tsv", sep="\t",
                     names=["title", "views", "status"], quoting=3, keep_default_na=False)
    views = PAGES.title.map(pv.set_index("title").views).fillna(0).values.astype(float)
    return views / views.sum()


def build(t, p):
    cs = pd.read_csv(f"{DATA}/slices/clickstream/cs_rows_cand_{p}.tsv.gz", sep="\t",
                     names=["prev", "curr", "type", "n"], quoting=3, keep_default_na=False)
    links = cs[(cs.type == "link") & cs.prev.isin(IDX) & cs.curr.isin(IDX) & (cs.prev != cs.curr)]
    links = links.groupby(["prev", "curr"], as_index=False).n.sum()
    src, dst = links.prev.map(IDX).values, links.curr.map(IDX).values
    entries = cs[(cs.type == "external") & cs.curr.isin(IDX)].groupby("curr").n.sum()
    nu = PAGES.title.map(entries).fillna(0).values.astype(float)
    U = np.column_stack([src, dst])
    C = np.column_stack([src, dst, links.n.values])
    return Month(N, U, C, nu, pageview_shares(t))


def kl(pi, x):
    m = pi > 0
    return float(np.sum(pi[m] * np.log(pi[m] / x[m])))


rows = []
for t, p in [("2024-11", "2024-10"), ("2024-12", "2024-11"), ("2022-11", "2022-10")]:
    m = build(t, p)
    theta, _, _ = fit(m)
    last = pageview_shares(p)
    new_pages = int(((m.pi > 0) & (last == 0)).sum())
    last = 0.999 * last + 0.001 / N            # tiny floor so pages with no views last month aren't infinite
    rows.append({"month": t,
                 "standard PageRank": kl(m.pi, m.stationary(0.85, 0, 0)[0]),
                 "refit to this month": m.metrics(m.stationary(*theta)[0])["KL"],
                 "Nov 2024 θ carried over": kl(m.pi, m.stationary(*THETA_NOV24)[0]),
                 "last month's shares": kl(m.pi, last),
                 "θ refit (α, β, γ)": tuple(round(float(v), 3) for v in theta),
                 "pages with views now but none last month": new_pages,
                 "pages with no views this month": int((m.pi == 0).sum())})
    print(rows[-1], flush=True)

out = pd.DataFrame(rows).set_index("month")
print(out.round(3).T.to_string())
out.to_csv("data/model/months_compare.csv")
