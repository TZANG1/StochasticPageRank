# Wikipedia PageRank vs. real navigation

Course project (Markov chains). How well does PageRank's random surfer describe how people
actually move through English Wikipedia, and how much better does a 3-parameter version do?
Study period Jan 2022 – Jan 2025 (2022 midterms and 2024 election), election pages vs a
matched control group.

## Model

States are articles. Transition matrix, for evaluation month t:

    P = α [ (1−β) U + β C_{t−1} ] + (1−α) 1 ν(γ)ᵀ,   ν(γ) = (1−γ)·uniform + γ·ν_entry,t−1

- α: probability of clicking a link instead of jumping away
- β: link choice, uniform (U) vs last month's real clicks (C)
- γ: jump landing, uniform vs last month's real entry points (search, external sites)

Standard PageRank is (α, β, γ) = (0.85, 0, 0). The adjusted model fits them by minimising
KL(π_t ‖ π̂), where π̂ is the chain's stationary distribution and π_t the observed pageview shares.

## Results so far (32,339 pages, KL: lower is better)

| Month | Standard PageRank | Refit | Nov 2024 θ reused | Last month's shares |
|---|---|---|---|---|
| Nov 2024 | 1.128 | 0.354 | 0.354 | 0.312 |
| Dec 2024 | 1.119 | 0.342 | 0.342 | 0.328 |
| Nov 2022 | 0.952 | 0.197 | 0.198 | 0.169 |

Full details, every step and every check: `LOG.md`.

## Code (`code/`)

| Step | File |
|---|---|
| Pick the pages (election seeds + matched controls, 2 link-hops) | `select_subset_staged.py`, `cs_tools.sh`, `seeds.txt`, `control_pool.txt` |
| Download each month and keep only rows for our pages | `monthly_pipeline.py`, `run_all.sh`, `pv_dump_extract.py` |
| Build model inputs for one month (U, C, ν, π) | `build_month_inputs.py` |
| Full link graph from an enwiki SQL dump | `linkgraph_extract.py`, `compare_linkgraphs.py` |
| How much links changed over time | `wikitext_drift_fetch.py`, `drift_analysis.py` |
| **Model, steady state, fit** | **`pagerank_model.py`** |
| Pilot month, benchmarks, more months | `run_pilot.py`, `benchmarks.py`, `run_months.py` |
| Old versions, superseded | `old/` |

`fetch_pageviews.py` (pageviews API) works but was too rate-limited to use.

## Data (not in the repo)

All data is public from Wikimedia and is rebuilt by the scripts above into `data/`:

- Clickstream: https://dumps.wikimedia.org/other/clickstream/
- Pageviews (monthly, user agent): https://dumps.wikimedia.org/other/pageview_complete/monthly/
- Link graph (enwiki SQL dump, 2026-11-01): https://dumps.wikimedia.org/enwiki/

Only the small result tables in `data/model/` are committed. Run scripts from the repo root,
e.g. `python code/run_months.py`. Needs Python 3 with pandas, numpy, scipy
(plus `indexed_bzip2` for the pageview dumps, `networkx` for one check).
