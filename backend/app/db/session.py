import logging

from sqlalchemy import make_url
from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker, AsyncSession, AsyncEngine
from fastapi import HTTPException

from app.core.config import settings

logger = logging.getLogger(__name__)

# Lazily initialize the engine so a misconfigured DATABASE_URL doesn't prevent
# the container from starting (Cloud Run health checks). Requests that need DB
# will fail fast with a clear error instead.
_engine: AsyncEngine | None = None
_session_maker: async_sessionmaker[AsyncSession] | None = None


def engine_args() -> tuple[str, dict]:
    """URL and connect_args for asyncpg, which rejects the `sslmode` option
    that Neon puts in its connection strings."""
    url = make_url(settings.database_url)
    ssl = settings.database_ssl or url.query.get("sslmode") in ("require", "verify-full")
    url = url.difference_update_query(["sslmode", "channel_binding"])
    return url.render_as_string(hide_password=False), {"ssl": True} if ssl else {}


def _make_engine() -> AsyncEngine:
    url, connect_args = engine_args()
    return create_async_engine(url, pool_pre_ping=True, connect_args=connect_args)


def get_engine() -> AsyncEngine:
    global _engine, _session_maker
    if _engine is None:
        _engine = _make_engine()
        _session_maker = async_sessionmaker(bind=_engine, expire_on_commit=False, class_=AsyncSession)
    return _engine


async def get_session() -> AsyncSession:
    try:
        get_engine()
    except Exception as exc:
        logger.error("Database engine setup failed: %s", type(exc).__name__)
        raise HTTPException(status_code=500, detail="Database is not configured correctly") from exc
    assert _session_maker is not None
    async with _session_maker() as session:
        yield session
