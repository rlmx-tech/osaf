"""Ask a model for a verdict on one candidate, and refuse verdicts the evidence can't back.

The model sees the article, the extracted fields, the OSAF incidents that might match and
the web search results. It must pick one verdict from a fixed list and cite the evidence.
The server side then checks the citations: a duplicate must name a case number that was
actually offered, and a retrospective must name a web result or an incident that was
actually offered. Anything that fails those checks becomes `unsure`, which goes to a person.
"""

import json
import logging
import re
import time
import urllib.request
from dataclasses import dataclass

log = logging.getLogger(__name__)

NEW = "new"
DUPLICATE = "duplicate"
RETROSPECTIVE = "retrospective"
NOT_AN_ENCOUNTER = "not_an_encounter"
UNSURE = "unsure"
VERDICTS = frozenset({NEW, DUPLICATE, RETROSPECTIVE, NOT_AN_ENCOUNTER, UNSURE})

MAX_BODY_CHARS = 5000
REQUEST_TIMEOUT_S = 600
RETRIES = 1
# A blank or non-JSON reply is a model hiccup, not a judgement; one more ask clears most.
BLANK_REPLY_RETRIES = 1
# The model sometimes writes "OSAFF-2026-6644"; the number is what matters.
_CASE = re.compile(r"^OSA+F+-(\d{4})-(\d+)$", re.IGNORECASE)

SYSTEM_PROMPT = """You review news items for OSAF, a public database of shark encounters with people.
Your job is the check an editor does before an item is published. Decide which ONE of these
is true:

  new              - The item reports a specific, recent shark encounter at an identifiable place,
                     and none of the OSAF incidents listed is the same event. Encounters include
                     bites and attacks on people, boards, boats or kayaks, and sightings: drone
                     footage of sharks off a beach, a diver, surfer or swimmer seeing a shark, a
                     fisherman hooking one, a beach closure after a sighting, or a documented
                     sighting of a rare species. First-hand social media posts count.
  duplicate        - The event is one of the OSAF incidents listed: same place, same time, same
                     victim or circumstances. Coverage of one event by many outlets, and follow-up
                     stories about the same event, are duplicates.
  retrospective    - The article is about an encounter that happened well before the article
                     (anniversaries, memorials, court cases, inquests, "years after"), and the web
                     results or OSAF incidents show the original event.
  not_an_encounter - No specific shark encounter is reported: policy, research, culling, tagging,
                     nets, sports teams, films, products, a dead shark washed up, general shark
                     facts, "shark" used as a metaphor, commercial or staged shark-dive content
                     (shark-feeding tours, influencer dives such as Ocean Ramsey's), or footage
                     with no identifiable place or date.
  unsure           - The evidence provided does not settle it.

Rules:
- ONLY use the article, the extracted fields, the OSAF incidents and the web results provided.
  Do not use your own knowledge of past shark incidents.
- The extracted fields were written by another model and may be wrong. Check them against the
  article text.
- For duplicate, set matched_case to a case number from the OSAF list. For retrospective, cite
  the web result number or case number that shows the original event.
- Set closure_or_warning to true only if the article says a beach or stretch of water was
  closed, swimmers were ordered out, or an authority (lifeguards, police, council, parks or
  wildlife officials) issued a warning, because of this encounter. Otherwise false.
- If the evidence is thin or conflicting, answer unsure. A wrong "new" puts a false incident
  on a public record; a wrong "unsure" only costs a person a minute.

Reply with JSON only:
{"verdict": "...", "matched_case": "OSAF-YYYY-NNNN or null",
 "cited_web_results": [numbers], "event_date": "YYYY-MM-DD or null",
 "closure_or_warning": true or false,
 "reason": "one or two sentences naming the evidence"}"""


@dataclass(frozen=True)
class Verdict:
    verdict: str
    matched_case: str | None
    cited_web_results: tuple[int, ...]
    event_date: str | None
    reason: str
    downgraded: str | None = None
    raw: str = ""
    closure_or_warning: bool = False


def _article_block(candidate: dict) -> str:
    src = candidate["source"]
    body = (src.get("body") or "")[:MAX_BODY_CHARS]
    return (
        f"Headline: {src.get('title')}\nPublisher: {src.get('name')}\n"
        f"Published: {src.get('published_at')}\nURL: {src.get('url')}\n\n{body}"
    )


_FIELDS = (
    "incident_date", "country", "state_province", "location_description", "classification",
    "fatal", "victim_name", "victim_age", "victim_activity", "victim_injury_severity", "description",
)


def _fields_block(payload: dict) -> str:
    return "\n".join(f"{k}: {payload.get(k)}" for k in _FIELDS)


