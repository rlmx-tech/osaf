"""Hawaii DLNR poller: the state's official shark incident list.

The Department of Land and Natural Resources keeps one table of every shark incident
reported in Hawaiian waters, a row per incident: date and time, location, activity, water
clarity and depth, victim, injury and shark. It is updated within days, and in November
2026 it held three incidents no news feed had brought into OSAF.

Each recent row becomes one item. The text is a labelled record, not prose, and is
shorter than the body floor that keeps headline stubs out. That floor exists because a
headline cannot support an incident record. An official report can, so the item is marked
`official_record` and the floor accepts it. Extraction, verification and the duplicate
checks run as they do for every other source.
"""

import hashlib
import logging
import re
from datetime import UTC, datetime, timedelta

import httpx
from bs4 import BeautifulSoup

from collector.config import settings
from collector.models import RawItem, SourcePlatform
from collector.pollers.base import BasePoller

logger = logging.getLogger(__name__)

DLNR_URL = "https://dlnr.hawaii.gov/sharks/shark-incidents/incidents-list/"
_DLNR_HOSTS = frozenset({"dlnr.hawaii.gov"})
SOURCE_NAME = "Hawaii DLNR shark incident list"

# Column order in the table, matched by header text so a reordering is caught.
_COLUMNS = (
    "date and time", "location", "activity", "water clarity",
    "water depth", "victim", "description", "shark",
)
_DATE = re.compile(r"(\d{4})/(\d{1,2})/(\d{1,2})")


def parse_incident_date(cell: str) -> datetime | None:
    """'2026/11/16, 9:00am' -> 2026-11-16 (UTC midnight). Times vary too much to trust."""
    match = _DATE.search(cell or "")
    if not match:
        return None
    year, month, day = (int(g) for g in match.groups())
    try:
        return datetime(year, month, day, tzinfo=UTC)
    except ValueError:
        return None


def _text(cell) -> str:
    return " ".join(cell.get_text(" ", strip=True).split())


def parse_rows(page_html: str) -> list[dict[str, str]]:
    """Every incident row as {column: text}. Empty when the table's shape has changed."""
    soup = BeautifulSoup(page_html, "lxml")
    table = soup.select_one("table.tablepress") or soup.find("table")
    if table is None:
        return []
    headers = tuple(_text(th).lower() for th in table.select("thead th"))
    if headers != _COLUMNS:
        logger.warning("dlnr: unexpected table columns %s, skipping this poll", headers)
        return []
    rows = []
    for tr in table.select("tbody tr"):
        cells = tr.find_all("td")
        if len(cells) == len(_COLUMNS):
            rows.append(dict(zip(_COLUMNS, (_text(c) for c in cells), strict=True)))
    return rows


def row_key(row: dict[str, str]) -> str:
    """A stable per-row anchor, so each incident gets its own dedup key under one page URL."""
    basis = f"{row['date and time']}|{row['location']}|{row['activity']}"
    return hashlib.sha256(basis.encode()).hexdigest()[:16]


def row_to_item(row: dict[str, str], incident_date: datetime) -> RawItem:
    victim = row["victim"] if row["victim"].lower() != "confidential" else "withheld by DLNR"
    title = f"Shark incident: {row['location']}, Hawaii ({row['activity']}, {incident_date:%Y-%m-%d})"
    content = (
        f"Official shark incident report from the Hawaii Department of Land and Natural "
        f"Resources (DLNR) shark incident list.\n"
        f"Date and time: {row['date and time']}\n"
        f"Location: {row['location']}, Hawaii, United States\n"
        f"Activity: {row['activity']}\n"
        f"Water clarity: {row['water clarity']}\n"
        f"Water depth: {row['water depth']}\n"
        f"Victim: {victim}\n"
        f"Injury and description: {row['description']}\n"
        f"Shark: {row['shark']}"
    )
    return RawItem(
        source_platform=SourcePlatform.WEB_SCRAPE,
        source_name=SOURCE_NAME,
        source_url=f"{DLNR_URL}#incident-{row_key(row)}",
        title=title,
        content=content,
        # DLNR gives no posting date; the incident date keeps the auto-publisher's
        # reporting-lag rule meaningful (a row is news within days of the incident).
        published_at=incident_date,
        author="Hawaii DLNR",
        extra={
            "official_record": True,
            "has_article_body": True,
            "trusted_shark_source": True,
            "report_source": "government",
        },
    )


def recent_items(rows: list[dict[str, str]], *, now: datetime, lookback: timedelta) -> list[RawItem]:
    items = []
    for row in rows:
        when = parse_incident_date(row["date and time"])
        if when is None:
            logger.warning("dlnr: unparseable date %r", row["date and time"])
            continue
        if now - lookback <= when <= now + timedelta(days=1):
            items.append(row_to_item(row, when))
    return items


class DlnrPoller(BasePoller):
    """Polls the Hawaii DLNR shark incident table for recent incidents."""

    name = "dlnr"

    def __init__(self) -> None:
        self._client = httpx.AsyncClient(
            timeout=30,
            follow_redirects=True,
            headers={"User-Agent": "Mozilla/5.0 (compatible; OSAF-Collector/0.1; +https://osaf.net)"},
        )

    async def poll(self) -> list[RawItem]:
        try:
            resp = await self._client.get(DLNR_URL)
            if (resp.url.host or "").lower() not in _DLNR_HOSTS:
                logger.warning("dlnr: redirected off-allowlist to %s, discarding", resp.url)
                return []
            resp.raise_for_status()
        except httpx.HTTPError as exc:
            logger.warning("dlnr: failed to fetch incident list: %s", exc)
            return []
        rows = parse_rows(resp.text)
        return recent_items(
            rows, now=datetime.now(UTC), lookback=timedelta(days=settings.dlnr_lookback_days)
        )

    async def close(self) -> None:
        await self._client.aclose()
