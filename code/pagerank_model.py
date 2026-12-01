"""
pagerank_model.py — the project's Markov chain model, its stationary distribution, and the
fit of its three parameters for one evaluation month t.

MODEL (state space = the subset's pages, one state per article)
  P(θ) = α [ (1−β) U + β C_{t−1} ] + (1−α) 1 v(γ)ᵀ          θ = (α, β, γ) ∈ [0,1]³
    U          uniform over a page's out-links inside the subset (each out-link 1/outdeg)
    C_{t−1}    counted link clicks from the clickstream of month t−1, row-normalised
    v(γ)       teleport ("random jump") distribution = (1−γ)·uniform + γ·v_entry,t−1
    v_entry    share of each page's entries from outside Wikipedia articles (search,
               external sites, no referrer, other wikis) in month t−1
  Standard PageRank = θ₀ = (0.85, 0, 0).
  Rows: if a page has U links but no C clicks (or the reverse) the empty part uses the other
  one, so every non-dangling row sums to 1. A page with neither ("dangling") jumps with v(γ).
  Because (1−α) v(γ) has a positive uniform part whenever γ < 1, P is irreducible and
  aperiodic (every entry > 0) → a unique stationary distribution π̂(θ) exists.

  π̂ is found by power iteration  x ← α·(x_nd L) + (α·x_dangling + (1−α))·v(γ)
  (never forming the dense matrix), until ‖x_new − x‖₁ < 1e−10.

OBSERVED  π_t = page's share of month-t pageviews (agent=user) within the subset.
FIT       θ̂ = argmin KL(π_t ‖ π̂(θ)) — the "information lost" when π̂ is used for π_t;
          also reported: total variation ½‖π−π̂‖₁, Spearman rank correlation, top-100 overlap.
"""
import numpy as np
import pandas as pd
import scipy.sparse as sp
from scipy.stats import spearmanr


def row_normalise(M):
    s = np.asarray(M.sum(1)).ravel()
    inv = np.where(s > 0, 1.0 / np.where(s > 0, s, 1), 0.0)
    return sp.diags(inv) @ M, s > 0


class Month:
    """Inputs for one evaluation month: U, C (row-stochastic), v_entry, observed π."""

    def __init__(self, n, U_edges, C_edges, v_entry, pi, titles=None):
        self.n = n
        U = sp.csr_matrix((np.ones(len(U_edges)), (U_edges[:, 0], U_edges[:, 1])), shape=(n, n))
        U.data[:] = 1.0                                      # duplicates -> single link
        C = sp.csr_matrix((C_edges[:, 2], (C_edges[:, 0].astype(int), C_edges[:, 1].astype(int))),
                          shape=(n, n))
        self.U, hasU = row_normalise(U)
        self.C, hasC = row_normalise(C)
        # fill empty rows from the other matrix so every non-dangling row sums to 1
        self.Uf = (self.U + sp.diags((~hasU & hasC).astype(float)) @ self.C).tocsr()
        self.Cf = (self.C + sp.diags((hasU & ~hasC).astype(float)) @ self.U).tocsr()
        self.dangling = ~(hasU | hasC)
        self.v_entry = v_entry / v_entry.sum()
        self.pi = pi / pi.sum()
        self.titles = titles
        self.UfT, self.CfT = self.Uf.T.tocsr(), self.Cf.T.tocsr()
        self._x = None

    def stationary(self, a, b, g, tol=1e-10, max_iter=5000):
        v = (1 - g) / self.n + g * self.v_entry
        x = self._x if self._x is not None else np.full(self.n, 1.0 / self.n)
        d = self.dangling
        for it in range(max_iter):
            xl = (1 - b) * (self.UfT @ x) + b * (self.CfT @ x)
            x_new = a * xl + (a * x[d].sum() + (1 - a)) * v
            x_new /= x_new.sum()
            if np.abs(x_new - x).sum() < tol:
                break
            x = x_new
        self._x = x_new                                        # warm start next call
        return x_new, it + 1

    def metrics(self, x):
        p = self.pi
        m = p > 0
        top = lambda z, k: set(np.argsort(-z)[:k])
        return {"KL": float(np.sum(p[m] * np.log(p[m] / x[m]))),
                "TV": float(0.5 * np.abs(p - x).sum()),
                "spearman": float(spearmanr(p, x).correlation),
                "top100": len(top(p, 100) & top(x, 100)) / 100,
                "top1000": len(top(p, 1000) & top(x, 1000)) / 1000}


def fit(month, grid_a=(0.3, 0.5, 0.7, 0.85, 0.9, 0.95), grid_bg=(0, 0.25, 0.5, 0.75, 1.0)):
    """Coarse grid, then bounded Nelder–Mead from the best grid point. Objective: KL."""
    from scipy.optimize import minimize
    rows = []
    for a in grid_a:
        for b in grid_bg:
            for g in grid_bg:
                g_ = min(g, 0.999)                   # keep a uniform part -> unique π̂
                x, _ = month.stationary(a, b, g_)
                rows.append((a, b, g_, month.metrics(x)["KL"]))
    grid = pd.DataFrame(rows, columns=["alpha", "beta", "gamma", "KL"])

    # Nelder–Mead from the 3 best grid points (one start can get stuck at the γ = 0.999
    # edge, as it did for Nov 2022); keep the best result.
    clip = lambda t: np.clip(t, [0.01, 0.0, 0.0], [0.99, 1.0, 0.999])
    f = lambda t: month.metrics(month.stationary(*clip(t))[0])["KL"]
    best = None
    for _, start in grid.nsmallest(3, "KL").iterrows():
        res = minimize(f, start[["alpha", "beta", "gamma"]].values.astype(float), method="Nelder-Mead",
                       options={"xatol": 1e-3, "fatol": 1e-6, "maxiter": 300})
        if best is None or res.fun < best.fun:
            best = res
    theta = clip(best.x)
    return theta, grid, best