def _incidents_block(matches: list[dict]) -> str:
    if not matches:
        return "(none near this time and place, and no victim name match)"
    lines = []
    for m in matches:
        i = m["incident"]
        lines.append(
            f"- {i['case_number']} | {i['incident_date']} | {i.get('location')}, {i.get('state_province')}, "
            f"{i.get('country')} | {i.get('classification')} | fatal={i.get('fatal')} | "
            f"victim={i.get('victim_name')} age={i.get('victim_age')} | why listed: {m['reason']}\n"
            f"  {(i.get('description') or '')[:300]}"
        )
    return "\n".join(lines)


def _web_block(hits: list[dict]) -> str:
    if not hits:
        return "(no web results)"
    return "\n".join(
        f"[{n}] {h.get('published') or 'undated'} | {h['title']}\n    {h['url']}\n    {h.get('snippet', '')}"
        for n, h in enumerate(hits, 1)
    )


def build_prompt(candidate: dict, matches: list[dict], hits: list[dict]) -> str:
    return (
        f"## Article\n{_article_block(candidate)}\n\n"
        f"## Extracted fields\n{_fields_block(candidate['observation']['payload'])}\n\n"
        f"## OSAF incidents that might be the same event\n{_incidents_block(matches)}\n\n"
        f"## Web search results (oldest first)\n{_web_block(hits)}"
    )


def _as_ints(value) -> tuple[int, ...]:
    if not isinstance(value, list):
        return ()
    return tuple(v for v in value if isinstance(v, int) and not isinstance(v, bool))


def _case_number(value) -> str | None:
    """A cited case number in canonical form, or None for no case."""
    if not isinstance(value, str) or value.strip().lower() in ("", "null", "none"):
        return None
    match = _CASE.match(value.strip())
    return f"OSAF-{match.group(1)}-{match.group(2)}" if match else value.strip()


def validate(raw: str, offered_cases: set[str], hit_count: int) -> Verdict:
    """Parse the model's reply and downgrade anything the evidence doesn't support."""
    try:
        data = json.loads(raw)
        if not isinstance(data, dict):
            raise TypeError("reply is not an object")
    except (ValueError, TypeError) as exc:
        return Verdict(UNSURE, None, (), None, "", downgraded=f"unparseable reply: {exc}", raw=raw)

    verdict = str(data.get("verdict", "")).strip().lower()
    case = data.get("matched_case")
    case = _case_number(case)
    cited = tuple(n for n in _as_ints(data.get("cited_web_results")) if 1 <= n <= hit_count)
    event_date = data.get("event_date") if isinstance(data.get("event_date"), str) else None
    reason = str(data.get("reason", ""))[:600]
    closure = data.get("closure_or_warning") is True

    def out(v: str, downgraded: str | None = None) -> Verdict:
        return Verdict(v, case, cited, event_date, reason, downgraded, raw, closure)

    if verdict not in VERDICTS:
        return out(UNSURE, f"unknown verdict {verdict!r}")
    if case is not None and case not in offered_cases:
        return out(UNSURE, f"cited case {case} was not offered")
    if verdict == DUPLICATE and case is None:
        return out(UNSURE, "duplicate without a matched case")
    if verdict == RETROSPECTIVE and not cited and case is None:
        return out(UNSURE, "retrospective without cited evidence")
    return out(verdict)


@dataclass(frozen=True)
class ModelClient:
    base_url: str
    api_key: str
    model: str

    def chat(self, system: str, user: str) -> str:
        body = json.dumps({
            "model": self.model,
            "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
            "format": "json",
            "stream": False,
            "options": {"temperature": 0.2},
        }).encode()
        req = urllib.request.Request(
            f"{self.base_url.rstrip('/')}/api/chat",
            data=body,
            headers={"Content-Type": "application/json", "Authorization": f"Bearer {self.api_key}"},
        )
        last: Exception | None = None
        for attempt in range(RETRIES + 1):
            try:
                with urllib.request.urlopen(req, timeout=REQUEST_TIMEOUT_S) as resp:
                    return json.load(resp)["message"]["content"]
            except (OSError, ValueError, KeyError) as exc:
                last = exc
                log.warning("model call failed (attempt %d): %s", attempt + 1, exc)
                time.sleep(5 * (attempt + 1))
        raise RuntimeError(f"model call failed: {last}")


def judge(client: ModelClient, candidate: dict, matches: list[dict], hits: list[dict]) -> Verdict:
    prompt = build_prompt(candidate, matches, hits)
    offered = {m["incident"]["case_number"] for m in matches}
    for attempt in range(BLANK_REPLY_RETRIES + 1):
        verdict = validate(client.chat(SYSTEM_PROMPT, prompt), offered, len(hits))
        if not (verdict.downgraded or "").startswith("unparseable"):
            return verdict
        log.warning("unparseable reply (attempt %d), asking again", attempt + 1)
    return verdict
