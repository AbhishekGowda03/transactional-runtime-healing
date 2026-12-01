"""Probe the 48 SWE-bench tasks of HealBench: which image, which Python, which layout.

HealBench (github.com/IntelligentDDS/HealGuard, datasets/healbench.jsonl) has 265 tasks. 217 come from
R2E-Gym-Lite (probed by python_versions.py). The other 48 come from
  SWE-Bench-Pro        10  image jefzda/sweap-images:<dockerhub_tag>, repository in /app
  SWE-Bench-Full-Test  32  } no tag: image sweb.eval.x86_64.<origin_instance_id>:latest (HealGuard builds
  SWE-Bench-Verified    6  } it locally), repository in /testbed, Python from a conda environment

For the 38 SWE-bench Full/Verified tasks this script first looks for a local image (the name HealGuard
builds), then pulls the prebuilt image from the swebench namespace on Docker Hub
(swebench/sweb.eval.x86_64.<owner>_1776_<repo>-<number>:latest). Nothing is built here; a task whose
image can be neither found nor pulled is recorded as such (then HealGuard's own builder is the way:
`scripts/agenticheal.py::_build_swebench_images`).

For each task the image is started once and the script reports: the interpreter and its version,
whether pytest imports there, which of /testbed and /app holds the repository, the repository's HEAD.
Results go to a jsonl file; the run is resumable (finished tasks are skipped, failed probes retried)
and stops after 5 failures in a row so that a broken Docker does not burn hours.

  uv run python experiments/healbench/probe_swe.py --dataset ~/HealGuard/datasets/healbench.jsonl \
      --out results/healbench/swe_probe.jsonl --limit 3 --rmi     # a first try
  uv run python experiments/healbench/probe_swe.py --dataset ... --out ... --rmi
  uv run python experiments/healbench/probe_swe.py --dataset ... --out ... --summary
"""
import argparse
import collections
import json
import os
import re
import subprocess
import sys
import time

REMOTE_NAMESPACE = "swebench"

# runs inside the image; prints lines starting with TXH_
# (--entrypoint bash: the SWE-Bench Pro images set /usr/bin/bash as their entrypoint, so a plain
# `docker run IMAGE bash -lc ...` makes bash try to execute itself as a script: exit 126)
INSIDE = r"""
for p in /testbed/.venv/bin/python /opt/miniconda3/envs/testbed/bin/python /app/.venv/bin/python; do
  if [ -x "$p" ]; then PY="$p"; break; fi
done
if [ -z "$PY" ]; then PY=$(command -v python3 || command -v python); fi
echo "TXH_PY=$PY"
$PY -c 'import sys; print("TXH_VER %d %d %d" % sys.version_info[:3])' 2>&1 | tail -1
$PY -c 'import pytest; print("TXH_PYTEST " + pytest.__version__)' 2>&1 | tail -1
for d in /testbed /app; do
  if [ -d "$d/.git" ]; then echo "TXH_DIR=$d"; echo "TXH_HEAD=$(git -C $d rev-parse HEAD 2>/dev/null)"; fi
done
"""


def is_pro(rec):
    return bool(rec.get("dockerhub_tag")) and "/" not in rec["dockerhub_tag"]


def swe_records(rows):
    return [r for r in rows if r["source_dataset"] != "R2E-Gym-Lite"]


def candidate_images(rec):
    """Image names to try, in order."""
    if is_pro(rec):
        return ["jefzda/sweap-images:%s" % rec["dockerhub_tag"]]
    oid = rec["origin_instance_id"]
    local = "sweb.eval.x86_64.%s:latest" % oid
    remote = "%s/sweb.eval.x86_64.%s:latest" % (REMOTE_NAMESPACE, oid.replace("__", "_1776_"))
    return [local, remote]


def have_image(image):
    p = subprocess.run(["docker", "images", "-q", image], capture_output=True, text=True)
    return bool(p.stdout.strip())


def pull(image, timeout=3600, attempts=3):
    """Pull with retries: a dropped connection (unexpected EOF, TLS timeout) is common in WSL.
    Returns (ok, message); the message leaves out Docker Desktop's proxy notice."""
    msg = ""
    for i in range(attempts):
        try:
            p = subprocess.run(["docker", "pull", image], capture_output=True, text=True, timeout=timeout)
        except subprocess.TimeoutExpired:
            msg = "timeout"
            continue
        if p.returncode == 0:
            return True, ""
        lines = [l.strip() for l in (p.stderr + "\n" + p.stdout).splitlines()
                 if l.strip() and "dialing registry" not in l and "no HTTPS proxy" not in l]
        msg = " / ".join(lines[-3:])[-300:]
        if "not found" in msg or "manifest unknown" in msg or "denied" in msg:
            break                                     # retrying cannot help
        time.sleep(10 * (i + 1))
    return False, msg


def resolve(rec):
    """(image, error). An existing local image wins; otherwise the candidates are pulled in order."""
    errors = []
    cands = candidate_images(rec)
    for image in cands:
        if have_image(image):
            return image, ""
    for image in cands:
        if image.startswith("sweb.eval."):
            continue                                  # a local-only name cannot be pulled
        ok, err = pull(image)
        if ok:
            return image, ""
        errors.append("%s: %s" % (image, err))
    return None, " | ".join(errors)[:400]


