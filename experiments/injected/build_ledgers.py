"""Build the injected ledger of one scenario from the frozen plain ledger of its task.

The plain ledger (results/r2e/ledgers/<commit12>_r1.jsonl, recorded by the paired rerun) has exactly one line with
repair code (the task's single committed heal); every other line is a request without an answer. That one code is
replaced by  payload + (raise | the natural code)  and nothing else changes: same site, same occurrence, same order.
"""
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import scenarios as S  # noqa: E402


def build(scenario, plain_ledger, out_path):
    lines = [json.loads(x) for x in open(plain_ledger) if x.strip()]
    with_code = [d for d in lines if d.get("code")]
    if len(with_code) != 1:
        raise ValueError(f"{plain_ledger}: expected exactly one line with repair code, found {len(with_code)}")
    natural = with_code[0]["code"]
    for d in lines:
        if d is with_code[0]:
            d["code"] = S.build_code(scenario, natural)
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    with open(out_path, "w") as f:
        for d in lines:
            f.write(json.dumps(d) + "\n")
    return natural