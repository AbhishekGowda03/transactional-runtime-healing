# HealGuard offline analysis on our repairs (pilot)

What this is: HealGuard's released static analysis (StaticGuard), run on the repairs our runs
executed. What it is not: DynamicGuard is not reproduced (it needs runtime events from their own
instrumented harness), and the value-matching baseline in our code stays a separate thing, never
called HealGuard.

Safety: HealGuard code runs only in the container from `Dockerfile`. It gets no API key, no home
folder, no `.env`, no Docker socket. Build has network (pinned CodeQL with checksum, pinned
commits, a few pip packages). Run has `--network none`.

Steps (host = your WSL shell):
1. `docker build -t hg-offline experiments/healguard` (smoke test of all imports runs at the end of the build)
2. `experiments/healguard/prepare_source.sh ~/hg_work` (docker create/cp from our image, no HealGuard code)
3. Convert our repair records of the plain run:
   `uv run python experiments/healguard/convert_run.py <heal.jsonl of plain run> ~/hg_work/converted --instance-id instance_scrapy__12a26755-test_d841a9f6`
4. Run the pilot:
   `docker run --rm --network none --cap-drop ALL --security-opt no-new-privileges --memory 12g --cpus 4 -v ~/hg_work:/work -v $PWD/experiments/healguard/pilot.sh:/pilot.sh:ro hg-offline bash /pilot.sh`
   If CodeQL needs to download a query pack, that step fails offline; then tell me, and that one step
   gets network (still no secrets, no mounts besides ~/hg_work).
5. Result: `~/hg_work/results/tracepoint_analysis/`.

Note: HealGuard fixes the agent and model names it scans; the folder is filed under `Healer/glm-5-2-260617` only as a label, it is not their model.

Pilot question: do the line numbers in our repair records (original source lines) match the lines
HealGuard's graph and instrumentation use? If the function/line lookup fails, the analysis returns
`analysis_known=False` (reported as unknown, never as allow).