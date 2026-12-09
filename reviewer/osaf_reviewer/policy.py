"""What the reviewer does with a verdict.

This is the line between what runs unattended and what waits for a person, so it is kept
apart from the model code. The backtest scores against it, so changing it here changes the
numbers in the report.
"""

from osaf_reviewer.judge import DUPLICATE, NEW, NOT_AN_ENCOUNTER, RETROSPECTIVE, UNSURE

PUBLISH = "publish"
REJECT = "reject"
ESCALATE = "escalate"


def action_for(verdict: str, payload: dict) -> str:
    """Map a validated verdict to publish, reject or escalate.

    Default: rejections run unattended, because a wrong reject leaves the event out until
    another outlet covers it. A new fatality goes to a person, because a wrong publish puts
    a death that never happened on a public record.
    """
    if verdict in (DUPLICATE, RETROSPECTIVE, NOT_AN_ENCOUNTER):
        return REJECT
    if verdict == NEW:
        return ESCALATE if payload.get("fatal") is True else PUBLISH
    if verdict == UNSURE:
        return ESCALATE
    return ESCALATE
