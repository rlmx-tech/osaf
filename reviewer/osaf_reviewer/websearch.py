"""Web search through the homelab SearXNG instance.

The searches mirror what a person types. The article's own headline finds syndicated
copies and, more usefully, the original report when the article is a retelling. Place plus
"shark" finds other coverage of the same beach. The victim's name finds earlier stories
about the same person.
"""

import json
import logging
import re
import time
import urllib.parse
import urllib.request
from dataclasses import asdict, dataclass
from datetime import datetime

log = logging.getLogger(__name__)

USER_AGENT = "osaf-reviewer/0.1"
TIMEOUT_S = 25
MAX_HITS = 14
MAX_QUERY_CHARS = 160
PAUSE_BETWEEN_QUERIES_S = 1.0


@dataclass(frozen=True)
class Hit:
    title: str
    url: str
    published: str | None
    snippet: str
    engine: str
    query: str


_SOCIAL_NOISE = re.compile(r"[#@]\w+|[^\w\s,.'’\"-]")


def _clean(text: str | None) -> str:
    return " ".join((text or "").split())


def _query_text(text: str | None) -> str:
    """Strip hashtags, @handles and emoji, which match nothing in news search."""
    return _clean(_SOCIAL_NOISE.sub(" ", text or ""))


def _month(value: str | None) -> str:
    try:
        return datetime.strptime(str(value)[:10], "%Y-%m-%d").strftime("%B %Y")
    except ValueError:
        return ""


def build_queries(payload: dict, title: str | None) -> list[tuple[str, str]]:
    """(query, category) pairs, most useful first, without repeats."""
    queries: list[tuple[str, str]] = []
    headline = _query_text(title)
    if len(headline.split()) >= 3:
        queries.append((headline[:MAX_QUERY_CHARS], "news"))

    place = _query_text(payload.get("location_description")) or _query_text(payload.get("state_province"))
    if place and place.lower() == headline.lower():
        place = _query_text(payload.get("state_province"))
    country = _query_text(payload.get("country"))
    if country.lower() == "unknown":
        country = ""
    if place:
        where = f"shark {place} {country}".strip()
        queries.append((where[:MAX_QUERY_CHARS], "news"))
        month = _month(payload.get("incident_date"))
        if month:
            queries.append((f"{where} {month}"[:MAX_QUERY_CHARS], "news"))

    name = _query_text(payload.get("victim_name"))
    if name:
        queries.append((f'"{name}" shark', "general"))

    return list(dict.fromkeys(queries))


def search(base_url: str, query: str, category: str) -> list[Hit]:
    params = urllib.parse.urlencode({"q": query, "format": "json", "categories": category})
    req = urllib.request.Request(f"{base_url.rstrip('/')}/search?{params}", headers={"User-Agent": USER_AGENT})
    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT_S) as resp:
            data = json.load(resp)
    except (OSError, ValueError) as exc:
        log.warning("search failed for %r (%s): %s", query, category, exc)
        return []
    return [
        Hit(
            title=_clean(r.get("title")),
            url=r.get("url", ""),
            published=r.get("publishedDate"),
            snippet=_clean(r.get("content"))[:300],
            engine=r.get("engine", ""),
            query=query,
        )
        for r in data.get("results", [])
        if r.get("url")
    ]


def gather(base_url: str, payload: dict, title: str | None) -> list[dict]:
    """Run every query and return de-duplicated hits as plain dicts, oldest dated first."""
    hits: dict[str, Hit] = {}
    for i, (query, category) in enumerate(build_queries(payload, title)):
        if i:
            time.sleep(PAUSE_BETWEEN_QUERIES_S)
        for hit in search(base_url, query, category):
            hits.setdefault(hit.url, hit)
    ordered = sorted(hits.values(), key=lambda h: (h.published is None, h.published or ""))
    return [asdict(h) for h in ordered[:MAX_HITS]]
