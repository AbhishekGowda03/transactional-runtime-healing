#!/usr/bin/env bash
# Runs inside the throw-away container (started with --network none, see README.md).
set -euo pipefail
ID=instance_scrapy__12a26755-test_d841a9f6
cd /opt/hg/src
ln -sfn /work/raw datasets/raw_repo_source_code
mkdir -p /work/results && rm -rf results && ln -sfn /work/results results
echo "$ID" > /work/pilot_ids.txt
cd scripts
python run_build_sink_rules.py            2>&1 | tee /work/log_rules.txt
python run_find_points_sinks.py   --instance-file /work/pilot_ids.txt --parallel 1 2>&1 | tee /work/log_sinks.txt
python run_find_points_keypoints.py --instance-file /work/pilot_ids.txt --parallel 1 2>&1 | tee /work/log_keypoints.txt
python run_instrument_all.py --instance-id "$ID" --parallel 1             2>&1 | tee /work/log_instrument.txt
# result folder written by convert_run.py on the host before this step
mkdir -p /opt/hg/src/results/healbench/Healer/glm-5-2-260617
rm -rf "/opt/hg/src/results/healbench/Healer/glm-5-2-260617/$ID"; cp -r /work/converted "/opt/hg/src/results/healbench/Healer/glm-5-2-260617/$ID"
python run_guard_analysis_tracepoint.py --agent Healer --model glm-5-2-260617 --instance-id "$ID" --limit 0 --parallel 1 2>&1 | tee /work/log_analysis.txt