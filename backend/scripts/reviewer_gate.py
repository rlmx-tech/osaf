"""The VPS end of the model reviewer: hand it the queue, carry out its decisions.

The reviewer runs on the homelab, where the web search it checks stories against
lives. It reaches this script over SSH with a key that can run nothing else (see
deploy/reviewer-gate.sh), so the whole interface is two verbs:

    python -m scripts.reviewer_gate export
        One JSON object per line: every candidate awaiting review with its newest
        observation and article, then every incident on record since 2015 that has
        not been rejected, for the duplicate and retrospective checks.

    python -m scripts.reviewer_gate apply [--dry-run] [--publish-limit N]
        Reads decisions, one JSON object per line:
            {"candidate_id": ..., "observation_id": ..., "action": ..., "note": ...}
        and prints one outcome per decision.

What apply does with each action:

  reject    Rejected through review_candidate, as the osaf-reviewer account. Russ
            agreed (2026-12-09) that duplicates, retrospectives and non-encounters,
            fatal ones included, need no person.
  escalate  Left in needs_review with the reviewer's note on it, for a person.
  publish   Published only if the candidate also passes the auto-publisher's rule
            right now: confidence, verifier, article body, dates, and nothing near
            it on record. A candidate the rule holds is escalated with the reason.

A decision is refused as stale when the candidate has a newer observation than
the one judged, and as already reviewed when a person got there first.

Publishing needs both service accounts active. Deactivate auto-publisher and the
reviewer keeps rejecting but publishes nothing; deactivate osaf-reviewer and apply
does nothing at all.
"""

import argparse
import asyncio
import json
import sys
import uuid
from collections.abc import Iterable
from dataclasses import asdict, dataclass
from datetime import date

from fastapi import HTTPException
from sqlalchemy import select, text, update
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.database import async_session
from app.models import User
from app.models.ingestion import ExtractedObservation, IncidentCandidate
from app.services.ingestion_service import (
    ALREADY_REVIEWED_DETAIL,
    STALE_OBSERVATION_DETAIL,
    IngestionService,
)
from scripts.auto_publish_candidates import (
    NEAR_EARLIER_CANDIDATE,
    SAME_ARTICLE,
    Report,
    judge_queue,
)
from scripts.create_auto_publisher import AUTO_PUBLISHER_USERNAME, REVIEWER_USERNAME

ACTIONS = frozenset({"publish", "reject", "escalate"})
MAX_NOTE_CHARS = 1000
# The same cap the hourly auto-publisher ran with: a reviewer that turns out to be
# wrong can only put so much on the public record before someone reads the log.
DEFAULT_PUBLISH_LIMIT = 3
INCIDENTS_SINCE = date(2015, 1, 1)

# Outcomes. The reviewer stops resending a decision once it gets a final one.
PUBLISHED = "published"
REJECTED = "rejected"
ESCALATED = "escalated"
HELD = "held"
ALREADY_REVIEWED = "already_reviewed"
STALE = "stale"
DEFERRED = "deferred"
FAILED = "failed"
INVALID = "invalid"
# Internal: review_candidate refused the data (422). Reported to the reviewer as held.
UNPUBLISHABLE = "unpublishable"


class ReviewerMissing(RuntimeError):
    """There is no active osaf-reviewer account to act as."""


@dataclass(frozen=True)
class ReviewDecision:
    candidate_id: uuid.UUID
    observation_id: uuid.UUID
    action: str
    note: str


@dataclass(frozen=True)
class Outcome:
    candidate_id: str
    observation_id: str
    outcome: str
    detail: str = ""
    case_number: str | None = None


def parse_decision(line: str) -> ReviewDecision:
    """One decision from one line of input. Raises ValueError on anything malformed."""
    data = json.loads(line)
    if not isinstance(data, dict):
        raise TypeError("decision is not an object")
    action = data.get("action")
    if action not in ACTIONS:
        raise ValueError(f"unknown action {action!r}")
    note = data.get("note")
    if not isinstance(note, str) or not note.strip():
        raise ValueError("a decision needs a note saying why")
    return ReviewDecision(
        candidate_id=uuid.UUID(str(data.get("candidate_id"))),
        observation_id=uuid.UUID(str(data.get("observation_id"))),
        action=action,
        note=note.strip()[:MAX_NOTE_CHARS],
    )


