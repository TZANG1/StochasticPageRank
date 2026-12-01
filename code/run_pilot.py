"""
run_pilot.py — base model + fitted model for the pilot month (evaluate Nov 2024; U, C, v
from Oct 2024), with two versions of U:
  U_cs   = links seen in the Oct 2024 clickstream (≥10 clicks) — what the pilot built
  U_full = all links in the 2026-11-01 enwiki snapshot (renames mapped back to 2024 titles)
Writes results/pilot_2024-11.json, results/pilot_2024-11_pages.csv, results/fit_grid_*.csv
"""
import json, os, sys, time
import numpy as np, pandas as pd, scipy.sparse as sp
from pagerank_model import Month, fit

P = sys.argv[1]          # folder with pages/U/C/v/pi .csv (pilot month)
FULL = sys.argv[2]       # edges_full_20261101 tsv (source \t target)
OUT = sys.argv[3]
os.makedirs(OUT, exist_ok=True)
t0 = time.time()
log = lambda m: print(f"[{time.time() - t0:5.0f}s] {m}", flush=True)

pages = pd.read_csv(f"{P}/pages.csv", keep_default_na=False)
n = len(pages); idx = dict(zip(pages.title, pages.idx))
U = pd.read_csv(f"{P}/U.csv"); C = pd.read_csv(f"{P}/C.csv")
v = pd.read_csv(f"{P}/v.csv", keep_default_na=False).sort_values("idx")
pi = pd.read_csv(f"{P}/pi.csv", keep_default_na=False).sort_values("idx")
full = pd.read_csv(FULL, sep="\t", names=["s", "t"], quoting=3, keep_default_na=False)
full = full[full.s.isin(idx) & full.t.isin(idx) & (full.s != full.t)]
Ufull = np.column_stack([full.s.map(idx).values, full.t.map(idx).values])
Ucs = U[["src", "dst"]].values
Cedges = C[["src", "dst", "clicks"]].values.astype(float)
log(f"pages {n}; U_cs edges {len(Ucs)}; U_full edges {len(Ufull)}; C edges {len(Cedges)}")

res = {"n_pages": n, "eval_month": "2024-11", "inputs_month": "2024-10"}
# how much of the subset's traffic arrives by following links? (data-side guide for α)
link_in = C.clicks.sum(); entries = v.entry_total.sum()
res["share_of_arrivals_via_links_within_subset"] = float(link_in / (link_in + entries))
log(f"arrivals via in-subset links / (that + outside entries) = {res['share_of_arrivals_via_links_within_subset']:.3f}")

# ---------- validation ----------
m = Month(n, Ucs, Cedges, v.v.values, pi.pi.values)
nd = ~m.dangling
for name, M in [("U_cs filled", m.Uf), ("C filled", m.Cf)]:
    rs = np.asarray(M.sum(1)).ravel()
    assert np.allclose(rs[nd], 1) and np.allclose(rs[~nd], 0), name
x, it = m.stationary(1e-9, 0, 0)
assert np.allclose(x, 1 / n, atol=1e-12), "α→0 should give the uniform jump vector"
x, it = m.stationary(1e-9, 0, 0.999)
assert np.allclose(x, 0.001 / n + 0.999 * m.v_entry, atol=1e-9), "α→0, γ≈1 should give v_entry"
# compare with networkx on a small random graph (standard PageRank, dangling -> uniform)
try:
    import networkx as nx
    rng = np.random.default_rng(1); k = 300
    E = np.unique(rng.integers(0, k, (1500, 2)), axis=0); E = E[E[:, 0] != E[:, 1]]
    small = Month(k, E, np.column_stack([E, np.ones(len(E))]), np.ones(k), np.ones(k))
    xs, _ = small.stationary(0.85, 0, 0)
    G = nx.DiGraph(); G.add_nodes_from(range(k)); G.add_edges_from(map(tuple, E))
    pr = nx.pagerank(G, alpha=0.85, tol=1e-12)
    err = max(abs(xs[i] - pr[i]) for i in range(k))
    assert err < 1e-8, err
    res["check_vs_networkx_max_abs_diff"] = err
    log(f"matches networkx.pagerank on a 300-node test graph (max diff {err:.1e})")
except ImportError:
    log("networkx not installed — skipped that check")
log(f"validation passed; dangling pages (no U or C row): {int(m.dangling.sum())}")

# ---------- baseline + fit, both U ----------
pages_out = pages[["idx", "title"]].copy(); pages_out["pi_obs"] = m.pi
for tag, Ue in [("U_cs", Ucs), ("U_full", Ufull)]:
    mo = Month(n, Ue, Cedges, v.v.values, pi.pi.values)
    x0, it0 = mo.stationary(0.85, 0, 0)
    base = mo.metrics(x0); base["iterations"] = it0
    log(f"{tag} baseline θ0=(0.85,0,0): {base}")
    theta, grid, opt = fit(mo)
    xf, itf = mo.stationary(*theta)
    fitted = mo.metrics(xf); fitted["iterations"] = itf
    log(f"{tag} fitted θ=({theta[0]:.3f},{theta[1]:.3f},{theta[2]:.3f}): {fitted}")
    # one-at-a-time: which parameter buys the improvement?
    steps = {}
    for name, th in [("alpha_only", (theta[0], 0, 0)), ("beta_only", (0.85, theta[1], 0)),
                     ("gamma_only", (0.85, 0, theta[2]))]:
        steps[name] = mo.metrics(mo.stationary(*th)[0])
    res[tag] = {"dangling": int(mo.dangling.sum()), "baseline": base,
                "theta_hat": dict(zip(["alpha", "beta", "gamma"], map(float, theta))),
                "fitted": fitted, "one_parameter_at_a_time": steps,
                "grid_best": grid.loc[grid.KL.idxmin()].to_dict(), "optimizer_evals": int(opt.nfev)}
    grid.to_csv(f"{OUT}/fit_grid_{tag}.csv", index=False)
    pages_out[f"pr_base_{tag}"] = x0; pages_out[f"pr_fit_{tag}"] = xf

pages_out.to_csv(f"{OUT}/pilot_2024-11_pages.csv", index=False)
json.dump(res, open(f"{OUT}/pilot_2024-11.json", "w"), indent=1, default=float)
log("done")