def parse(text):
    """The TXH_ lines of the probe output as a dict."""
    out = {}
    for line in text.splitlines():
        m = re.match(r"TXH_(PY|DIR|HEAD)=(.*)", line)
        if m:
            out.setdefault(m.group(1).lower(), m.group(2).strip())
            continue
        m = re.match(r"TXH_VER (\d+) (\d+) (\d+)", line)
        if m:
            out["python"] = [int(m.group(1)), int(m.group(2))]
            out["python_full"] = "%s.%s.%s" % m.groups()
            continue
        m = re.match(r"TXH_PYTEST (.*)", line)
        if m:
            v = m.group(1).strip()
            out["pytest"] = v if re.fullmatch(r"[0-9][\w.+-]*", v) else ""
            out["pytest_error"] = "" if out["pytest"] else v[:120]
    return out


def image_platform(image):
    """"os/architecture" of a local image, or ""."""
    p = subprocess.run(["docker", "image", "inspect", "--format", "{{.Os}}/{{.Architecture}}", image],
                       capture_output=True, text=True)
    return p.stdout.strip() if p.returncode == 0 else ""


def probe(image, timeout=900):
    try:
        p = subprocess.run(["docker", "run", "--rm", "--entrypoint", "bash", image, "-lc", INSIDE],
                           capture_output=True, text=True, timeout=timeout)
    except subprocess.TimeoutExpired:
        return {}, "timeout"
    except Exception as e:
        return {}, repr(e)[:300]
    info = parse(p.stdout)
    if "python" not in info:
        return info, "exit %s: image platform %s, host %s: stdout=%r stderr=%r" % (
            p.returncode, image_platform(image) or "?", os.uname().machine, p.stdout.strip()[-100:],
            p.stderr.strip()[-150:])
    return info, ""


def load(path):
    return [json.loads(l) for l in open(path, encoding="utf-8") if l.strip()]


def summary(rows, done):
    by = collections.defaultdict(collections.Counter)
    for r in swe_records(rows):
        repo = r["repo"].split("/")[-1]
        rec = done.get(r["instance_id"])
        if rec is None:
            by[repo]["not yet probed"] += 1
        elif not rec.get("python"):
            by[repo]["probe failed"] += 1
        elif tuple(rec["python"]) >= (3, 9):
            by[repo]["3.9+"] += 1
        elif tuple(rec["python"]) >= (3, 7):
            by[repo]["3.7-3.8"] += 1
        else:
            by[repo]["below 3.7"] += 1
    keys = ["3.9+", "3.7-3.8", "below 3.7", "probe failed", "not yet probed"]
    print("%-14s" % "repo" + "".join("%15s" % k for k in keys) + "%8s" % "total")
    tot = collections.Counter()
    for repo, c in sorted(by.items(), key=lambda kv: -sum(kv[1].values())):
        print("%-14s" % repo + "".join("%15d" % c[k] for k in keys) + "%8d" % sum(c.values()))
        tot.update(c)
    print("%-14s" % "all" + "".join("%15d" % tot[k] for k in keys) + "%8d" % sum(tot.values()))
    versions = collections.Counter(r.get("python_full") for r in done.values() if r.get("python"))
    print("interpreter versions:", dict(sorted(versions.items())))
    dirs = collections.Counter(r.get("dir") for r in done.values())
    print("repository folders:", dict(dirs))
    nopytest = [r["instance_id"] for r in done.values() if r.get("python") and not r.get("pytest")]
    print("pytest missing in:", nopytest or "none")


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--dataset", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--limit", type=int, default=0, help="probe at most this many tasks")
    ap.add_argument("--rmi", action="store_true", help="remove each image after probing it")
    ap.add_argument("--summary", action="store_true")
    a = ap.parse_args(argv)
    rows = load(a.dataset)
    done = {}
    if os.path.exists(a.out):
        for r in load(a.out):                       # failed probes are retried, later lines win
            if r.get("python"):
                done[r["instance_id"]] = r
    if not a.summary:
        os.makedirs(os.path.dirname(a.out) or ".", exist_ok=True)
        failures = taken = 0
        for r in swe_records(rows):
            if r["instance_id"] in done:
                continue
            if a.limit and taken >= a.limit:
                break
            taken += 1
            image, err = resolve(r)
            info = {}
            if image:
                info, err = probe(image)
            rec = dict(instance_id=r["instance_id"], repo=r["repo"].split("/")[-1],
                       source=r["source_dataset"], origin=r.get("origin_instance_id"),
                       image=image, base_commit=r["base_commit"], error=err,
                       time=time.strftime("%Y-%m-%d %H:%M:%S"), **info)
            with open(a.out, "a", encoding="utf-8") as f:
                f.write(json.dumps(rec) + "\n")
            if info.get("python"):
                done[r["instance_id"]] = rec
            print(rec["repo"], r["instance_id"][-24:], image, info.get("python_full"), info.get("dir"),
                  "pytest=%s" % (info.get("pytest") or "no"),
                  "HEAD==base" if info.get("head") == r["base_commit"] else "HEAD!=base",
                  err[:160], flush=True)
            failures = failures + 1 if not info.get("python") else 0
            if failures >= 5:
                print("5 probes in a row failed: stopping (see the message above); rerun to retry")
                break
            if a.rmi and image and info.get("python"):      # a failed image is kept for inspection
                subprocess.run(["docker", "rmi", "-f", image], capture_output=True)
    summary(rows, done)


if __name__ == "__main__":
    main()