# --- export -----------------------------------------------------------------

_INCIDENTS_SQL = text("""
select json_build_object(
  'kind', 'incident',
  'id', i.id, 'case_number', i.case_number, 'incident_date', i.incident_date,
  'country', i.country, 'state_province', i.state_province,
  'location', i.location_description, 'body_of_water', i.body_of_water,
  'lat', ST_Y(i.coordinates::geometry), 'lon', ST_X(i.coordinates::geometry),
  'classification', i.classification, 'fatal', i.fatal,
  'victim_activity', i.victim_activity, 'victim_age', i.victim_age,
  'victim_sex', i.victim_sex, 'victim_name', i.victim_name,
  'description', left(i.description, 600), 'submitted_at', i.submitted_at)
from incidents i
where i.incident_date >= :since and i.verification_status != 'rejected'
order by i.incident_date
""")


def _iso(value) -> str | None:
    return value.isoformat() if value is not None else None


def _newest(candidate: IncidentCandidate) -> ExtractedObservation | None:
    if not candidate.observations:
        return None
    return max(candidate.observations, key=lambda item: item.created_at)


def _candidate_row(candidate: IncidentCandidate, observation: ExtractedObservation) -> dict:
    source = observation.source_document
    return {
        "kind": "candidate",
        "id": str(candidate.id),
        "status": candidate.status,
        "created_at": _iso(candidate.created_at),
        "observation": {
            "id": str(observation.id),
            "payload": observation.payload,
            "event_type": observation.event_type,
            "confidence": observation.confidence,
            "verification_confidence": observation.verification_confidence,
            "verification": observation.verification,
            "model_name": observation.model_name,
        },
        "source": {
            "url": source.source_url,
            "name": source.source_name,
            "platform": source.source_platform,
            "title": source.title,
            "body": source.body_excerpt,
            "published_at": _iso(source.published_at),
            "captured_at": _iso(source.captured_at),
        },
    }


async def export_rows(db: AsyncSession) -> list[dict]:
    candidates = (
        await db.execute(
            select(IncidentCandidate)
            .where(IncidentCandidate.status == "needs_review")
            .options(
                selectinload(IncidentCandidate.observations).selectinload(
                    ExtractedObservation.source_document
                )
            )
            .order_by(IncidentCandidate.created_at)
        )
    ).scalars().all()
    rows = []
    for candidate in candidates:
        observation = _newest(candidate)
        if observation is not None:
            rows.append(_candidate_row(candidate, observation))
    incidents = (await db.execute(_INCIDENTS_SQL, {"since": INCIDENTS_SINCE})).scalars().all()
    return rows + list(incidents)


# --- apply ------------------------------------------------------------------


async def _active_admin(db: AsyncSession, username: str) -> User | None:
    user = (
        await db.execute(select(User).where(User.username == username))
    ).scalar_one_or_none()
    if user is None or not user.is_active or user.role != "admin":
        return None
    return user


async def _reviewer(db: AsyncSession) -> User:
    user = await _active_admin(db, REVIEWER_USERNAME)
    if user is None:
        raise ReviewerMissing(
            f"no active admin account named {REVIEWER_USERNAME!r}; "
            "run `python -m scripts.create_auto_publisher` to create it"
        )
    return user


_CONFLICTS = {ALREADY_REVIEWED_DETAIL: ALREADY_REVIEWED, STALE_OBSERVATION_DETAIL: STALE}
# Holds that depend on what else is in the queue right now. They clear on their
# own (the other candidate is published or rejected), so they are retried, not
# handed to a person.
_PASSING_HOLDS = frozenset({SAME_ARTICLE, NEAR_EARLIER_CANDIDATE})


def _ids(decision: ReviewDecision) -> tuple[str, str]:
    return (str(decision.candidate_id), str(decision.observation_id))


