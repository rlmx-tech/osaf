"""The live loop: judge once, send open decisions, remember final outcomes."""

import json
from pathlib import Path

from osaf_reviewer.judge import Verdict
from osaf_reviewer.live import decide, note_for, read_env_key, run_once


def _cand(cid: str, oid: str = "o1", *, event_type: str = "attack", fatal: bool = False) -> dict:
    return {
        "kind": "candidate", "id": cid,
        "observation": {"id": oid, "event_type": event_type,
                        "payload": {"incident_date": "2026-12-01", "country": "Australia", "fatal": fatal}},
        "source": {"title": "Surfer bitten", "url": f"https://x/{cid}", "body": "..."},
    }


INCIDENT = {"kind": "incident", "id": "i1", "case_number": "OSAF-2026-0001", "incident_date": "2026-12-02",
            "country": "Australia", "submitted_at": "2026-12-02T00:00:00+00:00"}


class FakeGate:
    def __init__(self, rows: list[dict], outcome: str = "rejected"):
        self.rows, self.outcome, self.sent = rows, outcome, []

    def __call__(self, verb: str, stdin: str) -> str:
        if verb == "export":
            return "".join(json.dumps(r) + "\n" for r in self.rows)
        decisions = [json.loads(line) for line in stdin.splitlines()]
        self.sent.append((verb, decisions))
        return "".join(json.dumps({"candidate_id": d["candidate_id"], "observation_id": d["observation_id"],
                                   "outcome": self.outcome, "detail": ""}) + "\n" for d in decisions)


def _verdict(v: str = "not_an_encounter", **kw) -> Verdict:
    return Verdict(v, kw.get("case"), (), None, kw.get("reason", "Listicle."), kw.get("downgraded"),
                   "", kw.get("closure", False))


def _judge(verdicts: dict[str, Verdict], calls: list[str]):
    def fn(cand, incidents):
        calls.append(cand["id"])
        assert [i.case_number for i in incidents] == ["OSAF-2026-0001"]
        return verdicts.get(cand["id"], _verdict())
    return fn


def test_judges_sends_and_remembers(tmp_path: Path):
    gate, calls = FakeGate([_cand("a"), _cand("b"), INCIDENT]), []
    tally = run_once(gate, _judge({}, calls), state=tmp_path, model="m", workers=1)

    assert sorted(calls) == ["a", "b"]
    assert gate.sent[0][0] == "apply"
    assert {d["action"] for d in gate.sent[0][1]} == {"reject"}
    assert tally["rejected"] == 2

    # Second run: both final, nothing judged or sent.
    tally = run_once(gate, _judge({}, calls), state=tmp_path, model="m", workers=1)
    assert sorted(calls) == ["a", "b"] and len(gate.sent) == 1
    assert tally["already_decided"] == 2


def test_a_deferred_decision_is_resent_without_rejudging(tmp_path: Path):
    gate, calls = FakeGate([_cand("a"), INCIDENT], outcome="deferred"), []
    run_once(gate, _judge({"a": _verdict("new")}, calls), state=tmp_path, model="m", workers=1)
    run_once(gate, _judge({}, calls), state=tmp_path, model="m", workers=1)

    assert calls == ["a"]
    assert [s[1][0]["action"] for s in gate.sent] == ["publish", "publish"]


def test_a_newer_observation_is_judged_afresh(tmp_path: Path):
    gate, calls = FakeGate([_cand("a", "o1"), INCIDENT]), []
    run_once(gate, _judge({}, calls), state=tmp_path, model="m", workers=1)
    gate.rows = [_cand("a", "o2"), INCIDENT]
    run_once(gate, _judge({}, calls), state=tmp_path, model="m", workers=1)
    assert calls == ["a", "a"]


def test_dry_run_caches_verdicts_but_records_no_outcome(tmp_path: Path):
    gate, calls = FakeGate([_cand("a"), INCIDENT]), []
    run_once(gate, _judge({}, calls), state=tmp_path, model="m", dry_run=True, workers=1)
    run_once(gate, _judge({}, calls), state=tmp_path, model="m", workers=1)

    assert calls == ["a"]
    assert [s[0] for s in gate.sent] == ["apply-dry-run", "apply"]


