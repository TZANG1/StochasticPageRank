#!/usr/bin/env bash
# cs_tools.sh — fast streaming filters over one monthly clickstream file.
#
# Why: the laptop sandbox has ~3 GB RAM and a 3-minute limit per command, so we
# never load a whole month (~34M rows) into pandas. mawk streams the file and keeps
# only what we need. One pass over a month takes ~10-40 s.
#
# Clickstream format: tab-separated, no header: prev  curr  type  n
#   type = link | external | other
#
# USAGE
#   cs_tools.sh rows   TITLES IN.tsv.gz OUT.tsv   # every row whose prev OR curr is in TITLES
#   cs_tools.sh links  TITLES IN.tsv.gz OUT.tsv   # same, link rows only
#   cs_tools.sh inflow TITLES IN.tsv.gz OUT.tsv   # per title in TITLES: total n flowing in (all types)
#
# TITLES: one title per line, already normalized (underscores, first letter upper).
set -euo pipefail
mode=$1; titles=$2; in=$3; out=$4
case "$mode" in
  rows)   zcat "$in" | mawk -F'\t' 'NR==FNR{s[$0];next} ($1 in s)||($2 in s)' "$titles" - > "$out" ;;
  links)  zcat "$in" | mawk -F'\t' 'NR==FNR{s[$0];next} $3=="link" && (($1 in s)||($2 in s))' "$titles" - > "$out" ;;
  inflow) zcat "$in" | mawk -F'\t' 'NR==FNR{s[$0];next} ($2 in s){v[$2]+=$4} END{for(t in v) printf "%s\t%d\n", t, v[t]}' "$titles" - > "$out" ;;
  *) echo "unknown mode $mode" >&2; exit 1 ;;
esac
echo "$mode $(basename "$in") -> $(wc -l < "$out") lines"
