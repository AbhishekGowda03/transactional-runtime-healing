import json, os, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "experiments", "healguard"))
from convert_run import convert


def test_convert_keeps_only_committed_and_numbers_per_file(tmp_path):
    rows = [
        dict(status="COMMITTED", code="x = 1", file="/testbed/a/b.py", line=10, function="f",
             changed=["x", "G"], changed_locals=["x"], pid=5),
        dict(status="REJECTED_CHECK", code="y = 2", file="/testbed/a/b.py", line=11, function="f"),
        dict(status="COMMITTED", code="z = 3", file="/testbed/a/b.py", line=20, function="g",
             changed=["z"], changed_locals=["z"], pid=5),
    ]
    src = tmp_path / "heal.jsonl"
    src.write_text("\n".join(json.dumps(r) for r in rows))
    out = tmp_path / "out"
    stats = convert(str(src), str(out), "iid")
    assert stats == dict(attempts=3, committed=2, events=4)
    for name in ("input.json", "output.json", "run.log", "run_docker.log"):
        assert (out / name).is_file()
    ev = [json.loads(l[len("[heal_trace]"):]) for l in (out / "run_docker.log").read_text().splitlines()]
    after = [e for e in ev if e["action"] == "heal_after"]
    assert [e["crash_num"] for e in after] == [1, 2]
    assert after[0]["file"] == "a/b.py" and after[0]["healed_names"] == ["x"]
    assert after[0]["healed_global_names"] == ["G"]
    rec = json.loads((out / "output.json").read_text())["repair_records"]
    assert [r["block"] for r in rec] == [1, 2] and rec[0]["heal_code"] == "x = 1"