def test_max_judge_spreads_a_backlog(tmp_path: Path):
    gate, calls = FakeGate([_cand(c) for c in "abcde"] + [INCIDENT]), []
    tally = run_once(gate, _judge({}, calls), state=tmp_path, model="m", max_judge=2, workers=1)
    assert len(calls) == 2 and tally["left_for_next_run"] == 3


def test_one_failed_judgement_does_not_stop_the_rest(tmp_path: Path):
    gate = FakeGate([_cand("a"), _cand("b"), INCIDENT])

    def flaky(cand, incidents):
        if cand["id"] == "a":
            raise RuntimeError("model call failed")
        return _verdict()

    tally = run_once(gate, flaky, state=tmp_path, model="m", workers=1)
    assert tally["judge_failed"] == 1
    assert [d["candidate_id"] for d in gate.sent[0][1]] == ["b"]


def test_actions_follow_policy():
    assert decide(_cand("a", fatal=True), {"verdict": "new"}, "m")["action"] == "escalate"
    assert decide(_cand("a"), {"verdict": "new"}, "m")["action"] == "publish"
    sighting = _cand("a", event_type="sighting")
    assert decide(sighting, {"verdict": "new", "closure_or_warning": True}, "m")["action"] == "publish"
    assert decide(sighting, {"verdict": "new"}, "m")["action"] == "reject"


def test_notes_say_why():
    dup = {"verdict": "duplicate", "matched_case": "OSAF-2026-0001", "reason": "Same bite."}
    assert note_for(dup, "reject", "glm-5.4", "attack") == (
        "Reviewer (glm-5.4): duplicate of OSAF-2026-0001. Same bite.")
    unsure = {"verdict": "unsure", "reason": "", "downgraded": "unparseable reply: x"}
    assert note_for(unsure, "escalate", "m", "attack") == (
        "Reviewer (m): unsure. [unparseable reply: x] Needs a person.")
    sighting = {"verdict": "new", "reason": "Drone video."}
    assert "below the bar for sightings" in note_for(sighting, "reject", "m", "sighting")


def test_read_env_key_on_dummy_data(tmp_path: Path):
    env = tmp_path / "dummy.env"
    env.write_text('# comment\nOTHER=1\nexport OLLAMA_API_KEY="dummy-value"\nOLLAMA_API_KEY_OLD=no\n')
    assert read_env_key(env, "OLLAMA_API_KEY") == "dummy-value"
    assert read_env_key(env, "MISSING") == ""
    assert read_env_key(tmp_path / "absent.env", "OLLAMA_API_KEY") == ""


def test_ssh_gate_runs_a_fixed_argv_and_fails_loudly(monkeypatch):
    import subprocess

    import pytest

    from osaf_reviewer import live

    seen = {}

    def fake_run(cmd, **kw):
        seen["cmd"], seen["kw"] = cmd, kw
        return subprocess.CompletedProcess(cmd, seen.get("rc", 0), stdout="out", stderr="denied")

    monkeypatch.setattr(live.subprocess, "run", fake_run)
    gate = live.ssh_gate("10.0.0.1", Path("/k"))
    assert gate("export", "") == "out"
    assert seen["cmd"][-2:] == ["root@10.0.0.1", "export"]
    assert "BatchMode=yes" in seen["cmd"] and "shell" not in seen["kw"]

    seen["rc"] = 64
    with pytest.raises(RuntimeError, match="exited 64: denied"):
        gate("apply", "{}")


def test_main_refuses_without_a_model_key(monkeypatch, tmp_path: Path):
    from osaf_reviewer import live

    monkeypatch.delenv("OLLAMA_API_KEY", raising=False)
    assert live.main(["--env-file", str(tmp_path / "none.env"), "--state", str(tmp_path)]) == 2


def test_main_reports_a_failed_gate(monkeypatch, tmp_path: Path):
    from osaf_reviewer import live

    def broken(host, key):
        def run(verb, stdin=""):
            raise RuntimeError("gate export exited 255")
        return run

    monkeypatch.setenv("OLLAMA_API_KEY", "dummy")
    monkeypatch.setattr(live, "ssh_gate", broken)
    assert live.main(["--state", str(tmp_path)]) == 1


def test_ssh_gate_refuses_an_option_as_host():
    import pytest

    from osaf_reviewer import live

    with pytest.raises(ValueError):
        live.ssh_gate("-oProxyCommand=x", Path("/k"))