async def _current(db: AsyncSession, decision: ReviewDecision) -> Outcome | None:
    """Refuse a decision the queue has moved past; None when it still applies.

    An early, unlocked look so a batch skips what is plainly done. review_candidate
    repeats both checks under the row lock, and that is the check that counts.
    """
    candidate = (
        await db.execute(
            select(IncidentCandidate)
            .where(IncidentCandidate.id == decision.candidate_id)
            .options(selectinload(IncidentCandidate.observations))
            .execution_options(populate_existing=True)
        )
    ).scalar_one_or_none()
    if candidate is None:
        return Outcome(*_ids(decision), INVALID, "no such candidate")
    if candidate.status != "needs_review":
        return Outcome(*_ids(decision), ALREADY_REVIEWED, candidate.status)
    newest = _newest(candidate)
    if newest is None or newest.id != decision.observation_id:
        return Outcome(*_ids(decision), STALE, STALE_OBSERVATION_DETAIL)
    return None


async def _note_for_person(db: AsyncSession, candidate_id: uuid.UUID, note: str) -> bool:
    """Leave the reviewer's reasoning on a candidate that stays in the queue.

    Only while it still awaits review, so a person's own note is never replaced.
    """
    result = await db.execute(
        update(IncidentCandidate)
        .where(IncidentCandidate.id == candidate_id, IncidentCandidate.status == "needs_review")
        .values(review_notes=note)
    )
    await db.commit()
    return result.rowcount == 1


async def _hold(db, decision, reason: str, *, dry_run: bool) -> Outcome:
    note = f"{decision.note} Held for a person: {reason}."
    if not dry_run and not await _note_for_person(db, decision.candidate_id, note):
        return Outcome(*_ids(decision), ALREADY_REVIEWED, "reviewed while the gate ran")
    return Outcome(*_ids(decision), HELD, reason)


async def _review(db: AsyncSession, decision: ReviewDecision, action: str, note: str) -> Outcome:
    """One review_candidate call. Every failure becomes an outcome, never an abort."""
    try:
        reviewer = await _reviewer(db)
        result = await IngestionService(db).review_candidate(
            decision.candidate_id, action, reviewer, note,
            expected_observation_id=decision.observation_id,
        )
    except ReviewerMissing:
        raise
    except HTTPException as exc:
        await db.rollback()
        if exc.status_code == 409 and exc.detail in _CONFLICTS:
            return Outcome(*_ids(decision), _CONFLICTS[exc.detail], str(exc.detail))
        if exc.status_code == 422:
            return Outcome(*_ids(decision), UNPUBLISHABLE, json.dumps(exc.detail, default=str)[:300])
        return Outcome(*_ids(decision), FAILED, str(exc.detail)[:300])
    except Exception as exc:  # noqa: BLE001 - one bad candidate must not stop the batch
        await db.rollback()
        return Outcome(*_ids(decision), FAILED, f"{type(exc).__name__}: {exc}"[:300])
    done = PUBLISHED if action == "publish" else REJECTED
    return Outcome(*_ids(decision), done, case_number=result.get("case_number"))


async def _first_pass(db, decision: ReviewDecision, *, dry_run: bool) -> Outcome | None:
    """Reject or escalate one decision. None means it is a publish, for later."""
    refused = await _current(db, decision)
    if refused is not None:
        return refused
    if decision.action == "reject":
        if dry_run:
            return Outcome(*_ids(decision), REJECTED, "dry run")
        return await _review(db, decision, "reject", decision.note)
    if decision.action == "escalate":
        if not dry_run and not await _note_for_person(db, decision.candidate_id, decision.note):
            return Outcome(*_ids(decision), ALREADY_REVIEWED, "reviewed while the gate ran")
        return Outcome(*_ids(decision), ESCALATED)
    return None


async def _publish_one(db, decision, report: Report, *, dry_run: bool, room: bool) -> Outcome:
    reason = report.held.get(decision.candidate_id)
    if reason in _PASSING_HOLDS:
        return Outcome(*_ids(decision), DEFERRED, reason)
    if reason is not None:
        return await _hold(db, decision, f"the auto-publish rule says {reason}", dry_run=dry_run)
    if decision.candidate_id not in {e.id for e in report.eligible}:
        return Outcome(*_ids(decision), ALREADY_REVIEWED, "no longer awaiting review")
    if not room:
        return Outcome(*_ids(decision), DEFERRED, "over the per-run publish limit")
    if dry_run:
        return Outcome(*_ids(decision), PUBLISHED, "dry run")
    # Re-checked before each publish, so switching it off takes effect mid-run.
    if await _active_admin(db, AUTO_PUBLISHER_USERNAME) is None:
        return Outcome(*_ids(decision), DEFERRED, "auto-publisher account is inactive")
    outcome = await _review(
        db, decision, "publish", f"{decision.note} Auto-publish rule passed."
    )
    if outcome.outcome == UNPUBLISHABLE:
        return await _hold(db, decision, f"not publishable as extracted: {outcome.detail}", dry_run=False)
    return outcome


