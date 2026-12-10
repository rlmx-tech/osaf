"""Create the service accounts that machine decisions are attributed to.

auto-publisher publishes candidates that pass the eligibility rule. osaf-reviewer
publishes and rejects candidates on the model reviewer's verdict (see
scripts.reviewer_gate); its publications must pass the same rule.

A separate one-off, not something the publisher does for itself: a script that
can mint admin accounts is a worse idea than a script that refuses to run
without one. Run it once per environment.

The account is an admin because review_candidate publishes on behalf of one,
but no one can log into it. Its password is 48 random bytes that are hashed
and then discarded, so no credential for it exists anywhere — not in this
output, not in an env file. It exists only to make the audit trail say "the
machine did this" instead of naming a person who never saw the record.

To switch auto-publishing off without a deploy, deactivate auto-publisher: that
also stops the reviewer publishing. Deactivating osaf-reviewer stops the reviewer
acting at all. Re-running this script will not turn either back on.

    python -m scripts.create_auto_publisher
"""

import asyncio
import secrets
import sys

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import async_session
from app.models import User
from app.services.auth_service import hash_password

AUTO_PUBLISHER_USERNAME = "auto-publisher"
AUTO_PUBLISHER_EMAIL = "auto-publisher@osaf.invalid"


REVIEWER_USERNAME = "osaf-reviewer"
REVIEWER_EMAIL = "osaf-reviewer@osaf.invalid"


async def _ensure_service_account(
    db: AsyncSession, username: str, email: str, display_name: str, bio: str
) -> User:
    """Return the named account, creating it if it does not exist.

    An existing account is returned untouched — in particular, a deactivated one
    stays deactivated.
    """
    existing = (
        await db.execute(select(User).where(User.username == username))
    ).scalar_one_or_none()
    if existing is not None:
        return existing

    user = User(
        email=email,
        username=username,
        password_hash=hash_password(secrets.token_urlsafe(48)),
        display_name=display_name,
        role="admin",
        bio=bio,
    )
    db.add(user)
    await db.commit()
    await db.refresh(user)
    return user


async def ensure_auto_publisher(db: AsyncSession) -> User:
    return await _ensure_service_account(
        db, AUTO_PUBLISHER_USERNAME, AUTO_PUBLISHER_EMAIL, "Auto-publisher",
        "Service account. Publishes incident candidates that pass the "
        "automatic eligibility rule. Cannot be logged into.",
    )


async def ensure_reviewer(db: AsyncSession) -> User:
    return await _ensure_service_account(
        db, REVIEWER_USERNAME, REVIEWER_EMAIL, "OSAF reviewer",
        "Service account. Publishes and rejects incident candidates on the model "
        "reviewer's verdict. Cannot be logged into.",
    )


async def main() -> int:
    for ensure in (ensure_auto_publisher, ensure_reviewer):
        async with async_session() as db:
            user = await ensure(db)
            print(f"{user.username}: id {user.id}, role {user.role}, active {user.is_active}")
    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
