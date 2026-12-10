"""The VPS end of the model reviewer.

The reviewer may reject on its own verdict, but it may only publish what the
auto-publisher's rule would also publish. These tests hold that line, and the
refusals that keep a decision made on old evidence from landing.
"""

import json
import uuid

import pytest
from fastapi import HTTPException
from sqlalchemy import func, select

from app.database import async_session
from app.models import Incident, User
from app.models.ingestion import ExtractedObservation, IncidentCandidate
from app.services.ingestion_service import IngestionService
from scripts import reviewer_gate as gate
from scripts.auto_publish_candidates import SAME_ARTICLE
from scripts.create_auto_publisher import (
    REVIEWER_USERNAME,
    ensure_auto_publisher,
    ensure_reviewer,
)
from scripts.reviewer_gate import (
    ALREADY_REVIEWED,
    DEFERRED,
    ESCALATED,
    FAILED,
    HELD,
    INVALID,
    PUBLISHED,
    REJECTED,
    STALE,
    ReviewDecision,
    ReviewerMissing,
    apply,
    export_rows,
    parse_decision,
)
from tests.test_auto_publish import (
    ELSEWHERE,
    PAYLOAD,
    _at,
    _candidate,
    _observation,
    _on_record,
)


async def _accounts(db) -> None:
    await ensure_auto_publisher(db)
    await ensure_reviewer(db)


async def _observation_id(db, candidate_id) -> uuid.UUID:
    return await db.scalar(
        select(ExtractedObservation.id)
        .where(ExtractedObservation.candidate_id == candidate_id)
        .order_by(ExtractedObservation.created_at.desc())
        .limit(1)
    )


async def _decision(db, candidate, action, note="Reviewer: test.") -> ReviewDecision:
    return ReviewDecision(candidate.id, await _observation_id(db, candidate.id), action, note)


async def _reload(db, candidate) -> IncidentCandidate:
    """Accepts a candidate or its id. Pass the id after apply: a rollback inside it
    expires the test's objects, and an expired attribute cannot load under asyncio."""
    candidate_id = candidate if isinstance(candidate, uuid.UUID) else candidate.id
    fresh = await db.get(IncidentCandidate, candidate_id)
    await db.refresh(fresh)
    return fresh


def _by_outcome(outcomes) -> dict[str, list[str]]:
    grouped: dict[str, list[str]] = {}
    for o in outcomes:
        grouped.setdefault(o.outcome, []).append(o.candidate_id)
    return grouped


class TestParseDecision:
    def test_a_good_line(self):
        cid, oid = uuid.uuid4(), uuid.uuid4()
        line = json.dumps({"candidate_id": str(cid), "observation_id": str(oid),
                           "action": "reject", "note": "  duplicate  "})
        assert parse_decision(line) == ReviewDecision(cid, oid, "reject", "duplicate")

    @pytest.mark.parametrize("bad", [
        "not json",
        "[]",
        json.dumps({"candidate_id": "x", "observation_id": str(uuid.uuid4()),
                    "action": "reject", "note": "n"}),
        json.dumps({"candidate_id": str(uuid.uuid4()), "observation_id": str(uuid.uuid4()),
                    "action": "delete", "note": "n"}),
        json.dumps({"candidate_id": str(uuid.uuid4()), "observation_id": str(uuid.uuid4()),
                    "action": "reject", "note": "  "}),
    ])
    def test_anything_else_is_refused(self, bad):
        with pytest.raises((ValueError, TypeError)):
            parse_decision(bad)

    def test_a_long_note_is_cut(self):
        line = json.dumps({"candidate_id": str(uuid.uuid4()), "observation_id": str(uuid.uuid4()),
                           "action": "escalate", "note": "x" * 5000})
        assert len(parse_decision(line).note) == 1000


class TestExport:
    @pytest.mark.asyncio
    async def test_queue_and_record(self, db):
        waiting = await _candidate(db)
        await _candidate(db, status="rejected")
        await _on_record(db, case="OSAF-2026-0001")
        await _on_record(db, case="OSAF-2026-0002", status="rejected")
        await _on_record(db, case="OSAF-2010-0001", incident_date="2010-01-01")

        rows = await export_rows(db)

        candidates = [r for r in rows if r["kind"] == "candidate"]
        incidents = [r for r in rows if r["kind"] == "incident"]
        assert [c["id"] for c in candidates] == [str(waiting.id)]
        assert candidates[0]["observation"]["payload"]["country"] == "Australia"
        assert candidates[0]["source"]["body"].startswith("A surfer was bitten")
        assert [i["case_number"] for i in incidents] == ["OSAF-2026-0001"]
        assert incidents[0]["lat"] == pytest.approx(-33.92)
        json.dumps(rows, default=str)