async def _publish_all(
    db: AsyncSession, decisions: list[ReviewDecision], *, dry_run: bool, limit: int
) -> list[Outcome]:
    if not decisions:
        return []
    # The whole queue, as the hourly auto-publisher judged it: a candidate waits if
    # an older report of the same article or event is still queued, whoever has it.
    report = Report()
    try:
        await judge_queue(db, report)
    except Exception as exc:  # noqa: BLE001 - report it per decision, retry next run
        await db.rollback()
        return [Outcome(*_ids(d), FAILED, f"rule check failed: {exc}"[:300]) for d in decisions]

    order = {e.id: n for n, e in enumerate(report.eligible)}
    outcomes, published = [], 0
    for decision in sorted(decisions, key=lambda d: order.get(d.candidate_id, len(order))):
        outcome = await _publish_one(
            db, decision, report, dry_run=dry_run, room=published < limit
        )
        published += outcome.outcome == PUBLISHED
        outcomes.append(outcome)
    return outcomes


async def apply(
    db: AsyncSession,
    decisions: Iterable[ReviewDecision],
    *,
    dry_run: bool = False,
    publish_limit: int = DEFAULT_PUBLISH_LIMIT,
) -> list[Outcome]:
    """Carry out the reviewer's decisions. Rejections and escalations go first, so a
    candidate rejected in this batch never holds a publication beside it.

    Raises ReviewerMissing only before anything is done. If the account is switched
    off mid-run, what was done is still returned and the rest is deferred.
    """
    await _reviewer(db)
    pending = list(decisions)
    outcomes: list[Outcome] = []
    to_publish: list[ReviewDecision] = []
    seen: set[uuid.UUID] = set()
    try:
        while pending:
            decision = pending[0]
            if decision.candidate_id in seen:
                outcomes.append(Outcome(*_ids(decision), INVALID, "a second decision for one candidate"))
            else:
                seen.add(decision.candidate_id)
                outcome = await _first_pass(db, decision, dry_run=dry_run)
                if outcome is None:
                    to_publish.append(decision)
                else:
                    outcomes.append(outcome)
            pending.pop(0)
        outcomes += await _publish_all(db, to_publish, dry_run=dry_run, limit=publish_limit)
    except ReviewerMissing:
        await db.rollback()
        done = {o.candidate_id for o in outcomes}
        outcomes += [
            Outcome(*_ids(d), DEFERRED, "osaf-reviewer account was switched off")
            for d in to_publish + pending if str(d.candidate_id) not in done
        ]
    return outcomes


# --- command line -----------------------------------------------------------


def _read_decisions(lines: Iterable[str]) -> tuple[list[ReviewDecision], list[Outcome]]:
    decisions, invalid = [], []
    for n, line in enumerate(lines, 1):
        if not line.strip():
            continue
        try:
            decisions.append(parse_decision(line))
        except (ValueError, TypeError) as exc:
            invalid.append(Outcome("", "", INVALID, f"line {n}: {exc}"))
    return decisions, invalid


async def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="verb", required=True)
    sub.add_parser("export")
    ap = sub.add_parser("apply")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--publish-limit", type=int, default=DEFAULT_PUBLISH_LIMIT)
    args = parser.parse_args(argv)

    if args.verb == "export":
        async with async_session() as db:
            for row in await export_rows(db):
                print(json.dumps(row, default=str))
        return 0

    if args.publish_limit < 0:
        parser.error("--publish-limit cannot be negative")
    decisions, invalid = _read_decisions(sys.stdin)
    async with async_session() as db:
        try:
            outcomes = await apply(
                db, decisions, dry_run=args.dry_run, publish_limit=args.publish_limit
            )
        except ReviewerMissing as exc:
            print(f"reviewer_gate: {exc}", file=sys.stderr)
            return 1
    for outcome in invalid + outcomes:
        print(json.dumps(asdict(outcome)))
    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
