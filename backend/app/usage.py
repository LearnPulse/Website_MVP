"""Daily limits on the requests that cost us money."""

import uuid
from datetime import datetime, timezone

from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.usage import DailyUsage

DAILY_LIMITS = {"ask": 50, "chat": 50, "ingest": 20, "tts": 10}


async def record_use(session: AsyncSession, user_id: uuid.UUID, action: str) -> bool:
    """Count one use. False means the user is over today's limit.

    Call it before the expensive work: a request that fails halfway still costs
    money. One statement adds and reads the count, so requests sent at the same
    moment can't all slip under the limit.
    """
    count = await session.scalar(
        pg_insert(DailyUsage)
        .values(user_id=user_id, day=datetime.now(timezone.utc).date(), action=action, count=1)
        .on_conflict_do_update(
            index_elements=["user_id", "day", "action"],
            set_={"count": DailyUsage.count + 1},
        )
        .returning(DailyUsage.count)
    )
    await session.commit()  # save it now, and don't hold the row during an AI call
    return count <= DAILY_LIMITS[action]