class TestApply:
    @pytest.mark.asyncio
    async def test_refuses_without_the_reviewer_account(self, db):
        await ensure_auto_publisher(db)
        candidate = await _candidate(db)
        with pytest.raises(ReviewerMissing):
            await apply(db, [await _decision(db, candidate, "reject")])

    @pytest.mark.asyncio
    async def test_reject_is_attributed_to_the_reviewer(self, db):
        await _accounts(db)
        candidate = await _candidate(db)

        outcomes = await apply(db, [await _decision(db, candidate, "reject", "Duplicate of X.")])

        assert [o.outcome for o in outcomes] == [REJECTED]
        fresh = await _reload(db, candidate)
        reviewer = (await db.execute(
            select(User).where(User.username == REVIEWER_USERNAME))).scalar_one()
        assert (fresh.status, fresh.reviewed_by, fresh.review_notes) == (
            "rejected", reviewer.id, "Duplicate of X.")

    @pytest.mark.asyncio
    async def test_escalate_leaves_it_for_a_person_with_the_note(self, db):
        await _accounts(db)
        candidate = await _candidate(db)

        outcomes = await apply(db, [await _decision(db, candidate, "escalate", "Unsure: thin.")])

        assert [o.outcome for o in outcomes] == [ESCALATED]
        fresh = await _reload(db, candidate)
        assert (fresh.status, fresh.reviewed_by, fresh.review_notes) == (
            "needs_review", None, "Unsure: thin.")

    @pytest.mark.asyncio
    async def test_publish_when_the_rule_agrees(self, db):
        await _accounts(db)
        candidate = await _candidate(db)

        outcomes = await apply(db, [await _decision(db, candidate, "publish", "New bite.")])

        assert [o.outcome for o in outcomes] == [PUBLISHED]
        assert outcomes[0].case_number
        fresh = await _reload(db, candidate)
        assert fresh.status == "published"
        assert fresh.review_notes == "New bite. Auto-publish rule passed."

    @pytest.mark.asyncio
    async def test_the_rule_can_still_hold_a_publish(self, db):
        """Both must pass: the reviewer saying new is not enough on its own."""
        await _accounts(db)
        no_body = await _candidate(db, raw_metadata={"has_article_body": False})
        await _on_record(db)
        near = await _candidate(db, payload=ELSEWHERE | {"country": "Australia",
                                                         "latitude": -33.9, "longitude": 151.2})

        outcomes = await apply(db, [
            await _decision(db, no_body, "publish", "New."),
            await _decision(db, near, "publish", "New."),
        ])

        assert {o.outcome for o in outcomes} == {HELD}
        details = {o.candidate_id: o.detail for o in outcomes}
        assert details[str(no_body.id)] == "the auto-publish rule says no article body"
        assert details[str(near.id)] == (
            "the auto-publish rule says near an incident on record (OSAF-2026-0001)")
        fresh = await _reload(db, near)
        assert fresh.status == "needs_review"
        assert "Held for a person: the auto-publish rule says near an incident" in fresh.review_notes
        assert await db.scalar(select(Incident).where(Incident.case_number != "OSAF-2026-0001")) is None

    @pytest.mark.asyncio
    async def test_a_rejected_candidate_does_not_hold_its_neighbour(self, db):
        """Two reports of one event: the reviewer rejects the junk one, publishes the other."""
        await _accounts(db)
        junk = await _candidate(db)
        good = await _candidate(db, payload=_at(incident_date="2026-09-08"))

        outcomes = await apply(db, [
            await _decision(db, junk, "reject"),
            await _decision(db, good, "publish"),
        ])

        assert _by_outcome(outcomes) == {REJECTED: [str(junk.id)], PUBLISHED: [str(good.id)]}

    @pytest.mark.asyncio
    async def test_no_publishing_while_the_auto_publisher_is_off(self, db):
        await _accounts(db)
        auto = await ensure_auto_publisher(db)
        auto.is_active = False
        await db.commit()
        candidate = await _candidate(db)
        junk = await _candidate(db, payload=ELSEWHERE)

        outcomes = await apply(db, [
            await _decision(db, candidate, "publish"),
            await _decision(db, junk, "reject"),
        ])

        assert _by_outcome(outcomes) == {REJECTED: [str(junk.id)], DEFERRED: [str(candidate.id)]}
        assert (await _reload(db, candidate)).status == "needs_review"

    @pytest.mark.asyncio
    async def test_a_limit_defers_the_rest(self, db):
        await _accounts(db)
        first = await _candidate(db)
        second = await _candidate(db, payload=ELSEWHERE)

        outcomes = await apply(db, [
            await _decision(db, first, "publish"),
            await _decision(db, second, "publish"),
        ], publish_limit=1)

        assert _by_outcome(outcomes) == {PUBLISHED: [str(first.id)], DEFERRED: [str(second.id)]}

    @pytest.mark.asyncio
    async def test_a_person_got_there_first(self, db):
        await _accounts(db)
        candidate = await _candidate(db)
        decision = await _decision(db, candidate, "reject")
        candidate.status = "published"
        await db.commit()

        outcomes = await apply(db, [decision])

        assert [(o.outcome, o.detail) for o in outcomes] == [(ALREADY_REVIEWED, "published")]

    @pytest.mark.asyncio
    async def test_a_verdict_on_an_older_observation_is_stale(self, db):
        """A new article arrived for the candidate after the reviewer judged it."""
        await _accounts(db)
        candidate = await _candidate(db)
        decision = await _decision(db, candidate, "reject")
        await _observation(
            db, candidate, raw_metadata={"has_article_body": True}, payload=PAYLOAD,
            event_type="attack", confidence=0.9, verification_confidence=0.9,
            verification={}, validation_errors=[],
        )
        await db.commit()

        outcomes = await apply(db, [decision])

        assert [o.outcome for o in outcomes] == [STALE]
        assert (await _reload(db, candidate)).status == "needs_review"

    @pytest.mark.asyncio
    async def test_unknown_candidate_and_double_decisions(self, db):
        await _accounts(db)
        candidate = await _candidate(db)
        reject = await _decision(db, candidate, "reject")
        ghost = ReviewDecision(uuid.uuid4(), uuid.uuid4(), "reject", "n")

        outcomes = await apply(db, [ghost, reject, reject])

        assert [o.outcome for o in outcomes] == [INVALID, REJECTED, INVALID]

    @pytest.mark.asyncio
    async def test_dry_run_writes_nothing(self, db):
        await _accounts(db)
        a = await _candidate(db)
        b = await _candidate(db, payload=ELSEWHERE)
        c = await _candidate(db, raw_metadata={"has_article_body": False},
                             payload=_at(country="Fiji", latitude=-18.1, longitude=178.4))

        outcomes = await apply(db, [
            await _decision(db, a, "publish"),
            await _decision(db, b, "reject"),
            await _decision(db, c, "publish"),
        ], dry_run=True)

        assert _by_outcome(outcomes) == {
            REJECTED: [str(b.id)], PUBLISHED: [str(a.id)], HELD: [str(c.id)]}
        for cand in (a, b, c):
            fresh = await _reload(db, cand)
            assert (fresh.status, fresh.review_notes) == ("needs_review", None)


