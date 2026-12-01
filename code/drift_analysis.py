"""drift_analysis.py — link drift between mid-window (2023-07-01) and now, from the
wikitext sample (wikitext_drift_fetch.py), plus the same row-level measure for
'clickstream U (Oct 2024) vs full 2026 graph' on the same pages, for scale."""
import json, sys, numpy as np, pandas as pd
U = "data"   # run from the repo root
sub = pd.read_csv(f"{U}/subset_pilot.txt.csv", keep_default_na=False)
S = set(sub["title"]); grp = dict(zip(sub["title"], sub["group"]))
def norm_cs(t):  # wikitext title -> clickstream spelling
    return '"' + t.replace('"', '\\"') + '"' if '"' in t else t
rows = []
for l in open(f"{U}/linkgraph/drift_sample.jsonl", encoding="utf-8"):
    j = json.loads(l); rows.append(j)
print("lines:", len(rows))
seen = {}
for j in rows: seen[j["page"]] = j          # last line wins if a page appears twice
recs = []
for p, j in seen.items():
    g = j.get("group") or grp.get(p)
    o, n = j.get("old"), j.get("new")
    if o is None or n is None:
        recs.append({"page": p, "group": g, "status": "no_2023_version" if o is None else "no_current"}); continue
    A_all, B_all = set(o["links"]), set(n["links"])
    A = {x for x in A_all if norm_cs(x) in S} - {p}; B = {x for x in B_all if norm_cs(x) in S} - {p}
    def m(A, B, tag):
        if not A and not B: return {}
        inter = len(A & B)
        return {f"{tag}_n_old": len(A), f"{tag}_n_new": len(B),
                f"{tag}_jaccard": inter / len(A | B),
                f"{tag}_kept": inter / len(A) if A else np.nan,
                f"{tag}_added_share": (len(B) - inter) / len(B) if B else np.nan,
                f"{tag}_tv": 1 - inter / max(len(A), len(B))}   # TV distance of uniform rows
    recs.append({"page": p, "group": g, "status": "ok", **m(A_all, B_all, "all"), **m(A, B, "sub")})
df = pd.DataFrame(recs)
print(df["status"].value_counts().to_dict(), df.groupby("group")["status"].apply(lambda s: (s == "ok").sum()).to_dict())
ok = df[df.status == "ok"]

# scale reference: clickstream U (Oct 2024) vs full 2026 graph, same pages, rows within subset
cs = pd.read_csv(f"{U}/slices/clickstream/cs_rows_cand_2024-10.tsv.gz", sep="\t", names=["prev","curr","type","n"], quoting=3, keep_default_na=False)
cs = cs[(cs.type == "link") & cs.prev.isin(ok.page) & cs.curr.isin(S) & (cs.prev != cs.curr)]
full = pd.read_csv("data/linkgraph/edges_full_20261101_cand.tsv.gz", sep="\t", names=["prev","curr"], quoting=3, keep_default_na=False)
full = full[full.prev.isin(ok.page) & full.curr.isin(S)]
CS = cs.groupby("prev")["curr"].apply(set).to_dict(); FU = full.groupby("prev")["curr"].apply(set).to_dict()
tv_ref = []
for p in ok.page:
    A, B = CS.get(p, set()), FU.get(p, set())
    if A or B: tv_ref.append(1 - len(A & B) / max(len(A), len(B)))
rng = np.random.default_rng(0)
def ci(x):
    x = np.asarray(pd.Series(x).dropna()); b = [rng.choice(x, len(x)).mean() for _ in range(2000)]
    return f"{x.mean():.3f} [{np.percentile(b,2.5):.3f}, {np.percentile(b,97.5):.3f}] (median {np.median(x):.3f}, n={len(x)})"
out = {}
for g, d in [("all", ok), ("election", ok[ok.group == "election"]), ("control", ok[ok.group == "control"])]:
    print(f"\n== {g}")
    for k in ["all_kept", "all_added_share", "all_jaccard", "sub_kept", "sub_added_share", "sub_jaccard", "sub_tv"]:
        print(f"  {k:16s} {ci(d[k])}"); out[f"{g}.{k}"] = ci(d[k])
print("\n== scale reference: TV(U_clickstream Oct 2024 row, U_full 2026 row), same pages:", ci(tv_ref))
out["ref.tv_cs_vs_full"] = ci(tv_ref)
yrs = (pd.Timestamp("2026-11-18") - pd.Timestamp("2023-07-01")).days / 365.25
print(f"\nspan {yrs:.2f} years; links-within-subset kept per year (geometric): {ok['sub_kept'].mean()**(1/yrs):.3f}")
ok.to_csv("data/linkgraph/drift_per_page.csv", index=False); json.dump(out, open("data/linkgraph/drift_summary.json","w"), indent=1)
