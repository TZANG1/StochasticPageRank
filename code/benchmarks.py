"""benchmarks.py — simple non-Markov predictions of π_Nov, to judge the fitted chain:
  persistence: π̂ = π_Oct (last month's pageview shares)
  entries:     π̂ = v_entry,Oct (where outside visitors landed last month)
  uniform:     π̂ = 1/n
plus the fitted chain re-scored, all with the same metrics."""
import json, sys, numpy as np, pandas as pd
sys.path.insert(0, "code"); from pagerank_model import Month
P = "data/pilot/2024-11"   # run from the repo root
pages = pd.read_csv(f"{P}/pages.csv", keep_default_na=False)
pi = pd.read_csv(f"{P}/pi.csv", keep_default_na=False).sort_values("idx").pi.values
v = pd.read_csv(f"{P}/v.csv", keep_default_na=False).sort_values("idx").v.values
oct_ = pd.read_csv("data/slices/pageviews/pv_cand_2024-10.tsv",
                   sep="\t", names=["t", "v", "s"], quoting=3, keep_default_na=False).set_index("t").v
p_oct = pages.title.map(oct_).fillna(0).values.astype(float)
print("pages with 0 Oct views:", int((p_oct == 0).sum()))
m = Month(len(pages), np.zeros((0, 2), int), np.zeros((0, 3)), v, pi)
eps = 1e-12
res = {}
for name, x in [("persistence_pi_oct", p_oct), ("entries_v_oct", v), ("uniform", np.ones(len(pi)))]:
    x = (x + eps) / (x + eps).sum()
    res[name] = m.metrics(x)
r = json.load(open("data/model/pilot_2024-11.json"))
res["chain_standard_pagerank_U_cs"] = r["U_cs"]["baseline"]
res["chain_fitted_U_cs"] = r["U_cs"]["fitted"]
res["chain_fitted_U_full"] = r["U_full"]["fitted"]
print(pd.DataFrame(res).T.round(3).to_string())
json.dump(res, open("data/model/benchmarks_2024-11.json", "w"), indent=1, default=float)