class TestAPersonsDecisionWins:
    """Found in review: the session keeps objects across commits, so a cached
    candidate once hid a person's rejection from review_candidate's status check."""

    @pytest.mark.asyncio
    async def test_a_rejection_made_while_the_gate_runs_is_not_overwritten(self, db, monkeypatch):
        await _accounts(db)
        candidate = await _candidate(db)
        decision = await _decision(db, candidate, "publish")
        cid = decision.candidate_id

        real_judge_queue = gate.judge_queue

        async def person_rejects_meanwhile(session, report):
            await real_judge_queue(session, report)  # the gate has now read it
            async with async_session() as other:
                row = await other.get(IncidentCandidate, cid)
                row.status, row.review_notes = "rejected", "Russ: not a shark."
                await other.commit()

        monkeypatch.setattr(gate, "judge_queue", person_rejects_meanwhile)
        outcomes = await apply(db, [decision])

        assert [o.outcome for o in outcomes] == [ALREADY_REVIEWED]
        fresh = await _reload(db, cid)
        assert (fresh.status, fresh.review_notes) == ("rejected", "Russ: not a shark.")
        assert await db.scalar(select(func.count()).select_from(Incident)) == 0

    @pytest.mark.asyncio
    async def test_review_candidate_refuses_a_verdict_on_an_older_observation(self, db):
        reviewer = await ensure_reviewer(db)
        candidate = await _candidate(db)
        judged = await _observation_id(db, candidate.id)
        await _observation(
            db, candidate, raw_metadata={"has_article_body": True}, payload=PAYLOAD,
            event_type="attack", confidence=0.9, verification_confidence=0.9,
            verification={}, validation_errors=[],
        )
        await db.commit()

        with pytest.raises(HTTPException) as exc:
            await IngestionService(db).review_candidate(
                candidate.id, "publish", reviewer, "n", expected_observation_id=judged)
        assert exc.value.status_code == 409

    @pytest.mark.asyncio
    async def test_a_note_never_replaces_a_persons(self, db):
        candidate = await _candidate(db, status="rejected")
        assert await gate._note_for_person(db, candidate.id, "model note") is False
        assert (await _reload(db, candidate)).review_notes is None


