import json
from datetime import UTC, datetime

from osaf_reviewer import records, websearch
from osaf_reviewer.backtest import score
from osaf_reviewer.judge import (
    DUPLICATE,
    NEW,
    NOT_AN_ENCOUNTER,
    RETROSPECTIVE,
    UNSURE,
    validate,
)
from osaf_reviewer.policy import ESCALATE, PUBLISH, REJECT, action_for


def _inc(**kw) -> records.Incident:
    base = {
        "id": "i1", "case_number": "OSAF-2026-0001", "incident_date": "2026-10-20", "country": "South Africa",
        "state_province": None, "location": "Plettenberg Bay", "lat": -34.05, "lon": 23.37, "classification": "unprovoked",
        "fatal": True, "victim_name": None, "victim_age": None, "victim_activity": None, "description": "",
        "submitted_at": "2026-10-21T00:00:00+00:00",
    }
    return records.incident_from_row({**base, **kw})


def _payload(**kw) -> dict:
    base = {"incident_date": "2026-10-22", "country": "South Africa", "latitude": -34.1, "longitude": 23.4,
                "victim_name": None, "location_description": "Plettenberg Bay"}
    return {**base, **kw}


# --- records -------------------------------------------------------------------------

def test_near_match_in_time_and_place():
    [m] = records.related_incidents(_payload(), [_inc()], as_of=None)
    assert m.days_apart == 2 and m.km_apart < 10


def test_far_away_is_not_a_match():
    assert records.related_incidents(_payload(latitude=-26.0, longitude=32.9), [_inc()], as_of=None) == []


def test_same_country_counts_when_coordinates_missing():
    [m] = records.related_incidents(_payload(latitude=None, longitude=None), [_inc()], as_of=None)
    assert "same country" in m.reason


def test_victim_surname_matches_across_years():
    old = _inc(incident_date="2023-01-05", victim_name="Simon Nellist")
    [m] = records.related_incidents(_payload(victim_name="Mr Nellist"), [old], as_of=None)
    assert m.reason == "same victim surname"


def test_incidents_added_after_as_of_are_hidden():
    later = _inc(submitted_at="2026-11-01T00:00:00+00:00")
    as_of = datetime(2026, 10, 25, tzinfo=UTC)
    assert records.related_incidents(_payload(), [later], as_of=as_of) == []


def test_own_published_incident_is_excluded():
    assert records.related_incidents(_payload(), [_inc()], as_of=None, exclude_id="i1") == []


# --- websearch -----------------------------------------------------------------------

def test_queries_skip_unknown_country_and_dedupe():
    qs = websearch.build_queries({"location_description": "Bondi", "country": "Unknown"}, "Shark at Bondi today")
    assert ("shark Bondi", "news") in qs and len(qs) == len(set(qs))


def test_queries_include_victim_name():
    qs = websearch.build_queries({"victim_name": "Jo Smith"}, None)
    assert qs == [('"Jo Smith" shark', "general")]


# --- judge validation ----------------------------------------------------------------

def _raw(**kw) -> str:
    return json.dumps({"verdict": NEW, "matched_case": None, "cited_web_results": [], "event_date": None,
                       "reason": "r", **kw})


def test_valid_new_passes():
    assert validate(_raw(), set(), 0).verdict == NEW


def test_unparseable_reply_is_unsure():
    v = validate("not json", set(), 0)
    assert v.verdict == UNSURE and v.downgraded


def test_unknown_verdict_is_unsure():
    assert validate(_raw(verdict="publish"), set(), 0).verdict == UNSURE


def test_duplicate_must_cite_an_offered_case():
    assert validate(_raw(verdict=DUPLICATE, matched_case="OSAF-2026-9999"), {"OSAF-2026-0001"}, 0).verdict == UNSURE
    assert validate(_raw(verdict=DUPLICATE), {"OSAF-2026-0001"}, 0).verdict == UNSURE
    assert validate(_raw(verdict=DUPLICATE, matched_case="OSAF-2026-0001"), {"OSAF-2026-0001"}, 0).verdict == DUPLICATE


def test_retrospective_needs_evidence_in_range():
    assert validate(_raw(verdict=RETROSPECTIVE, cited_web_results=[7]), set(), 3).verdict == UNSURE
    assert validate(_raw(verdict=RETROSPECTIVE, cited_web_results=[2]), set(), 3).verdict == RETROSPECTIVE


def test_null_string_case_is_treated_as_none():
    assert validate(_raw(matched_case="null"), set(), 0).verdict == NEW


