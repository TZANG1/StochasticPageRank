# Project Log — Wikipedia PageRank vs. Real Navigation (Markov chain course project)

Purpose: every action, decision, file, and test Claude performs, in order, so the team can
review it and generate the per-meeting report the professor asked for.
Rules: append-only; record what was actually done (not planned); mark anything untested
or unverified as such; note sources for factual claims.

Status key: DONE = completed and checked · UNTESTED = written but not run on real data ·
OPEN = decision or task pending · UNVERIFIED = claim not confirmed against a source

---

## Session 1 — 2026-11-17 (evening, ET)

### 19:58 — Plan from professor meeting
- Input: two meeting transcripts + TZ's handwritten notes (attachments).
- Output (chat): project plan with 3 concurrent workstreams (A data, B model/fitting,
  C analysis/docs) and phased timeline.
- Model fixed (≤3 parameters, per professor):
  P(θ) = α[(1−β)U + β·C_{t−1}] + (1−α)·1·v(γ)ᵀ
  - α damping (baseline 0.85), β uniform-vs-counted link following,
    γ uniform-vs-entry-weighted teleport.
  - Baseline = standard PageRank: α=0.85, β=0, γ=0.
  - Anti-circularity rule: C always from month t−1, evaluated on month t.
  - Measured distribution = page's share of views within subgraph.
- Neural-net question answered: softmax on per-page counts converges to normalized
  counts (MLE) → note in report, not a workstream.

### 20:02 — Deadlines incorporated
- Dec 3: final project review (need dataset, model definition, expected results).
- Dec 15: report due (≥5 pp, Overleaf template from Canvas, code as separate PDF).
- Course requires ≥3 instructor meetings between proposal and final review. OPEN: how many held.
- Added: disjoint-partition validation (2023 vs 2024) → study period extended to
  Jan 2023–Jan 2025.
- Rubric mapped to plan (completeness, clarity, dataset, figures, class topic,
  critique, work distribution).
- OPEN: team member names → workstream owners.
- Lit leads (UNVERIFIED, check before citing): Brin & Page 1998; Gleich et al. WWW 2010
  "Tracking the random surfer"; Wulczyn & Taraborelli clickstream dataset; West & Leskovec.

### 20:49 — Subgraph data limits researched
- Finding: clickstream is NOT top-N limited. It drops any (referrer, resource) pair with
  ≤10 observations (source: meta.wikimedia.org/wiki/Research:Wikipedia_clickstream).
- "Top N" limit applies only to the pageviews API *top* endpoint (top 1,000).
- Added citation lead: WSDM '22 "Wikipedia Reader Navigation: When Synthetic Data Is
  Enough" — public clickstream ≈ real logs, <10% effect sizes; first-order only.
- Decisions proposed: renormalize rows within subgraph + report leakage share;
  build U from true link graph (not clickstream-observed links) if time allows.

### 20:53 — Data sources confirmed by team
- Link graph: enwiki SQL dumps (dumps.wikimedia.org).
- Behavior: clickstream (dumps.wikimedia.org/other/clickstream).
- Ground truth: Wikimedia pageviews API (per-article, monthly, agent=user).
- Finding: pagelinks schema changed — targets are pl_target_id → linktarget table
  (source: phabricator.wikimedia.org/T355588). Need page, linktarget, redirect, pagelinks
  from the same dump date.
- UNVERIFIED: main dumps site may keep only recent snapshots (couldn't load the site to
  check) → possible 2026 link graph vs 2023–24 behavior mismatch; log as limitation.
- Validation check proposed: API views vs sum of clickstream inflow per page/month;
  ratio should be stable.

### 20:57 — Script: subgraph_links.py (ID → title mapping)
- What: given subset titles, streams the 4 dump files, resolves page IDs and
  linktarget IDs to titles, follows redirects, outputs edges.csv (source,target) + a
  log of counts at each step.
- Network check: dumps.wikimedia.org and en.wikipedia.org are BLOCKED from Claude's
  cloud workspace → scripts must run on a team laptop.
- Test: tiny synthetic dumps (6 pages, 7 links). Verified: redirect USA→United_States,
  namespace-1 page excluded, escaped apostrophe title, missing titles reported,
  duplicate edges merged. Result correct.
- Status: UNTESTED on a real dump. Column order is checked against each file's
  CREATE TABLE; script stops if it doesn't match.

### 21:00 — Script: select_subset.py + seeds.txt (subgraph selection)
- Recipe: seeds → hop1 (top 50 in/out neighbours by link clicks, Sep–Dec 2024) →
  hop2 (top 10) → + top 2,000 pages by avg monthly views → floor ≥1,000 views in
  EVERY month Jan 2023–Jan 2025 → drop Main_Page. Target 5–10k pages.
- seeds.txt: 35 draft election-related titles. OPEN: team to review.
- Test: synthetic clickstream (303 pages, 3 months). Verified: misspelled seed flagged,
  roles assigned, floor applied, Main_Page dropped. Ran without errors.
- Status: UNTESTED on real clickstream.

### 21:02 — Log created
- This file created; entries above reconstructed from the conversation in this session.
- From here on: append an entry after every action.

