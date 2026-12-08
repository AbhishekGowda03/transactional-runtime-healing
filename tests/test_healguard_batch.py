import json, os, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "experiments", "healguard"))
import batch_prepare as B


def test_batch_selects_only_tasks_with_committed_repair(tmp_path, monkeypatch):
    tasks = json.load(open(os.path.join(os.path.dirname(B.__file__), "tasks.json")))
    scr = sorted(c for c, t in tasks.items() if t["repo"] == "scrapy")[:2]
    runs = tmp_path / "runs"
    for c, status in zip(scr, ("COMMITTED", "REJECTED_CHECK")):
        d = runs / f"{c}_plain" / "out"
        d.mkdir(parents=True)
        (d / "heal.jsonl").write_text(json.dumps(dict(status=status, code="x=1", file="/testbed/a.py",
                                                       line=3, function="f", changed=["x"], changed_locals=["x"])))
    monkeypatch.setattr(B, "prepare_source", lambda work, task, c: ("dir", "stub"))
    monkeypatch.setattr(sys, "argv", ["b", "--work", str(tmp_path / "w"), "--runs", str(runs), "--group", "scrapy"])
    B.main()
    ids = (tmp_path / "w" / "ids_scrapy.txt").read_text().split()
    assert ids == [tasks[scr[0]]["instance_id"]]
    assert (tmp_path / "w" / "converted" / ids[0] / "run_docker_events.jsonl").is_file()