# --- policy and scoring --------------------------------------------------------------

def test_policy():
    assert action_for(NEW, {"fatal": False}) == PUBLISH
    assert action_for(NEW, {"fatal": True}) == ESCALATE
    assert action_for(NOT_AN_ENCOUNTER, {}) == REJECT
    assert action_for(UNSURE, {}) == ESCALATE


def test_fatal_duplicates_and_retrospectives_are_rejected_unattended():
    assert action_for(DUPLICATE, {"fatal": True}) == REJECT
    assert action_for(RETROSPECTIVE, {"fatal": True}) == REJECT


def test_a_sighting_publishes_only_with_a_closure_or_warning():
    assert action_for(NEW, {}, event_type="sighting", closure_or_warning=True) == PUBLISH
    assert action_for(NEW, {}, event_type="sighting", closure_or_warning=False) == REJECT
    assert action_for(UNSURE, {}, event_type="sighting", closure_or_warning=True) == ESCALATE
    assert action_for(DUPLICATE, {}, event_type="sighting", closure_or_warning=True) == REJECT


def test_closure_flag_must_be_exactly_true():
    assert validate(_raw(closure_or_warning=True), set(), 0).closure_or_warning is True
    assert validate(_raw(closure_or_warning="yes"), set(), 0).closure_or_warning is False
    assert validate(_raw(), set(), 0).closure_or_warning is False


def test_case_number_typo_is_normalised():
    v = validate(_raw(verdict=DUPLICATE, matched_case="OSAFF-2026-0001"), {"OSAF-2026-0001"}, 0)
    assert v.verdict == DUPLICATE and v.matched_case == "OSAF-2026-0001"
    assert validate(_raw(verdict=DUPLICATE, matched_case="osaf-2026-0001"), {"OSAF-2026-0001"}, 0).verdict == DUPLICATE


def _cand(cid: str, status: str, fatal: bool = False) -> dict:
    return {"id": cid, "status": status, "review_notes": None,
            "source": {"title": cid, "url": "u"}, "observation": {"payload": {"fatal": fatal}}}


def _v(verdict: str) -> dict:
    return {"verdict": verdict, "downgraded": None, "reason": ""}


def test_score_counts_the_costly_disagreement():
    cands = [_cand("a", "rejected"), _cand("b", "published"), _cand("c", "rejected"), _cand("d", "rejected", True)]
    s = score(cands, {"a": _v(NEW), "b": _v(NEW), "c": _v(NOT_AN_ENCOUNTER), "d": _v(NEW)})
    assert [r["cand"]["id"] for r in s["false_publish"]] == ["a"]
    assert s["decided"] == 3 and s["agree"] == 2
    assert s["confusion"][(REJECT, ESCALATE)] == 1


def test_queries_strip_social_noise_and_add_month():
    qs = websearch.build_queries(
        {"location_description": "North Shore, Oahu", "country": "United States", "incident_date": "2026-06-30"},
        "How beautiful are Tiger Sharks? #beautiful #shark",
    )
    assert all("#" not in q for q, _ in qs)
    assert ("shark North Shore, Oahu United States June 2026", "news") in qs
    assert all(cat == "news" for _, cat in qs)


def test_country_fallback_respects_state():
    inc = _inc(country="United States", state_province="Florida", lat=None, lon=None)
    p = _payload(country="United States", state_province="Hawaii", latitude=None, longitude=None)
    assert records.related_incidents(p, [inc], as_of=None) == []


# --- backtest files end to end -------------------------------------------------------

def test_score_command_writes_a_report(tmp_path, capsys):
    from osaf_reviewer.backtest import main

    rows = [
        {"kind": "incident", "id": "i1", "case_number": "OSAF-2026-0001", "incident_date": "2026-10-20"},
        {**_cand("a", "rejected"), "kind": "candidate"},
        {**_cand("b", "published"), "kind": "candidate"},
    ]
    data = tmp_path / "backtest.jsonl"
    data.write_text("\n".join(json.dumps(r) for r in rows))
    (tmp_path / "verdicts-m.jsonl").write_text(
        "\n".join(json.dumps({"id": i, **_v(v)}) for i, v in (("a", NEW), ("b", NEW)))
    )
    assert main(["score", "--data", str(data), "--model", "m"]) == 0
    report = (tmp_path / "report-m.md").read_text()
    assert "Would have published what you rejected: 1**" in report
    assert report in capsys.readouterr().out