### 21:04 — Control group redesigned (select_subset.py v2 + control_pool.txt)
- TZ asked whether the top-2,000-pages control was representative.
- Problems found with v1:
  1. Top-2k pages are not comparable: much higher traffic, hub-like, and themselves
     volatile (deaths, sports, releases). Several election pages (e.g. Trump, Harris)
     would also be in the top 2k → the control would include treated pages.
  2. Their neighbours were NOT expanded in v1 — top pages were added alone, so they had
     no 1-/2-hop structure for the surge-propagation comparison and would lose most of
     their clicks out of the subgraph.
- Change (v2): removed --topn. Added matched controls:
  - control_pool.txt: 106 hand-picked stable, non-political titles (science, history,
    arts, nature, games) spread across traffic levels. DRAFT — team to review.
  - Each election seed gets one control seed from the pool, matched 1:1 on log10 mean
    pre-election views (--pre-months, intended Jan–Aug 2024), no reuse.
  - Control seeds expanded with the SAME hop1/hop2 rule → like-for-like neighbourhoods.
  - Pages reachable from both groups assigned to election (count logged).
  - Output CSV now has group, pre-period views, window out-degree; log prints each
    seed match with its log10 gap + an election-vs-control balance table.
- Test: synthetic data (303 pages, 3 months, 61-page pool). Matches found with log10
  gaps < 0.01; balance table printed; ran without errors. UNTESTED on real data.
- Known limitation: the largest election pages (Trump ~ millions of views/month) may
  have no close traffic match in the pool → check gaps in the log; add very-high-traffic
  stable pages to the pool if gaps are large.

### 21:06 — Meeting summary + project goals written
- Summarized both professor-meeting transcripts and the final transcript segment
  (university-website extension, D3.js, concern about learning vs. code generation).
- Stated core question, model, data, 6 goals, deadlines, stretch goal.
- Saved as claude/PROJECT_SUMMARY.md in the project.

### 21:13 — Four sources of truth confirmed
- Team defined cleaned sources: (1) subset of pages, (2) link graph of subset from
  enwiki dumps (IDs → titles), (3) clickstream behavior, (4) monthly pageviews.
- Clarified: clickstream already uses titles → needs title normalization + redirect
  resolution, not ID matching. Keep other-* rows (entry sources) for teleport v.
- Join key for all sources: canonical title (underscores, first letter upper, redirects
  resolved); log unmatched counts at every join.
- Derived per-month model inputs: U (from 2), C_t and v_t (from 3), π_t (from 4),
  saved as one file per month.

### 21:23–21:27 — Access attempt, period decision
- Mistake: started access checks before discussing the time period, which TZ had asked to
  discuss first. Nothing downloaded or built.
- Granted access to laptop folder ~/Stochastic Project (empty; nothing written).
  Laptop: 623 GB free, Python 3.10, pandas 2.3.3.
- Network: dumps.wikimedia.org, wikimedia.org, en.wikipedia.org all REFUSED by the egress
  proxy from both the cloud workspace and the laptop shell (retested 21:27). pypi works.
  TZ reports account setting is "allow all" → setting not applied to this session. BLOCKER.
- Decisions (TZ): pilot stays on Nov 2024; study period = Jan 2022–Jan 2025 (37 months,
  covers 2022 midterms + 2024). Traffic floor to apply to the election window only
  (pages new since 2022 otherwise dropped) — to confirm when implementing.

## Session 2 — 2026-11-17 (21:29 ET onward)

### 21:30 — Pilot month scoped (TZ decisions)
- Pilot = Nov 2024 evaluation month; C and v from Oct 2024 (anti-circularity).
- Scope: INPUTS ONLY — cleaned, validated U, C_Oct, v_Oct, π_Nov. No PageRank scoring
  or fitting in the pilot.
- U source for pilot: link-type edges observed in Oct 2024 clickstream (no enwiki dump).
  Limitation: misses links clicked ≤10 times (clickstream threshold) → U is a lower
  bound on the true out-link set. Log in report.
- seeds.txt and control_pool.txt used as-is (DRAFT) for the pilot; finalize before the
  full 37-month build.
- Network rule (TZ): retry access; if still blocked, stop and ask (no automatic fallback).

### 21:31 — Network retest
- Re-granted laptop folder ~/Stochastic Project (still empty; nothing written).
- curl from cloud workspace AND laptop shell: dumps.wikimedia.org, wikimedia.org
  (pageviews API), en.wikipedia.org → no connection (code 000). pypi.org → 200.
- Result: BLOCKER persists. Stopped per TZ's rule; nothing downloaded or built.

### 21:35 — Block diagnosed (TZ asked: timeout or site-side?)
- Neither. Verbose curl shows the request never leaves Claude's side:
  - Cloud workspace: the agent egress proxy answers the CONNECT with HTTP 403 at once.
  - Laptop shell (sandbox VM): proxy answers 403 with header
    `X-Proxy-Error: blocked-by-allowlist`, in ~9 ms → not a timeout, Wikimedia never
    contacted.
- Wikimedia mirrors (ftp.acc.umu.se, cdimage.debian.org, wikimedia.mirror.clarkson.edu):
  same `blocked-by-allowlist`.
