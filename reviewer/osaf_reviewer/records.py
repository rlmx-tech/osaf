"""Find incidents already in OSAF that a candidate might repeat.

Two kinds of match matter. A near match is close in time and place, which is what
syndicated coverage of one event looks like. A name match is the same victim in any year,
which is what a retrospective ("three years after the attack...") looks like.

Only incidents that were on record at `as_of` count. In a backtest that is the moment the
person decided, so the reviewer sees what they saw and not what was published later.
"""

import math
from dataclasses import dataclass
from datetime import date, datetime

NEAR_DAYS = 14
NEAR_KM = 150.0
EARTH_RADIUS_KM = 6371.0
DEFAULT_LIMIT = 8


@dataclass(frozen=True)
class Incident:
    id: str
    case_number: str
    incident_date: date | None
    country: str | None
    state_province: str | None
    location: str | None
    lat: float | None
    lon: float | None
    classification: str | None
    fatal: bool | None
    victim_name: str | None
    victim_age: int | None
    victim_activity: str | None
    description: str | None
    submitted_at: datetime | None


@dataclass(frozen=True)
class Match:
    incident: Incident
    reason: str
    days_apart: int | None
    km_apart: float | None


def parse_date(value: str | None) -> date | None:
    if not value:
        return None
    try:
        return date.fromisoformat(str(value)[:10])
    except ValueError:
        return None


def parse_datetime(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        return datetime.fromisoformat(str(value))
    except ValueError:
        return None


def incident_from_row(row: dict) -> Incident:
    return Incident(
        id=str(row["id"]),
        case_number=row.get("case_number") or "",
        incident_date=parse_date(row.get("incident_date")),
        country=row.get("country"),
        state_province=row.get("state_province"),
        location=row.get("location"),
        lat=row.get("lat"),
        lon=row.get("lon"),
        classification=row.get("classification"),
        fatal=row.get("fatal"),
        victim_name=row.get("victim_name"),
        victim_age=row.get("victim_age"),
        victim_activity=row.get("victim_activity"),
        description=row.get("description"),
        submitted_at=parse_datetime(row.get("submitted_at")),
    )


def km_between(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = p2 - p1, math.radians(lon2 - lon1)
    h = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * EARTH_RADIUS_KM * math.asin(math.sqrt(h))


def _norm(text: str | None) -> str:
    return (text or "").strip().lower()


def _surname(name: str | None) -> str | None:
    parts = [p for p in _norm(name).replace(",", " ").split() if len(p) > 2]
    return parts[-1] if parts else None


def candidate_date(payload: dict) -> date | None:
    return parse_date(payload.get("incident_date")) or parse_date(payload.get("source_date"))


def _match(payload: dict, inc: Incident) -> Match | None:
    cdate = candidate_date(payload)
    days = abs((cdate - inc.incident_date).days) if cdate and inc.incident_date else None
    km = None
    lat, lon = payload.get("latitude"), payload.get("longitude")
    if lat is not None and lon is not None and inc.lat is not None and inc.lon is not None:
        km = km_between(lat, lon, inc.lat, inc.lon)

    surname = _surname(payload.get("victim_name"))
    if surname and surname == _surname(inc.victim_name):
        return Match(inc, "same victim surname", days, km)

    if days is None or days > NEAR_DAYS:
        return None
    if km is not None:
        return Match(inc, f"within {NEAR_DAYS} days and {km:.0f} km", days, km) if km <= NEAR_KM else None
    if _norm(payload.get("country")) and _norm(payload.get("country")) == _norm(inc.country):
        state, inc_state = _norm(payload.get("state_province")), _norm(inc.state_province)
        if state and inc_state:
            return Match(inc, f"within {NEAR_DAYS} days, same state", days, None) if state == inc_state else None
        return Match(inc, f"within {NEAR_DAYS} days, same country", days, None)
    return None


def related_incidents(
    payload: dict,
    incidents: list[Incident],
    *,
    as_of: datetime | None,
    exclude_id: str | None = None,
    limit: int = DEFAULT_LIMIT,
) -> list[Match]:
    """Incidents on record at `as_of` that the candidate may repeat, closest first."""
    known = (
        i for i in incidents
        if i.id != exclude_id and (as_of is None or i.submitted_at is None or i.submitted_at <= as_of)
    )
    matches = [m for m in (_match(payload, i) for i in known) if m is not None]
    return sorted(
        matches,
        key=lambda m: (
            m.reason != "same victim surname",
            m.days_apart if m.days_apart is not None else 9999,
            m.km_apart if m.km_apart is not None else 9999.0,
        ),
    )[:limit]
