#!/bin/bash
# run_all.sh — run monthly_pipeline.py over and over until every month (2022-01..2025-01)
# is sliced. Safe to stop (Ctrl-C) and start again: everything resumes.
# Raw files end up in _to_delete/ — empty that folder whenever you like, even mid-run.
#
#   cd ~/"Stochastic Project" && bash code/run_all.sh
cd "$(dirname "$0")/.." || exit 1
for i in $(seq 1 300); do
  out=$(python3 code/monthly_pipeline.py --budget 1200 --pv-streams 2 2>&1)
  echo "$out" | tee -a data/slices/run_all.out | grep -E "clickstream:|pageviews|progress|Error|error"
  echo "$out" | grep -q "ALL DONE" && { echo "ALL DONE"; exit 0; }
  sleep 5
done
echo "stopped after 300 runs without finishing — check data/slices/pipeline_log.txt"