- Claude's web-fetch tool also couldn't read the dumps directory listings (dumps site →
  not found; mirrors → disallowed by robots.txt), so exact file names/sizes are UNVERIFIED.
  Clickstream naming confirmed from a third-party script:
  dumps.wikimedia.org/other/clickstream/YYYY-MM/clickstream-enwiki-YYYY-MM.tsv.gz.
- TZ asked about using Claude in Chrome (runs on TZ's own network, outside the proxy):
  extension not connected at 21:36. Nothing downloaded.

### 21:40 — Network works (TZ changed a setting)
- Retest: dumps.wikimedia.org and pageviews API return 200 from the laptop shell and the
  cloud workspace. Claude in Chrome still not connected (not needed).

### 21:40–21:52 — Downloaded 2024 clickstream (12 months)
- Files: data/raw/clickstream/clickstream-enwiki-2024-{01..12}.tsv.gz (~5.8 GB total).
  Jan–Aug = control matching (pre-period); Sep–Dec = expansion window (per recipe).
- Issues hit: (1) background jobs are killed when each laptop command ends (3-min limit)
  → downloads done in foreground with resume (curl -C -). (2) >3 parallel downloads →
  Wikimedia returns 429 Too Many Requests (left 169-byte error files; overwritten).
- Check: every file size equals the size on the dumps listing; `gzip -t` OK on all 12. DONE.
- Leftover junk in data/raw/clickstream (dl-*.log, fetch_rest.*): delete not permitted
  from Claude's shell — harmless, TZ can delete.

### 21:53 — Pipeline rewritten for the laptop sandbox (3 GB RAM, 3-min commands)
- select_subset.py would load 4 months of edges into pandas → out of memory. Replaced by:
  - code/cs_tools.sh — mawk streaming filters (rows / links / inflow for a title set);
    one month ≈ 10–40 s.
  - code/select_subset_staged.py — SAME recipe as select_subset.py v2, split into 3 stages
    that read only pre-filtered files. Logic copied, not changed.
- Seeds/pool used as-is (DRAFT). Note: control_pool.txt has 107 titles (earlier log said 106).

### 21:54–21:58 — Subset selected (select_subset_staged.py, real data)
- Settings: k1=50, k2=10, floor ≥1,000 views in every month Sep–Dec 2024 (floor on the
  election window only, per TZ 21:27), pre-period Jan–Aug 2024.
- Stage 1: RMS_Titanic not found in window link clicks (likely title mismatch) → skipped.
  31 of 35 election seeds matched to controls; 4 unmatched had no pre-period traffic
  (pages created after Aug 2024). 29 matches within |log10 gap| ≤ 0.09; the largest seeds
  (Trump, Biden, Harris, Vance, Project 2025, Musk, RFK Jr., Walz, the election page)
  have gaps 0.24–0.33 (~2x traffic difference) — known limitation from 21:04.
- Stage 2: hop1 = 4,273 pages (1,944 election / 2,355 control); hop2 = 15,370 / 20,497;
  1,546 pages reachable from both → election; 38,685 candidates.
- Stage 3: 32,339 pages kept after floor. By role: election seed 31, hop1 1,773,
  hop2 12,530; control seed 22, hop1 1,969, hop2 16,014.
  Balance: median min-window views 9,449 (election) vs 9,898 (control); median window
  out-degree 5 vs 3.
- Seeds dropped by floor: Attempted_assassination_of_Donald_Trump_in_Pennsylvania (UNVERIFIED
  cause — maybe a page rename), Department_of_Government_Efficiency,
  Second_inauguration_of_Donald_Trump, Second_presidency_of_Donald_Trump (didn't exist yet).
- OPEN (for team): 32k pages is 3–6x the 5–10k target. Options: k1/k2 lower, higher floor.
  Not changed by Claude.
- OPEN: only 22 of 31 control seeds stay "control" — 9 were also reachable from election
  seeds and got relabelled election by the overlap rule. Worth reviewing.
- Output: data/subset_pilot.txt (+ .csv with role/group, .log.txt).

### 22:00–22:03 — Pilot inputs built (code/build_month_inputs.py) → data/pilot/2024-11/
- Oct 2024 clickstream rows touching the subset: 4,697,609 (link 4.38M, other 181k,
  external 140k).
- U and C: 639,428 within-subset edges; rows sum to 1 (max error 2e-16); 349 dangling
  pages (1.1%) with no within-subset out-link → rows left empty, fix chosen at model step.
- Leakage: 61.8% of link clicks from subset pages go to pages OUTSIDE the subset
  (click-weighted; median per page 66%). Large — row renormalization throws away most
  real clicks. Flag for the report.
- v: entry mix = search 71.7%, empty referrer 22.9%, other wikis 3.3%, external sites 1.2%,
  other 0.8%; all pages have ≥1 entry; sums to 1.
  Definition used (OPEN): v counts only 'external'-type rows; type 'other'
  (article→article without a link) recorded separately, not in v.
- Finding: clickstream has rows with n = 10, so the effective threshold is n ≥ 10. The
  docs ("10 or fewer removed") disagree — UNVERIFIED which is right; check fixed to ≥ 10.
- Self-loops: 0. Duplicate edges: 0. Titles with a double quote are stored escaped in
  clickstream ("A_\"B\"_C"); fetch_pageviews.py unescapes them for the API (10 pages).
- π_Nov NOT complete: pi.csv is a placeholder (33 of 32,339 pages fetched).

### 22:02 — Pageviews API too slow from Claude's sandbox
- From the laptop shell the API returns mostly 429 after a few requests: sustained
  ~0.3 req/s → 32k pages ≈ 30 h. The sandbox traffic leaves through a shared proxy IP
  (x-client-ip shows the proxy), which is likely why.
- Early cross-check on 26 pages: clickstream inflow / API views has median 0.98
  (5–95%: 0.94–1.06). Small sample — UNVERIFIED in general.
- Monthly dump alternative exists: pageview_complete/monthly/2024/2024-11/
  pageviews-202411-user.bz2 = 3,486,136,733 bytes (listing checked 22:02).
- STOPPED: asking TZ which route to use for π.

### 22:05 — TZ chose built-in browser for π
- Opened the API URL in the built-in browser: page-script fetches blocked by that page's
  Content-Security-Policy (default-src 'none'). Moved to pageviews.wmcloud.org (Wikimedia's
  own Pageviews tool page), where cross-origin API calls work: 20 pages in 0.15 s (test).
- Added a fetch panel (page script only, nothing installed). First version used the
  File System Access API → "NotAllowedError" in the pane; v2 used a plain file input.
- Ran at 5–11 pages/s from TZ's connection with ~15% of pages failing after 6 retries
  (throttling): 3,100 of 32,339 after ~10 min → abandoned (TZ: "far too slow"). Tab closed.

### 22:36–22:50 — π from the monthly pageviews dump instead
- Downloaded pageview_complete/monthly/2024/2024-11/pageviews-202411-user.bz2 on the
  laptop shell (resumable, 5 runs). Size 3,486,136,733 bytes = listing. DONE.
  (No md5 file published in that folder → size check only.)
- New script code/pv_dump_extract.py: parallel, seekable bz2 decompression
  (indexed_bzip2, pip-installed in the laptop sandbox), skips straight through the dump
  (sorted by wiki), keeps en.wikipedia lines for subset titles, sums desktop + mobile-web +
  mobile-app. Whole run ≈ 40–55 s. Output: data/raw/pageviews/pageviews_2024-11_subset.tsv.
- Bug found and fixed: titles containing a double quote are stored escaped ("A_\"B\"_C")
  in the dump too — first run unescaped them and missed 10 pages. After fix: 32,339 of
  32,339 found.
- Check: dump totals equal API values EXACTLY on all 26 pages fetched from the API earlier
  (max difference 0), incl. Earth 400,508 and Stephen "tWitch" Boss 50,200. DONE.
- Faster/scalable option for the full build: one ~3.5 GB dump per month (≈3 min download +
  1 min extract on the laptop). API route not viable at this scale.

### 22:51 — Pilot inputs final (build_month_inputs.py) → data/pilot/2024-11/
- All validation checks PASS (validation.txt). U/C/v unchanged from 22:00 entry.
- π_Nov: 32,339 pages, all present; total 1.386 B views in subset; sums to 1.
  (Validation line still says "fetched from the API": the source is the dump, which matches
  the API exactly — wording only.)
- Clickstream inflow / pageviews per page: quantiles 5/25/50/75/95% = 0.91, 0.96, 0.98,
  1.01, 1.22. 621 pages (1.9%) outside 0.2–1.5, all on the high side in the top list
  (e.g. Family_of_Donald_Trump 1.63, List_of_Harry_Potter_characters 3.12): likely
  redirects — clickstream credits views via redirects to the target, pageviews counts the
  exact title only (UNVERIFIED; see pi_ratio_outliers.csv). OPEN: whether π should include
  redirect views.
- PILOT MONTH (inputs only) DONE: pages.csv, U.csv, C.csv, rows.csv, v.csv, pi.csv,
  validation.txt, pi_ratio_outliers.csv.

### 22:56–23:06 — Full-period build started (storage-light), handed to TZ's Mac
- TZ: download each month, keep what's needed, move raw files to a folder for deletion
  (TZ deletes them; Claude's shell can't delete).
- Measured on the Nov 2024 dump: en.wikipedia ends at ~47% of the compressed file (1.64 of
  3.49 GB; 9.1 of 20.05 GB decompressed) → only the first 55% of each pageview dump is
  downloaded (HTTP range); if en.wikipedia runs past it, +10% is fetched automatically.
- New code/monthly_pipeline.py (resumable): per month 2022-01..2025-01 —
  clickstream: full file, size = server Content-Length + gzip -t → slice of every row
  touching the 38,685 CANDIDATE pages (not just the 32,339-page subset, so a smaller subset
  can be cut later without re-downloading) → data/slices/clickstream/cs_rows_cand_M.tsv.gz.
  pageviews: first 55% of dump → pv_dump_extract.py → data/slices/pageviews/pv_cand_M.tsv.
  Raw files → _to_delete/clickstream, _to_delete/pageviews.
- Fixes on the way: Wikimedia returns 403 to Python's default user agent (now sends one);
  sandbox can't delete, so gzip can't replace its input → slice written straight to .gz.
- Done in Claude's sandbox before handing over: clickstream 2022-01, 2024-01..05
  (4.3–4.8M rows each). Pageviews: none finished yet (2022-01/02 partly downloaded).
- Sandbox is slow for this (3-min commands, no background jobs, ~3 MB/s per stream →
  ~60 restarts ≈ 3 h). Made scripts Mac-compatible (awk if no mawk, gzip -dc) and added
  code/run_all.sh to run unattended on TZ's Mac. UNTESTED on macOS.
- Caveat: candidates come from the DRAFT seeds — if seeds change, new pages need a
  re-download.

### 23:07 → 08:00 (Nov 17–18) — Full-period run on TZ's Mac (code/run_all.sh)
- Ran unattended on the Mac (Python 3.13, indexed_bzip2 2.0.0). Fix at 23:48: downloads
  are now topped up whenever one finishes (before, the clickstream slot sat idle for most
  of each 20-min run, so clickstream lagged).
- Result: clickstream 37/37 months, pageviews 35/37. 2024-06 and 2024-10 stuck from 02:35
  on: en.wikipedia ran past 55% of those (larger, 4.4 GB) dumps → target raised to 65% and
  re-downloaded correctly, but the re-run imported a stale/empty bz2 block index
  (export_index leaves a 0-byte file on macOS) → indexed_bzip2 "May not clear offsets",
  repeated every 5 s until run_all.sh stopped.

### 08:07 — Fixed and finished the 2 stuck months (Claude, laptop shell)
- pv_dump_extract.py: only imports a non-empty index when resuming; falls back to no index
  if import fails. monthly_pipeline.py: when raising a target, also clears the old index.
- Re-ran 2024-06 (38,173 pages found) and 2024-10 (38,560). Pipeline: ALL DONE 37/37.
- Checks (all 37 months): clickstream slices 4.08–4.95M rows/month; pageviews pages found
  rise smoothly 36,061 (2022-01) → 38,684 (2024-12) as newer pages come into existence;
  only 2024-06 and 2024-10 needed 65% of the dump. 2024-11 slice identical to the pilot π
  on all 32,339 pages. DONE.
- Storage: data/slices = 2.5 GB kept; _to_delete = 44 GB (TZ to delete).

## Session 3 — 2026-11-18

### 09:04–10:01 — Link graph check (TZ chose option 2: keep clickstream links as U, use one
### full snapshot only to measure how far off they are)
- Availability checked: dumps.wikimedia.org + Debian mirror keep only 2026-05..2026-11 enwiki
  dumps; Internet Archive has enwiki snapshots only up to 2022-05 (page + pagelinks, old
  table layout, no redirect file found). No mid-2022–2025 snapshot found anywhere.
- Downloaded enwiki-20261101 page / redirect / linktarget / pagelinks (11.26 GB) into
  Claude's cloud workspace (not the laptop); all 4 md5 = Wikimedia's dumpstatus.json. DONE.
  Raw dumps deleted from the cloud workspace afterwards.
- New code/linkgraph_extract.py (replaces subgraph_links.py): follows renamed pages (2024
  title → 2026 redirect → current page, links mapped back to the 2024 title), resolves links
  that point at redirects, filters pagelinks with mawk. Tested on a synthetic dump in BOTH
  layouts (correct 10/10 edges).
- Bug found: 2025-26 dumps put one row per line after "INSERT INTO ... VALUES"; the old
  subgraph_links.py (and my first run) only parsed rows on the INSERT line → 0 matches.
  Fixed; subgraph_links.py would fail the same way on current dumps (superseded).
- Result: 38,646 of 38,685 candidates still exist (39 deleted; 1,038 now redirects =
  renamed/merged, 162 merged into another candidate). 1,674,665,490 pagelinks rows scanned
  → 3,156,121 links among candidates; 2,796,514 among the 32,339-page pilot subset.

### 10:01 — Comparison: clickstream links (current U) vs full 2026 link graph, pilot subset
| month | CS links | share of true links seen | CS links still in 2026 | clicks on links in 2026 | median out-degree CS/full | pages with no CS out-link |
|---|---|---|---|---|---|---|
| 2022-01 | 542,163 | 17.4% | 89.8% | 96.0% | 0.19 | 3,306 |
| 2023-06 | 562,980 | 18.5% | 91.8% | 96.5% | 0.20 | 1,923 |
| 2024-10 | 639,428 | 21.5% | 94.1% | 97.0% | 0.23 | 349 |
| 2025-01 | 652,913 | 22.1% | 94.8% | 97.7% | 0.24 | 375 |
- Clickstream sees only ~1 in 5 real links (the rest get <10 clicks/month), but those links
  carry ~97% of link clicks and ~94% of them still exist in 2026 → what U contains is real.
- "Still in 2026" rises 90% → 95% from 2022 to 2025: link-graph drift over time is visible
  but modest (~5–10% of clicked links removed or renamed over 2–4 years). Links ADDED after
  2024 can't be measured without a 2024 snapshot (UNVERIFIED size).
- Full graph has 121 pages with no out-link inside the subset vs 349 in CS (Oct 2024).
- Diagnostic only (not the fitted model): standard PageRank (α=0.85, uniform teleport) on
  the subset —
  - PR with U from CS (Oct 2024) vs PR with U from full graph: Spearman 0.81, top-100
    overlap 53%, top-1000 overlap 70%, L1 0.40 → the choice of U changes the baseline a lot.
  - vs Nov 2024 pageview shares π: PR(U_CS) Spearman 0.42 (top-100 overlap 14%);
    PR(U_full) Spearman 0.37 (10%). CS-based U fits better because it is already
    filtered by behavior → it is NOT a purely structural "uniform" baseline.
- OPEN (team): which U for the model. CS links: time-matched but behavior-filtered (blurs
  the uniform-vs-counted β comparison). Full 2026 graph: structural, but 2 years late.
- Outputs (cloud, to copy to laptop data/linkgraph/ when it reconnects — laptop was offline
  at 10:01): edges_full_20261101_cand.tsv.gz (+ .log.txt), cmp_2026.json, cmp_2026.by_month.csv,
  cmp_2026.pagerank.csv.gz.

### 11:47 — Link-graph outputs copied to laptop
- 5 files → ~/Stochastic Project/data/linkgraph/, 2 scripts → code/. md5 of all 7 match the
  cloud copies. DONE.

### 17:03–19:25 — Time drift of the link graph (TZ: measure it; if significant, get a
### mid-window snapshot)
- Re-checked for a mid-window (2023) link-table snapshot: none. Wikimedia + mirrors
  your.org, umu.se, accum.se, pdapps hold only 2026 dumps; Internet Archive enwiki items stop
  at 2022-05-01 (searched enwiki-2022*/2023*/2024*). A full mid-window pagelinks graph is
  not obtainable as a download.
- Substitute (code/wikitext_drift_fetch.py): random sample of subset pages, MediaWiki API
  revision live on 2023-07-01 vs current revision (2026-11-18), [[links]] parsed from the
  wikitext. Caveats: wikitext links only (no template/navbox links) — same method at both
  dates, so the CHANGE is comparable; a link re-pointed from a redirect to its target counts
  as a change (slight overstatement).
- Wikimedia API limit for unauthenticated clients ≈ 10 requests / ~45 s, from Claude's
  sandbox AND TZ's Mac. v1 (2,000 pages, 2 calls each) would take ~7 h → v2: stratified
  200 election + 200 control pages, current versions 50 per request. Run on TZ's Mac
  (~2 h). 420 pages fetched (incl. 10 random pages from v1); 409 usable (11 pages had
  no version on 2023-07-01 — created later).
- Results (code/drift_analysis.py; mean [95% bootstrap CI], median) — links to other
  subset pages, i.e. what U uses:
  - kept from mid-2023: 0.893 [0.878, 0.907], median 0.944
  - share of today's links that are new since mid-2023: 0.202 [0.180, 0.223], median 0.136
  - Jaccard: 0.737 [0.715, 0.759]
  - row difference of uniform U (total variation distance): 0.227 [0.206, 0.249], median 0.167
  - per year ≈ 3% of links removed (geometric), ~6% added (3.4-year span)
  - election 0.248 [0.219, 0.276] vs control 0.206 [0.176, 0.238] — election pages drift a
    bit more; CIs overlap (not significant at this sample size).
  - For scale, same pages: U row from clickstream (Oct 2024) vs full 2026 graph:
    TV 0.763 [0.748, 0.780] → coverage gap is ~3x bigger than the 3.4-year time drift.
- Interpretation: drift is real but moderate — a 2026-based U row puts ~23% of its mass on
  different links than mid-2023 (less for late-2024 months, more for 2022). OPEN (team):
  accept 2026 graph as U with this stated limitation, or a fuller mid-2023 reconstruction
  (all 32k pages ≈ 40 h at the API limit — not practical without higher API limits).
- Outputs → laptop data/linkgraph/: drift_sample.jsonl, drift_per_page.csv,
  drift_summary.json; code → code/ (md5 checked).

## Session 4 — 2026-11-29 (prep for project review, due Thu Dec 3)

### 07:45 — Dataset audit (TZ: is it complete?)
- On the laptop: clickstream + pageview slices for all 37 months (2.4 GB), the full
  2026-11-01 link graph among candidates, drift sample, pilot inputs for Nov 2024. Nothing
  more needs downloading.
- Not yet built: model inputs (U, C, v, π) for months other than Nov 2024 — to generate
  from data/slices. Still OPEN decisions: final subset size, seeds/controls (draft), which U,
  v definition, π redirect handling.

### 07:50–08:15 — Base model + fitted parameters, pilot month (code/pagerank_model.py,
### run_pilot.py, benchmarks.py; run in Claude's cloud workspace)
- Model: P(θ) = α[(1−β)U + βC_Oct] + (1−α)·1·v(γ)ᵀ, v(γ) = (1−γ)·uniform + γ·v_entry,Oct;
  rows with U but no C (or reverse) borrow the other; pages with neither (349) jump with v.
  Stationary π̂ by power iteration (tol 1e−10). Fit: minimise KL(π_Nov‖π̂) — 150-point grid,
  then Nelder–Mead.
- Checks PASS: non-dangling rows sum to 1; α→0 gives the jump vector (uniform, or v_entry
  when γ≈1); standard PageRank equals networkx.pagerank on a 300-node test graph (max diff
  2e−12).
- Results, 32,339 pages, evaluate Nov 2024 (KL lower = better; Spearman of page ranks):
  | model | θ = (α, β, γ) | KL | TV | Spearman | top-100 | top-1000 |
  |---|---|---|---|---|---|---|
  | standard PageRank, U_cs | (0.85, 0, 0) | 1.128 | 0.516 | 0.42 | 14% | 21% |
  | standard PageRank, U_full | (0.85, 0, 0) | 1.247 | 0.545 | 0.37 | 10% | 19% |
  | fitted, U_cs | (0.247, 0.891, 0.933) | 0.354 | 0.257 | 0.91 | 35% | 63% |
  | fitted, U_full | (0.241, 1.000, 0.931) | 0.354 | 0.257 | 0.91 | 34% | 63% |
  | benchmark: uniform | — | 1.262 | 0.557 | — | 0% | 6% |
  | benchmark: π̂ = v_entry,Oct | — | 0.402 | 0.283 | 0.89 | 35% | 62% |
  | benchmark: π̂ = π_Oct (last month) | — | 0.312 | 0.229 | 0.95 | 33% | 67% |
- Reading:
  - Standard PageRank barely beats uniform on real traffic (KL 1.13 vs 1.26).
  - α̂ ≈ 0.24: readers follow a link ~1 in 4 steps, not 85%. Matches the data: only 19.3%
    of arrivals at subset pages come from in-subset link clicks (rest = entries from search,
    external, no referrer).
  - γ̂ ≈ 0.93: jumps go where real visitors enter, not uniformly. Biggest single effect
    (γ alone: KL 1.13 → 0.76; β alone → 0.92; α alone → 1.03).
  - β̂ ≈ 0.9–1: counted clicks beat uniform link choice, but weakly identified at small α
    (KL 0.385 at β=0 vs 0.359 at β=0.75 when α=0.3).
  - Fitted chain is insensitive to the choice of U (β≈1 → C dominates).
  - The fitted chain beats "entries only" (0.354 vs 0.402) but NOT "last month's shares"
    (0.312): as a predictor it is worse than persistence. It is a descriptive model (as
    the professor asked), and this benchmark belongs in the report's critique.
- Outputs → laptop data/model/ (results json, grids, per-page π̂, log); code → code/ and
  project (md5 checked).

### 08:00–08:25 — Model explained; generalized fitting + evaluation plan proposed (not built)
- Explained in chat (for the report/meeting): what α, β, γ and ν mean; how β (which link,
  depends on the current page) differs from γ (where a jump lands, same from every page);
  closed form π̂ = (1−α)·ν_γ·(I − αL_β)⁻¹ = (1−α)·ν_γ·Σ α^k L_β^k (visits start from ν,
  spread along links, stop with prob. 1−α; expected clicks per visit = α/(1−α): 5.7 for
  standard PageRank vs 0.33 fitted).
- Fitting math written out: KL(π‖π̂) minimisation = maximum likelihood of the month's views
  as draws from π̂ (multinomial); power iteration converges at rate α; analytic gradients
  ∂π̂/∂γ = (1−α)(ν_entry − uniform)M, ∂π̂/∂β = α·π̂(C−U)M, ∂π̂/∂α = (π̂L − ν)M with
  M = (I − αL)⁻¹ — explains why β is weakly identified (its effect is scaled by α).
- Proposed (NOT built yet): month_inputs.py (build any month from data/slices, fixed page
  set, cached), fitting.py (warm-start from previous θ̂), evaluate.py with experiments:
  (1) θ̂_t time series with page-bootstrap CIs; (2) staleness matrix
  E(s,t) = KL(θ̂_s on t) − KL(θ̂_t on t), inputs updated vs frozen; (3) refit policies
  (never / every 1-3-6-12 months / triggered at (1+δ)×loss) vs mean KL and #refits;
  (4) event response at Nov 2022 and Nov 2024, election vs control; (5) 2023↔2024
  cross-year validation; benchmarks (persistence, entries-only) in every table.
  Needs first: final page set and choice of U.

---

## Open items
- [x] π_Nov: done from monthly dump (22:51)
- [ ] π: include redirect views or not? (621 pages with clickstream/pageviews ratio > 1.5)
- [x] Full build downloads: all 37 months sliced (08:07 Nov 18); TZ to empty _to_delete/ (44 GB)
- [ ] Then: cut final subset + per-month inputs from data/slices/ (only Nov 2024 built so far)
- [ ] Rolling fits across months (θ per month; how fast does each model go stale), surge propagation
- [ ] Write-up for the Dec 3 review: dataset + tools, model definition, results and how computed
- [ ] Subset size 32k vs 5–10k target: lower k1/k2 or raise floor?
- [ ] 9 control seeds relabelled election by the overlap rule — review
- [ ] RMS_Titanic not found (title?); Attempted_assassination… dropped by floor (rename?)
- [ ] v definition: include type 'other' (article→article, no link) or not?
- [ ] Leakage 62%: decide how to report / whether to add an "outside" absorbing state
- [ ] Review control_pool.txt (remove anything that surged around Nov 2024)
- [ ] Team names → owners of A / B / C
- [ ] Number of instructor meetings held so far (need ≥3 by Dec 3)
- [ ] Finalize seeds.txt
- [x] Link graph snapshot: none exists for mid-2022–2025; 2026-11-01 extracted and compared (Session 3)
- [ ] Choose U for the model: clickstream links (time-matched, behavior-filtered) vs full 2026 graph (time drift measured 19:25: TV ≈ 0.23 over 3.4 yr vs 0.76 coverage gap)
- [x] data/linkgraph/ outputs copied to the laptop 11:47 Nov 18 (md5 of all 7 files checked)
- [ ] Verify the literature references before citing
- [ ] Duplicate log at claude/LOG.md (older copy, stops at 21:23–21:27) — delete or keep in sync

## Files
Project (claude.ai) code/ folder and laptop ~/Stochastic Project/code/ hold the same scripts.
| File | Purpose | Status |
|---|---|---|
| cs_tools.sh | streaming clickstream filters (rows / links / inflow) | DONE (run on real data) |
| select_subset_staged.py | subset selection, staged version of select_subset.py v2 | DONE (run on real data) |
| build_month_inputs.py | U, C, v, π + validation for one month | DONE (pilot Nov 2024) |
| pv_dump_extract.py | π from monthly pageview dump (en.wikipedia, subset titles) | DONE (matches API exactly on 26 pages) |
| monthly_pipeline.py | per-month download → slice → raw to _to_delete (2022-01..2025-01) | DONE (37/37 months) |
| run_all.sh | runs monthly_pipeline.py until ALL DONE (for TZ's Mac) | DONE (ran on TZ's Mac) |
| fetch_pageviews.py | resumable pageviews API fetch | works, but rate-limited — not used |
| select_subset.py | original one-shot version (needs lots of RAM) | superseded for the laptop |
| linkgraph_extract.py | full link graph among candidates from an enwiki SQL dump (renames + redirects) | DONE (2026-11-01 run) |
| wikitext_drift_fetch.py | sample pages' wikitext links at 2023-07-01 vs now (MediaWiki API; run on TZ's Mac) | DONE (409 pages) |
| drift_analysis.py | drift metrics + CIs, election vs control, vs coverage gap | DONE |
| pagerank_model.py | model P(θ), stationary distribution, KL fit of α, β, γ | DONE (pilot) |
| run_pilot.py | baseline + fit for Nov 2024, both U versions, validation checks | DONE |
| benchmarks.py | persistence / entries / uniform benchmarks vs the chain | DONE |
| compare_linkgraphs.py | clickstream links vs full graph + PageRank diagnostic | DONE |
| subgraph_links.py | old version — fails on 2025-26 dump layout | SUPERSEDED by linkgraph_extract.py |
| control_pool.txt | candidate control seed titles (107) | DRAFT |
| seeds.txt | draft election seed titles (35) | DRAFT |
| LOG.md | this log | live |

Laptop data (~/Stochastic Project/data/):
- slices/clickstream/, slices/pageviews/ — all 37 months (2022-01..2025-01), 38,685 candidate pages (2.4 GB)
- linkgraph/ — full 2026-11-01 link graph among candidates, comparison + drift results
- model/ — pilot base model + fit results (json, grids, per-page π̂)
- pilot/2024-11/ — pages, U, C, rows, v, pi, validation.txt — COMPLETE
- subset_pilot.txt (+ .csv, .log.txt) — 32,339 pages
- work/ — intermediate filtered files + subset.log.txt
- raw/ — leftovers only (raw downloads were moved to _to_delete/ by the pipeline)

## 2026-12-01 — three-month comparison, fit fix, repo prep
- DONE: run_months.py — builds a month from the slices (U, C from month t−1 link rows; ν from t−1 'external' rows; π from month t pageviews) and fits it. Rebuilding Nov 2024 reproduces the pilot exactly (standard 1.128, fitted 0.354).
- DONE: KL by month (standard / refit / Nov-2024 θ reused / last month's shares): 2024-11 1.128/0.354/0.354/0.312; 2024-12 1.119/0.342/0.342/0.328; 2022-11 0.952/0.197/0.198/0.169. Random month drawn with seed 20261201 = 2022-11 (midterm month; kept). Results: data/model/months_compare.csv.
- DONE: fit fix in pagerank_model.py — Nelder–Mead now starts from the 3 best grid points (single start got stuck at γ=0.999 for Nov 2022, refit 0.206 > carried-over 0.198).
- DONE: repo prep — .gitignore (data/ excluded except data/model/*.json,*.csv), README.md, code paths made relative to repo root (run_months.py, benchmarks.py, drift_analysis.py), old select_subset.py and subgraph_links.py in code/old/. git dry run: 27 files.
- OPEN: push to github.com/TZANG1/StochasticPageRank (GitHub not linked to Claude).
- UNTESTED: benchmarks.py and drift_analysis.py with the new relative paths (paths checked to exist; scripts not re-run).
- DONE: link-graph structure on the 32,339 pages (one-off script, not saved). Clickstream U (Oct 2024): 639,428 edges, mean in/out degree 19.8 (out median 12, in median 10); dangling 349 (1.1%); largest strongly connected component 31,397 (97.1%), remaining components size ≤ 3. Full 2026 graph: 2,796,514 edges, mean 86.5 (out median 58, in median 38); dangling 121 (0.4%); largest SCC 31,891 (98.6%). Pages outside the largest SCC hold ~1% of pageviews.
- DONE: added .env and .env.* to .gitignore (secrets).
