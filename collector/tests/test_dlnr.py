"""Hawaii DLNR poller: parse the official table, keep recent rows, pass the body gate.

The fixture is the live table's header and first three rows as of 2026-12-09, plus one
row with an unreadable date.
"""

from datetime import UTC, datetime, timedelta
from pathlib import Path

from collector.models import RawItem, SourcePlatform
from collector.pipeline import has_promotable_body
from collector.pollers.dlnr import (
    DLNR_URL,
    parse_incident_date,
    parse_rows,
    recent_items,
    row_key,
)

PAGE = (Path(__file__).parent / "fixtures" / "dlnr_incidents.html").read_text()
NOW = datetime(2026, 12, 9, tzinfo=UTC)


def test_parses_every_row_with_named_columns():
    rows = parse_rows(PAGE)
    assert len(rows) == 4
    assert rows[0]["location"] == "Molokai, 1 mile off shore of Pālāʻau"
    assert rows[0]["activity"] == "Snorkeling"
    assert rows[0]["description"].startswith("Major laceration")


def test_changed_table_shape_yields_nothing():
    assert parse_rows(PAGE.replace("Water Clarity", "Visibility")) == []
    assert parse_rows("<html><body>maintenance</body></html>") == []


def test_date_parsing():
    assert parse_incident_date("2026/11/16, 9:00am") == datetime(2026, 11, 16, tzinfo=UTC)
    assert parse_incident_date("2024/06/23, before 12:20 pm") == datetime(2024, 6, 23, tzinfo=UTC)
    assert parse_incident_date("Unknown date") is None
    assert parse_incident_date("2026/02/30") is None


def test_lookback_keeps_recent_rows_and_skips_bad_dates():
    rows = parse_rows(PAGE)
    assert len(recent_items(rows, now=NOW, lookback=timedelta(days=120))) == 3
    assert len(recent_items(rows, now=NOW, lookback=timedelta(days=30))) == 2


def test_item_shape():
    [item] = recent_items(parse_rows(PAGE)[:1], now=NOW, lookback=timedelta(days=120))
    assert item.source_url == f"{DLNR_URL}#incident-{row_key(parse_rows(PAGE)[0])}"
    assert item.published_at == datetime(2026, 11, 16, tzinfo=UTC)
    assert "Hawaii, United States" in item.content
    assert item.extra["official_record"] is True
    assert item.extra["has_article_body"] is True


def test_confidential_victim_is_not_passed_as_a_name():
    row = parse_rows(PAGE)[1]
    assert row["victim"] == "Confidential"
    [item] = recent_items([row], now=NOW, lookback=timedelta(days=120))
    assert "Victim: withheld by DLNR" in item.content


def test_rows_get_distinct_stable_keys():
    rows = parse_rows(PAGE)
    keys = [row_key(r) for r in rows]
    assert len(set(keys)) == len(keys)
    assert keys == [row_key(r) for r in parse_rows(PAGE)]


def test_short_official_record_passes_the_body_gate():
    row = {**parse_rows(PAGE)[1], "description": "Bite.", "shark": "Unknown."}
    [item] = recent_items([row], now=NOW, lookback=timedelta(days=120))
    unflagged = item.model_copy(update={"extra": {}})
    assert not has_promotable_body(unflagged), "precondition: too short without the flag"
    assert has_promotable_body(item)


def test_official_flag_must_be_exactly_true():
    item = RawItem(
        source_platform=SourcePlatform.WEB_SCRAPE, source_name="x", source_url="https://e.com",
        title="t", content="short text", extra={"official_record": "true"},
    )
    assert not has_promotable_body(item)


def test_empty_official_record_is_refused():
    item = RawItem(
        source_platform=SourcePlatform.WEB_SCRAPE, source_name="x", source_url="https://e.com",
        title="t", content="   ", extra={"official_record": True},
    )
    assert not has_promotable_body(item)