class TestOneBadCandidate:
    @pytest.mark.asyncio
    async def test_unpublishable_data_goes_to_a_person_and_frees_the_slot(self, db):
        await _accounts(db)
        broken = await _candidate(db, payload=_at(classification="not-a-class"))
        good = await _candidate(db, payload=ELSEWHERE)

        decisions = [await _decision(db, broken, "publish"), await _decision(db, good, "publish")]
        broken_id, good_id = (d.candidate_id for d in decisions)

        outcomes = await apply(db, decisions, publish_limit=1)

        assert _by_outcome(outcomes) == {HELD: [str(broken_id)], PUBLISHED: [str(good_id)]}
        assert "not publishable as extracted" in (await _reload(db, broken_id)).review_notes

    @pytest.mark.asyncio
    async def test_an_unexpected_error_is_reported_and_the_batch_goes_on(self, db, monkeypatch):
        await _accounts(db)
        bad = await _candidate(db)
        other = await _candidate(db, payload=ELSEWHERE)
        bad_id = bad.id
        real = IngestionService.review_candidate

        async def flaky(self, candidate_id, *args, **kwargs):
            if candidate_id == bad_id:
                raise RuntimeError("connection reset")
            return await real(self, candidate_id, *args, **kwargs)

        monkeypatch.setattr(IngestionService, "review_candidate", flaky)
        outcomes = await apply(db, [
            await _decision(db, bad, "reject"),
            await _decision(db, other, "reject"),
        ])

        assert [(o.outcome, o.detail) for o in outcomes] == [
            (FAILED, "RuntimeError: connection reset"), (REJECTED, "")]

    @pytest.mark.asyncio
    async def test_switching_the_reviewer_off_mid_run_keeps_what_was_done(self, db, monkeypatch):
        await _accounts(db)
        junk = await _candidate(db)
        good = await _candidate(db, payload=ELSEWHERE)
        real_judge_queue = gate.judge_queue

        async def switched_off(session, report):
            await real_judge_queue(session, report)
            async with async_session() as other:
                user = (await other.execute(
                    select(User).where(User.username == REVIEWER_USERNAME))).scalar_one()
                user.is_active = False
                await other.commit()

        monkeypatch.setattr(gate, "judge_queue", switched_off)
        decisions = [await _decision(db, junk, "reject"), await _decision(db, good, "publish")]
        junk_id, good_id = (d.candidate_id for d in decisions)

        outcomes = await apply(db, decisions)

        assert _by_outcome(outcomes) == {REJECTED: [str(junk_id)], DEFERRED: [str(good_id)]}
        assert (await _reload(db, good_id)).status == "needs_review"


class TestQueueDependentHolds:
    @pytest.mark.asyncio
    async def test_an_older_report_of_the_same_article_defers_rather_than_holds(self, db):
        """The older one is still queued (not yet judged); the newer one waits a run."""
        await _accounts(db)
        url = "https://example.com/one-article"
        await _candidate(db, source_url=url)
        newer = await _candidate(db, source_url=url, payload=ELSEWHERE)

        outcomes = await apply(db, [await _decision(db, newer, "publish")])

        assert [(o.outcome, o.detail) for o in outcomes] == [(DEFERRED, SAME_ARTICLE)]
        assert (await _reload(db, newer)).review_notes is None