def test_judge_command_needs_an_api_key(tmp_path, monkeypatch):
    from osaf_reviewer.backtest import main

    monkeypatch.delenv("OLLAMA_API_KEY", raising=False)
    data = tmp_path / "backtest.jsonl"
    data.write_text("")
    assert main(["judge", "--data", str(data)]) == 2


# --- network calls, stubbed ----------------------------------------------------------

class _Resp:
    def __init__(self, body: dict):
        self._raw = json.dumps(body).encode()

    def read(self, *_):
        return self._raw

    def __enter__(self):
        return self

    def __exit__(self, *_):
        return False


def test_gather_dedupes_and_orders_oldest_first(monkeypatch):
    results = {"results": [
        {"url": "u2", "title": "later", "publishedDate": "2026-11-02T00:00:00"},
        {"url": "u1", "title": "earlier", "publishedDate": "2023-01-05T00:00:00"},
        {"url": "u3", "title": "undated"},
        {"title": "no url"},
    ]}
    monkeypatch.setattr(websearch.urllib.request, "urlopen", lambda *a, **k: _Resp(results))
    monkeypatch.setattr(websearch.time, "sleep", lambda _: None)
    hits = websearch.gather("http://s", {"location_description": "Bondi"}, "Shark seen at Bondi")
    assert [h["url"] for h in hits] == ["u1", "u2", "u3"]


def test_search_failure_returns_nothing(monkeypatch):
    def boom(*_a, **_k):
        raise OSError("down")
    monkeypatch.setattr(websearch.urllib.request, "urlopen", boom)
    assert websearch.search("http://s", "q", "news") == []


def test_judge_end_to_end_with_stubbed_model(monkeypatch):
    from osaf_reviewer import judge as judge_mod

    reply = {"message": {"content": _raw(verdict=DUPLICATE, matched_case="OSAF-2026-0001")}}
    seen = {}

    def fake_urlopen(req, timeout):
        seen["body"] = json.loads(req.data)
        seen["auth"] = req.headers["Authorization"]
        return _Resp(reply)

    monkeypatch.setattr(judge_mod.urllib.request, "urlopen", fake_urlopen)
    client = judge_mod.ModelClient("https://ollama.example", "k", "m")
    cand = {"source": {"title": "t", "body": "b"}, "observation": {"payload": _payload()}}
    match = {"incident": {"case_number": "OSAF-2026-0001", "incident_date": "2026-10-20"}, "reason": "near"}
    v = judge_mod.judge(client, cand, [match], [{"title": "h", "url": "u"}])
    assert v.verdict == DUPLICATE
    assert seen["auth"] == "Bearer k" and seen["body"]["format"] == "json"
    assert "OSAF-2026-0001" in seen["body"]["messages"][1]["content"]


class _Seq:
    def __init__(self, replies):
        self.replies, self.calls = list(replies), 0

    def chat(self, *_):
        self.calls += 1
        return self.replies.pop(0)


def test_blank_reply_is_asked_again():
    from osaf_reviewer import judge as judge_mod

    client = _Seq(["", _raw()])
    cand = {"source": {"title": "t"}, "observation": {"payload": _payload()}}
    assert judge_mod.judge(client, cand, [], []).verdict == NEW
    assert client.calls == 2


def test_blank_twice_goes_to_a_person():
    from osaf_reviewer import judge as judge_mod

    client = _Seq(["", "  "])
    cand = {"source": {"title": "t"}, "observation": {"payload": _payload()}}
    v = judge_mod.judge(client, cand, [], [])
    assert v.verdict == UNSURE and client.calls == 2


def test_a_real_answer_is_not_asked_again():
    from osaf_reviewer import judge as judge_mod

    client = _Seq([_raw(verdict=UNSURE)])
    cand = {"source": {"title": "t"}, "observation": {"payload": _payload()}}
    judge_mod.judge(client, cand, [], [])
    assert client.calls == 1


def test_score_applies_the_sighting_rule():
    sighting = {**_cand("s", "rejected"), "observation": {"payload": {}, "event_type": "sighting"}}
    s = score([sighting], {"s": {**_v(NEW), "closure_or_warning": False}})
    assert s["agree"] == 1


def test_model_call_gives_up_after_retries(monkeypatch):
    from osaf_reviewer import judge as judge_mod

    def boom(*_a, **_k):
        raise OSError("timeout")
    monkeypatch.setattr(judge_mod.urllib.request, "urlopen", boom)
    monkeypatch.setattr(judge_mod.time, "sleep", lambda _: None)
    import pytest
    with pytest.raises(RuntimeError):
        judge_mod.ModelClient("https://x", "k", "m").chat("s", "u")
