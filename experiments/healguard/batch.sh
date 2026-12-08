#!/usr/bin/env bash
# Runs inside the throw-away container (--network none). usage: bash /batch.sh /work/ids_<name>.txt
# Results are kept in /work/results; finished steps are reused, so a stopped batch can be restarted.
set -euo pipefail
IDS="${1:?ids file}"
AG=Healer; MD=glm-5-2-260617          # fixed names HealGuard scans; labels only, not their model
cd /opt/hg/src
ln -sfn /work/raw datasets/raw_repo_source_code
mkdir -p /work/results && rm -rf results && ln -sfn /work/results results
cd scripts
python run_build_sink_rules.py > /work/log_rules.txt 2>&1
python run_find_points_sinks.py    --instance-file "$IDS" --parallel 1 --codeql-ram 8192 --timeout 7200 2>&1 | tee -a /work/log_sinks.txt
python run_find_points_keypoints.py --instance-file "$IDS" --parallel 1 --codeql-ram-mb 8192 --timeout 7200 2>&1 | tee -a /work/log_keypoints.txt
ARGS=(); while read -r id; do [ -n "$id" ] && ARGS+=(--instance-id "$id"); done < "$IDS"
python run_instrument_all.py "${ARGS[@]}" --parallel 1 2>&1 | tee -a /work/log_instrument.txt
D=/opt/hg/src/results/healbench/$AG/$MD
mkdir -p "$D"
while read -r id; do [ -n "$id" ] && { rm -rf "$D/$id"; cp -r "/work/converted/$id" "$D/$id"; }; done < "$IDS"
python run_guard_analysis_tracepoint.py --agent "$AG" --model "$MD" "${ARGS[@]}" --limit 0 --parallel 1 2>&1 | grep "Analyzed instance" | cut -c1-400 | tee -a /work/log_analysis.txt